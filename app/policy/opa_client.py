"""OPA/Rego HTTP policy client with fail-closed transport and schema validation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.domain.entities import AuthorizationDecision, PolicyInput
from app.domain.ports import DependencyBreakerPort
from app.domain.states import (
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
)


class _OpaDecisionPayload(BaseModel):
    """Strict schema expected inside OPA HTTP response `result`."""

    model_config = ConfigDict(extra="forbid", strict=True)

    decision: Literal["ALLOW", "DENY", "REQUIRE_APPROVAL"]
    reason_code: str = Field(min_length=1)
    policy_id: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)
    obligations: list[str] = Field(default_factory=list)

    @field_validator("reason_code", "policy_id", "policy_version")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("OPA string metadata field must not be blank.")
        return cleaned

    @field_validator("obligations")
    @classmethod
    def _validate_obligations(cls, items: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in items:
            s = item.strip()
            if not s:
                raise ValueError("OPA obligation entry must not be blank.")
            cleaned.append(s)
        return cleaned


def build_opa_input_document(policy_input: PolicyInput) -> dict[str, Any]:
    """Serialize canonical trusted PolicyInput into OPA JSON input without raw prose."""
    approval_doc: dict[str, Any] | None = None
    if policy_input.approval_id is not None and policy_input.approval_state is not None:
        approval_doc = {
            "id": policy_input.approval_id,
            "status": policy_input.approval_state.value,
            "approver_id": policy_input.approver_id or "",
            "approver_roles": sorted(policy_input.approver_roles),
        }

    return {
        "input": {
            "principal": {
                "id": policy_input.principal_id,
                "roles": sorted(policy_input.roles),
                "tenant_id": policy_input.tenant_id,
            },
            "agent": {
                "profile_id": policy_input.agent_profile_id,
                "profile_version": policy_input.agent_profile_version,
                "policy_bundle_ref": policy_input.policy_bundle_ref,
            },
            "action": {
                "id": policy_input.action_id,
                "tool": policy_input.canonical_action.tool,
                "digest": policy_input.action_digest,
                "target": dict(policy_input.canonical_action.target),
                "arguments": dict(policy_input.canonical_action.arguments),
            },
            "approval": approval_doc,
        }
    }


class OpaHttpClient:
    """PolicyDecisionPort backed by OPA REST Data API, failing closed on all errors."""

    def __init__(
        self,
        *,
        opa_url: str,
        policy_path: str = "gar/expense/decision",
        timeout_seconds: float = 2.0,
        client: httpx.Client | None = None,
        breaker_registry: DependencyBreakerPort | None = None,
    ) -> None:
        cleaned_url = opa_url.strip().rstrip("/")
        cleaned_path = policy_path.strip().lstrip("/")
        if not cleaned_url or not cleaned_path:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "OPA URL and policy_path must be non-empty.",
            )
        self._base_url = cleaned_url
        self._endpoint = f"{cleaned_url}/v1/data/{cleaned_path}"
        self._timeout = timeout_seconds
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._breaker_registry = breaker_registry

    def close(self) -> None:
        """Close underlying HTTP client if owned by this adapter."""
        if self._owns_client:
            self._client.close()

    def check_health(self) -> bool:
        """Check whether the OPA server /health endpoint responds 200 within timeout."""
        try:
            response = self._client.get(f"{self._base_url}/health", timeout=self._timeout)
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    def evaluate(
        self,
        *,
        action_id: str,
        input_digest: str,
        policy_input: PolicyInput,
    ) -> AuthorizationDecision:
        """Query OPA and strictly validate decision payload; fail closed on errors/undefined/breaker."""
        if self._breaker_registry is not None:
            permitted, _, br_status = self._breaker_registry.before_call("opa_pdp")
            if not permitted:
                raise DomainViolationError(
                    ErrorCode.POLICY_UNAVAILABLE,
                    f"OPA policy dependency breaker is {br_status.state.value}; failing closed.",
                )

        payload = build_opa_input_document(policy_input)
        try:
            response = self._client.post(
                self._endpoint,
                json=payload,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            if self._breaker_registry is not None:
                self._breaker_registry.record_failure(
                    "opa_pdp", error_code=ErrorCode.POLICY_UNAVAILABLE.value
                )
            raise DomainViolationError(
                ErrorCode.POLICY_UNAVAILABLE,
                "Policy decision service timed out.",
            ) from exc
        except httpx.HTTPError as exc:
            if self._breaker_registry is not None:
                self._breaker_registry.record_failure(
                    "opa_pdp", error_code=ErrorCode.POLICY_UNAVAILABLE.value
                )
            raise DomainViolationError(
                ErrorCode.POLICY_UNAVAILABLE,
                "Policy decision service request failed.",
            ) from exc

        if response.status_code != 200:
            if self._breaker_registry is not None:
                self._breaker_registry.record_failure(
                    "opa_pdp", error_code=f"OPA_HTTP_{response.status_code}"
                )
            raise DomainViolationError(
                ErrorCode.POLICY_UNAVAILABLE,
                f"Policy decision service returned HTTP {response.status_code}.",
            )

        try:
            body = response.json()
        except ValueError as exc:
            if self._breaker_registry is not None:
                self._breaker_registry.record_failure(
                    "opa_pdp", error_code=ErrorCode.POLICY_UNDEFINED.value
                )
            raise DomainViolationError(
                ErrorCode.POLICY_UNDEFINED,
                "Policy decision service returned invalid JSON.",
            ) from exc

        if not isinstance(body, dict) or "result" not in body or body["result"] is None:
            # OPA returns HTTP 200 with missing or null `result` when decision is undefined.
            if self._breaker_registry is not None:
                self._breaker_registry.record_failure(
                    "opa_pdp", error_code=ErrorCode.POLICY_UNDEFINED.value
                )
            raise DomainViolationError(
                ErrorCode.POLICY_UNDEFINED,
                "Policy evaluation returned an undefined decision.",
            )

        raw_result = body["result"]
        if not isinstance(raw_result, dict):
            if self._breaker_registry is not None:
                self._breaker_registry.record_failure(
                    "opa_pdp", error_code=ErrorCode.POLICY_UNDEFINED.value
                )
            raise DomainViolationError(
                ErrorCode.POLICY_UNDEFINED,
                "Policy evaluation returned non-object decision result.",
            )

        try:
            parsed = _OpaDecisionPayload.model_validate(raw_result)
        except ValidationError as exc:
            if self._breaker_registry is not None:
                self._breaker_registry.record_failure(
                    "opa_pdp", error_code=ErrorCode.POLICY_UNDEFINED.value
                )
            raise DomainViolationError(
                ErrorCode.POLICY_UNDEFINED,
                "Policy decision payload failed schema validation.",
            ) from exc

        if self._breaker_registry is not None:
            self._breaker_registry.record_success("opa_pdp")

        return AuthorizationDecision(
            decision_id=f"dec_{uuid4().hex[:16]}",
            action_id=action_id,
            source=DecisionSource.OPA,
            decision=DecisionOutcome(parsed.decision),
            reason_code=parsed.reason_code,
            input_digest=input_digest,
            evaluated_at=datetime.now(timezone.utc),
            registry_version=None,
            policy_id=parsed.policy_id,
            policy_version=parsed.policy_version,
            obligations=tuple(parsed.obligations),
        )

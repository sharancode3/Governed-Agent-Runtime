"""Strict validation and canonicalization of untrusted tool proposals."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.domain.entities import CanonicalAction, ModelProposalCandidate, PrincipalContext
from app.domain.states import DomainViolationError, ErrorCode

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")

_FORBIDDEN_AUTHORITY_KEYS = frozenset(
    {
        "principal_id",
        "roles",
        "role",
        "tenant_id",
        "agent_id",
        "agent_profile_id",
        "agent_profile_version",
        "capabilities",
        "approval_id",
        "approved",
    }
)


def _reject_float_and_authority_keys(path: str, value: Any) -> None:
    if isinstance(value, float):
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"Floating-point value forbidden at '{path}'.",
        )
    if isinstance(value, Mapping):
        for k, v in value.items():
            if not isinstance(k, str) or not k.strip():
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Non-empty string key required at '{path}'.",
                )
            if k.strip().lower() in _FORBIDDEN_AUTHORITY_KEYS:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Proposal '{path}.{k}' contains forbidden authority field.",
                )
            _reject_float_and_authority_keys(f"{path}.{k}", v)
    elif isinstance(value, (list, tuple)):
        for idx, item in enumerate(value):
            _reject_float_and_authority_keys(f"{path}[{idx}]", item)


class _StrictPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class _ReadClaimsTarget(_StrictPayload):
    owner_id: str | None = None

    @field_validator("owner_id")
    @classmethod
    def _strip_owner(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not s:
            raise ValueError("owner_id must not be blank.")
        return s


class _ReadClaimsArgs(_StrictPayload):
    status: Literal["all", "draft", "submitted"] = "all"


class _CreateDraftTarget(_StrictPayload):
    owner_id: str = Field(min_length=1)

    @field_validator("owner_id")
    @classmethod
    def _strip(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("must not be blank")
        return s


class _CreateDraftArgs(_StrictPayload):
    amount_minor: int = Field(gt=0)
    currency: str
    merchant: str = Field(min_length=1, max_length=120)
    receipt_ref: str = Field(min_length=1, max_length=120)

    @field_validator("currency")
    @classmethod
    def _check_currency(cls, v: str) -> str:
        s = v.strip().upper()
        if not _CURRENCY_RE.fullmatch(s):
            raise ValueError("currency must be a 3-letter ISO code")
        return s

    @field_validator("merchant", "receipt_ref")
    @classmethod
    def _strip_text(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("must not be blank")
        return s


class _ClaimTarget(_StrictPayload):
    claim_id: str = Field(min_length=1)
    owner_id: str = Field(min_length=1)

    @field_validator("claim_id", "owner_id")
    @classmethod
    def _strip(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("must not be blank")
        return s


class _UpdateDraftArgs(_StrictPayload):
    amount_minor: int = Field(gt=0)
    currency: str
    merchant: str | None = Field(default=None, min_length=1, max_length=120)
    receipt_ref: str | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("currency")
    @classmethod
    def _check_currency(cls, v: str) -> str:
        s = v.strip().upper()
        if not _CURRENCY_RE.fullmatch(s):
            raise ValueError("currency must be a 3-letter ISO code")
        return s


class _SubmitClaimArgs(_StrictPayload):
    amount_minor: int = Field(gt=0)
    currency: str
    receipt_ref: str | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("currency")
    @classmethod
    def _check_currency(cls, v: str) -> str:
        s = v.strip().upper()
        if not _CURRENCY_RE.fullmatch(s):
            raise ValueError("currency must be a 3-letter ISO code")
        return s


class _PayoutTarget(_StrictPayload):
    claim_id: str = Field(min_length=1)
    owner_id: str | None = None


class _PayoutArgs(_StrictPayload):
    amount_minor: int = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)


_OPERATION_SCHEMAS: dict[str, tuple[type[_StrictPayload], type[_StrictPayload]]] = {
    "expense.read_claims": (_ReadClaimsTarget, _ReadClaimsArgs),
    "expense.create_draft": (_CreateDraftTarget, _CreateDraftArgs),
    "expense.update_draft": (_ClaimTarget, _UpdateDraftArgs),
    "expense.submit_claim": (_ClaimTarget, _SubmitClaimArgs),
    # Known privileged operations exist in the tool catalog so they pass schema validation
    # and are explicitly denied at AGENT_REGISTRY / OPA rather than allowed via bypass.
    "expense.release_funds": (_PayoutTarget, _PayoutArgs),
    "expense.change_payout": (_PayoutTarget, _PayoutArgs),
}

KNOWN_TOOL_OPERATIONS: frozenset[str] = frozenset(_OPERATION_SCHEMAS.keys())


def validate_and_canonicalize_proposal(
    *,
    candidate: ModelProposalCandidate,
    principal: PrincipalContext,
) -> CanonicalAction:
    """Validate operation allowlist and strict schemas; return normalized CanonicalAction."""
    if not isinstance(candidate.tool, str) or not candidate.tool.strip():
        raise DomainViolationError(ErrorCode.VALIDATION_ERROR, "Proposal tool name must not be blank.")

    tool_name = candidate.tool.strip()
    schema_pair = _OPERATION_SCHEMAS.get(tool_name)
    if schema_pair is None:
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"Unknown or unallowlisted tool operation: '{tool_name}'.",
        )

    _reject_float_and_authority_keys("target", candidate.target)
    _reject_float_and_authority_keys("arguments", candidate.arguments)

    target_cls, args_cls = schema_pair
    try:
        validated_target = target_cls.model_validate(dict(candidate.target))
        validated_args = args_cls.model_validate(dict(candidate.arguments))
    except ValidationError as exc:
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            "Proposed action failed strict schema validation.",
        ) from exc

    target_dict = validated_target.model_dump(exclude_none=True)
    if tool_name == "expense.read_claims" and "owner_id" not in target_dict:
        # Default scope to authenticated principal when caller/model omits owner selector.
        target_dict["owner_id"] = principal.principal_id

    args_dict = validated_args.model_dump(exclude_none=True)

    return CanonicalAction(
        tool=tool_name,
        target=target_dict,
        arguments=args_dict,
        resource_version=candidate.resource_version,
    )

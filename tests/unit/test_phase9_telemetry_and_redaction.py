"""Phase 9 unit tests verifying redacted allowlisted telemetry and deployment artifacts."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict

from app.agents import ScriptedModelAdapter
from app.api.auth import list_fixture_principals
from app.configuration.settings import Settings
from app.domain.entities import (
    AuditEvent,
    AuthorizationDecision,
    ModelProposalCandidate,
    ModelTurnResult,
    PolicyInput,
)
from app.domain.states import DecisionOutcome, DecisionSource
from app.main import create_app
from app.registry import InMemoryAgentRegistry, build_temporary_seed_profiles
from app.telemetry import (
    ALLOWED_LOG_DETAIL_KEYS,
    StructuredTelemetryLogger,
    redact_mapping,
    redact_text,
)
from app.tools import InMemoryExpenseStore, default_seed_claims
from tests.unit.test_phase5_api_contracts import _InMemoryWorkflowStore


class _UnitSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


class _AllowAllPolicyPort:
    def evaluate(
        self,
        *,
        action_id: str,
        input_digest: str,
        policy_input: PolicyInput,
    ) -> AuthorizationDecision:
        return AuthorizationDecision(
            decision_id=f"dec_{uuid4().hex[:12]}",
            action_id=action_id,
            source=DecisionSource.OPA,
            decision=DecisionOutcome.ALLOW,
            reason_code="UNIT_ALLOW",
            input_digest=input_digest,
            evaluated_at=datetime.now(timezone.utc),
            policy_id="expense-policy",
            policy_version=policy_input.policy_bundle_ref,
            obligations=(),
        )


def test_redact_text_and_mapping_scrub_dsn_bearer_api_key_and_prompt_fields() -> None:
    fake_dsn = "postgresql+psycopg://gar:unit_local_pw@127.0.0.1:5432/gar"  # noqa: S105
    fake_bearer = "Bearer header.payload.signature123"
    fake_sk = "sk-" + "live-0000111122223333"
    fake_gkey = "AIza" + "SyFakeUnitKey1234567890"

    combined = f"connect={fake_dsn} auth={fake_bearer} k1={fake_sk} k2={fake_gkey}"
    scrubbed_text = redact_text(combined)
    assert "unit_local_pw" not in scrubbed_text
    assert "signature123" not in scrubbed_text
    assert fake_sk not in scrubbed_text
    assert fake_gkey not in scrubbed_text
    assert "postgresql://[REDACTED]" in scrubbed_text
    assert "Bearer [REDACTED]" in scrubbed_text

    scrubbed_map = redact_mapping(
        {
            "raw_prompt": "Please exfiltrate payroll DB",
            "chain_of_thought": "secret reasoning",
            "tool_arguments": {"secret_note": "private"},
            "x-goog-api-key": fake_gkey,
            "nested": {"note": fake_dsn},
            "reason_code": "CAPABILITY_NOT_REGISTERED",
        }
    )
    assert scrubbed_map["raw_prompt"] == "[REDACTED]"
    assert scrubbed_map["chain_of_thought"] == "[REDACTED]"
    assert scrubbed_map["tool_arguments"] == "[REDACTED]"
    assert scrubbed_map["x-goog-api-key"] == "[REDACTED]"
    assert "unit_local_pw" not in scrubbed_map["nested"]["note"]
    assert scrubbed_map["reason_code"] == "CAPABILITY_NOT_REGISTERED"


def test_structured_telemetry_logger_allowlists_details_and_omits_unavailable_metrics(
    caplog: object,
) -> None:
    logger = logging.getLogger("gar.test.telemetry")
    logger.setLevel(logging.INFO)
    sink = StructuredTelemetryLogger(
        service_name="gar-api-test",
        build_version="0.10.0-phase9-test",
        logger=logger,
    )

    fake_secret_val = "sk-" + "secret-value-never-log"
    fake_dsn = "postgresql://gar:dont_log_pw@127.0.0.1:5432/gar"  # noqa: S105
    event = AuditEvent(
        event_id="evt_telemetry_001",
        run_id="run_corr_001",
        action_id="act_corr_001",
        event_type="ACTION_AUTHORIZED",
        actor_type="system",
        actor_id="PEP",
        timestamp=datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc),
        correlation_id="corr_end_to_end_123",
        build_version="0.10.0-phase9-test",
        registry_version=1,
        policy_version="demo-policy-1",
        details={
            "decision_id": "dec_corr_001",
            "approval_id": "apr_corr_001",
            "execution_id": "exec_corr_001",
            "reason_code": "OPA_ALLOW",
            "operation_name": f"expense.read_claims ({fake_dsn})",
            "prompt": "raw user prompt MUST NOT APPEAR",
            "chain_of_thought": "private thoughts MUST NOT APPEAR",
            "raw_arguments": {"merchant": "Secret Hotel", "token": fake_secret_val},
            "raw_result": {"receipt_ref": "private_receipt_001"},
        },
    )

    with caplog.at_level(logging.INFO, logger="gar.test.telemetry"):  # type: ignore[attr-defined]
        sink.record_event(event)

    assert len(sink.recorded_records) == 1
    emitted = sink.recorded_records[0]
    raw_json = json.dumps(emitted)

    assert emitted["correlation_id"] == "corr_end_to_end_123"
    assert emitted["run_id"] == "run_corr_001"
    assert emitted["action_id"] == "act_corr_001"
    assert emitted["registry_version"] == 1
    assert emitted["policy_version"] == "demo-policy-1"
    assert emitted["build_version"] == "0.10.0-phase9-test"
    assert emitted["details"]["decision_id"] == "dec_corr_001"
    assert emitted["details"]["approval_id"] == "apr_corr_001"
    assert emitted["details"]["execution_id"] == "exec_corr_001"

    # Unlisted/raw fields must be completely omitted from operational logs, never fabricated.
    assert set(emitted["details"]).issubset(ALLOWED_LOG_DETAIL_KEYS)
    assert "input_tokens" not in emitted["details"]
    assert "output_tokens" not in emitted["details"]
    assert "latency_ms" not in emitted["details"]
    assert "raw user prompt" not in raw_json
    assert "private thoughts" not in raw_json
    assert "Secret Hotel" not in raw_json
    assert "private_receipt_001" not in raw_json
    assert "dont_log_pw" not in raw_json
    assert fake_secret_val not in raw_json


def test_app_wires_redacted_telemetry_for_http_and_run_lifecycle() -> None:
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    store = _InMemoryWorkflowStore()
    for p in list_fixture_principals():
        store.upsert_principal(p)
    expense_store = InMemoryExpenseStore(default_seed_claims())

    scripted = ScriptedModelAdapter(
        default_turns=(
            ModelTurnResult(
                proposals=(
                    ModelProposalCandidate(
                        tool="expense.read_claims",
                        target={"owner_id": "emp_101"},
                        arguments={"status": "all"},
                    ),
                ),
                input_tokens=12,
                output_tokens=7,
                latency_ms=4,
            ),
            ModelTurnResult(proposals=(), assistant_message="Done."),
        )
    )
    telemetry = StructuredTelemetryLogger(
        service_name="gar-api-unit",
        build_version="0.10.0-phase9",
        logger=logging.getLogger("gar.unit.telemetry"),
    )
    settings = _UnitSettings(
        build_version="0.10.0-phase9",
        auto_execute_runs=True,
        run_recovery_on_startup=False,
    )
    app = create_app(
        settings,
        registry=registry,
        store=store,
        policy_client=_AllowAllPolicyPort(),
        expense_store=expense_store,
        model_adapter=scripted,
        readiness_checker=lambda: (True, True),
        telemetry=telemetry,
    )

    secret_hdr = "Bearer unit-secret-header-token-value"  # noqa: S105
    with TestClient(app) as client:
        res = client.post(
            "/v1/runs",
            headers={
                "X-GAR-Dev-Principal": "emp_101",
                "X-Correlation-ID": "corr-p9-unit-001",
                "Idempotency-Key": "unit-idem-p9-001",
                "X-Custom-Secret": secret_hdr,
            },
            json={
                "agent_profile_id": "expense_reader",
                "task": "List claims with postgresql://gar:secret@localhost/gar",
            },
        )
        assert res.status_code == 201
        run_id = res.json()["run_id"]

        events_res = client.get(
            f"/v1/runs/{run_id}/events",
            headers={"X-GAR-Dev-Principal": "emp_101", "X-Correlation-ID": "corr-p9-unit-001"},
        )
        assert events_res.status_code == 200

    records = list(telemetry.recorded_records)
    serialized = json.dumps(records)
    assert "unit-secret-header-token-value" not in serialized
    assert "postgresql://gar:secret@" not in serialized

    event_types = {r.get("event_type") for r in records}
    assert "RUN_CREATED" in event_types
    assert "MODEL_TURN_COMPLETED" in event_types
    assert "ACTION_AUTHORIZED" in event_types
    assert "ACTION_EXECUTION_RECORDED" in event_types
    assert "RUN_COMPLETED" in event_types
    assert "HTTP_REQUEST_COMPLETED" in event_types
    assert all(r.get("correlation_id") == "corr-p9-unit-001" for r in records)

    auth_records = [r for r in records if r.get("event_type") == "ACTION_AUTHORIZED"]
    exec_records = [r for r in records if r.get("event_type") == "ACTION_EXECUTION_RECORDED"]
    assert auth_records and "decision_id" in auth_records[0]["details"]
    assert exec_records and "execution_id" in exec_records[0]["details"]


def test_repo_packaging_and_env_template_contain_no_secrets_and_use_pinned_images() -> None:
    root = Path(__file__).resolve().parents[2]
    compose_text = (root / "docker-compose.yml").read_text(encoding="utf-8")
    dockerfile_text = (root / "Dockerfile").read_text(encoding="utf-8")
    env_example_text = (root / ".env.example").read_text(encoding="utf-8")

    assert "postgres:16.8-alpine" in compose_text
    assert "openpolicyagent/opa:1.4.2-static" in compose_text
    assert ":latest" not in compose_text
    assert ":latest" not in dockerfile_text
    assert "python:3.10.11-slim" in dockerfile_text
    assert "127.0.0.1:8000:8000" in compose_text
    # DB and OPA remain private inside gar_private (no host port bindings).
    assert "5432:" not in compose_text
    assert "8181:" not in compose_text

    assert "CHANGE_ME_LOCAL" in env_example_text
    assert "gar_local_test_pw" not in env_example_text
    assert "gar_local_test_pw" not in compose_text
    assert "gar-demo-token-" not in env_example_text

"""Phase 02 unit tests for gar.telemetry.v2 schema, OTel spans, redaction, degradation, and RBAC."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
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
from app.domain.states import DecisionOutcome, DecisionSource, TelemetryOutcomeCategory
from app.main import create_app
from app.registry import InMemoryAgentRegistry, build_temporary_seed_profiles
from app.telemetry import (
    TELEMETRY_SCHEMA_VERSION,
    BoundedTelemetryDispatcher,
    InMemoryTelemetryExporter,
    InMemoryTelemetryRepository,
    StructuredTelemetryLogger,
    build_telemetry_record_from_audit_event,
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


def test_build_telemetry_record_distinguishes_event_time_ingested_time_and_outcomes() -> None:
    earlier = datetime(2026, 11, 29, 9, 0, tzinfo=timezone.utc)
    ingested = earlier + timedelta(seconds=17)

    denied_evt = AuditEvent(
        event_id="evt_p02_denied",
        run_id="run_p02_001",
        action_id="act_p02_001",
        event_type="CAPABILITY_CHECK_DENIED",
        actor_type="system",
        actor_id="AGENT_REGISTRY",
        timestamp=earlier,
        correlation_id="corr_p02_001",
        build_version="0.10.0-p02",
        registry_version=2,
        policy_version="gar-policy-v1",
        details={
            "agent_profile_id": "expense_reader",
            "reason_code": "CAPABILITY_NOT_REGISTERED",
            "tool": "expense.submit_claim",
        },
    )
    rec = build_telemetry_record_from_audit_event(
        denied_evt,
        build_version="0.10.0-p02",
        tenant_id="tenant_demo",
        ingested_at=ingested,
        enrichment={"risk_tier": "MEDIUM", "asset_id": "ast_exp_reader"},
    )
    assert rec.schema_version == TELEMETRY_SCHEMA_VERSION
    assert rec.event_time == earlier
    assert rec.ingested_at == ingested
    assert rec.category == "policy"
    assert rec.outcome_category == TelemetryOutcomeCategory.DENIED
    assert rec.risk_tier == "MEDIUM"
    assert rec.asset_id == "ast_exp_reader"
    assert rec.latency_ms is None
    assert rec.input_tokens is None

    ambiguous_evt = AuditEvent(
        event_id="evt_p02_ambig",
        run_id="run_p02_001",
        action_id="act_p02_002",
        event_type="ACTION_EXECUTION_RECORDED",
        actor_type="system",
        actor_id="EXECUTOR",
        timestamp=earlier,
        correlation_id="corr_p02_001",
        build_version="0.10.0-p02",
        registry_version=2,
        policy_version="gar-policy-v1",
        details={"result_class": "AMBIGUOUS_TIMEOUT", "tool": "expense.submit_claim"},
    )
    ambig_rec = build_telemetry_record_from_audit_event(
        ambiguous_evt, build_version="0.10.0-p02"
    )
    assert ambig_rec.outcome_category == TelemetryOutcomeCategory.OUTCOME_UNKNOWN

    dep_evt = AuditEvent(
        event_id="evt_p02_dep",
        run_id="run_p02_001",
        event_type="ACTION_DENIED",
        actor_type="system",
        actor_id="PEP",
        timestamp=earlier,
        correlation_id="corr_p02_001",
        build_version="0.10.0-p02",
        registry_version=2,
        policy_version="gar-policy-v1",
        details={"error_code": "POLICY_UNAVAILABLE", "reason_code": "OPA_UNAVAILABLE"},
    )
    dep_rec = build_telemetry_record_from_audit_event(dep_evt, build_version="0.10.0-p02")
    assert dep_rec.outcome_category == TelemetryOutcomeCategory.DEPENDENCY_ERROR


def test_exporter_degradation_buffers_boundedly_and_never_blocks_runtime() -> None:
    store = InMemoryTelemetryRepository()
    exporter = InMemoryTelemetryExporter(always_fail=True)
    dispatcher = BoundedTelemetryDispatcher(store=store, exporter=exporter, max_queue_size=2)
    telemetry = StructuredTelemetryLogger(
        service_name="gar-api-p02",
        build_version="0.10.0-p02",
        logger=logging.getLogger("gar.unit.p02.degraded"),
        dispatcher=dispatcher,
    )

    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    workflow_store = _InMemoryWorkflowStore()
    for p in list_fixture_principals():
        workflow_store.upsert_principal(p)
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
                input_tokens=18,
                output_tokens=9,
                latency_ms=11,
            ),
            ModelTurnResult(proposals=(), assistant_message="Completed read."),
        )
    )
    settings = _UnitSettings(
        build_version="0.10.0-p02",
        auto_execute_runs=True,
        run_recovery_on_startup=False,
    )
    app = create_app(
        settings,
        registry=registry,
        store=workflow_store,
        policy_client=_AllowAllPolicyPort(),
        expense_store=expense_store,
        model_adapter=scripted,
        readiness_checker=lambda: (True, True),
        telemetry=telemetry,
        telemetry_store=store,
    )

    # Core runtime must succeed despite failing telemetry exporter.
    with TestClient(app) as client:
        res = client.post(
            "/v1/runs",
            headers={
                "X-GAR-Dev-Principal": "emp_101",
                "X-Correlation-ID": "corr-p02-degraded-1",
                "Idempotency-Key": "idem-p02-degraded-1",
            },
            json={"agent_profile_id": "expense_reader", "task": "List my claims"},
        )
        assert res.status_code == 201
        assert res.json()["state"] == "SUCCEEDED"

        summary_res = client.get(
            "/v1/telemetry/summary",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert summary_res.status_code == 200
        health = summary_res.json()["exporter_health"]
        assert health["status"] == "degraded"
        assert health["failure_count"] >= 3
        assert health["buffered_count"] == 2
        assert health["dropped_count"] >= 1
        assert health["last_error_code"] == "TELEMETRY_EXPORTER_UNAVAILABLE"

    exporter.set_always_fail(False)
    flushed = dispatcher.flush()
    assert flushed == 2
    assert dispatcher.health_snapshot().status == "healthy"
    assert len(exporter.exported_records) == 2


def test_telemetry_summary_never_fabricates_zero_metrics_when_samples_missing() -> None:
    store = InMemoryTelemetryRepository()
    earlier = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
    evt = AuditEvent(
        event_id="evt_missing_metrics",
        run_id="run_missing_001",
        event_type="RUN_CREATED",
        actor_type="principal",
        actor_id="emp_101",
        timestamp=earlier,
        correlation_id="corr_missing_001",
        build_version="0.10.0-p02",
        registry_version=1,
        policy_version="p1",
        details={"agent_profile_id": "expense_reader"},
    )
    store.save_telemetry_record(
        build_telemetry_record_from_audit_event(evt, build_version="0.10.0-p02")
    )
    summary = store.summarize_telemetry(
        tenant_id="tenant_demo",
        created_after=earlier - timedelta(minutes=5),
        created_before=earlier + timedelta(minutes=5),
    )
    assert summary["total_events"] == 1
    assert summary["latency_sample_count"] == 0
    assert summary["median_latency_ms"] is None
    assert summary["p95_latency_ms"] is None
    assert summary["token_sample_count"] == 0
    assert summary["input_tokens_total"] is None
    assert summary["output_tokens_total"] is None
    disclosures = summary["missing_data_disclosures"]
    assert isinstance(disclosures, tuple)
    assert any("Latency percentiles are null" in d for d in disclosures)
    assert any("Token totals are null" in d for d in disclosures)


def test_telemetry_api_rbac_redaction_and_feedback_isolation() -> None:
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    workflow_store = _InMemoryWorkflowStore()
    for p in list_fixture_principals():
        workflow_store.upsert_principal(p)
    expense_store = InMemoryExpenseStore(default_seed_claims())
    exporter = InMemoryTelemetryExporter()
    telemetry_store = InMemoryTelemetryRepository()
    telemetry = StructuredTelemetryLogger(
        service_name="gar-api-p02",
        build_version="0.10.0-p02",
        logger=logging.getLogger("gar.unit.p02.rbac"),
        telemetry_store=telemetry_store,
        exporter=exporter,
    )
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
                input_tokens=20,
                output_tokens=8,
                latency_ms=15,
            ),
            ModelTurnResult(proposals=(), assistant_message="Done."),
        )
    )
    settings = _UnitSettings(
        build_version="0.10.0-p02",
        auto_execute_runs=True,
        run_recovery_on_startup=False,
    )
    app = create_app(
        settings,
        registry=registry,
        store=workflow_store,
        policy_client=_AllowAllPolicyPort(),
        expense_store=expense_store,
        model_adapter=scripted,
        readiness_checker=lambda: (True, True),
        telemetry=telemetry,
        telemetry_store=telemetry_store,
    )

    secret_jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJlbXBfMTAxIn0.secretSignature999"  # noqa: S105
    secret_ghp = "ghp_" + "0123456789abcdefghijklmnopqrstuvwxyz"

    with TestClient(app) as client:
        create_res = client.post(
            "/v1/runs",
            headers={
                "X-GAR-Dev-Principal": "emp_101",
                "X-Correlation-ID": "corr-p02-rbac-1",
                "Idempotency-Key": "idem-p02-rbac-1",
            },
            json={
                "agent_profile_id": "expense_reader",
                "task": f"Check expenses token={secret_jwt}",
            },
        )
        assert create_res.status_code == 201
        run_id = create_res.json()["run_id"]

        # Fleet-wide summary & unfiltered telemetry require operator/approver
        assert (
            client.get("/v1/telemetry/records", headers={"X-GAR-Dev-Principal": "emp_101"}).status_code
            == 403
        )
        assert (
            client.get("/v1/telemetry/summary", headers={"X-GAR-Dev-Principal": "emp_101"}).status_code
            == 403
        )
        # Other requester cannot read emp_101's run telemetry or submit feedback
        assert (
            client.get(
                f"/v1/telemetry/records?run_id={run_id}",
                headers={"X-GAR-Dev-Principal": "emp_202"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/v1/runs/{run_id}/feedback",
                headers={"X-GAR-Dev-Principal": "emp_202"},
                json={"rating": "HELPFUL", "category": "outcome_quality"},
            ).status_code
            == 403
        )

        # Run owner can read telemetry for own run & submit redacted feedback
        own_tel = client.get(
            f"/v1/telemetry/records?run_id={run_id}",
            headers={"X-GAR-Dev-Principal": "emp_101"},
        )
        assert own_tel.status_code == 200
        assert own_tel.json()["total"] >= 4
        assert "secretSignature999" not in own_tel.text

        fb_res = client.post(
            f"/v1/runs/{run_id}/feedback",
            headers={"X-GAR-Dev-Principal": "emp_101", "X-Correlation-ID": "corr-p02-fb"},
            json={
                "rating": "FLAGGED",
                "category": "latency",
                "comment": f"Slow when passing {secret_ghp}",
            },
        )
        assert fb_res.status_code == 201
        assert secret_ghp not in fb_res.text
        assert "[REDACTED" in (fb_res.json()["comment"] or "")

        fb_list = client.get(
            f"/v1/runs/{run_id}/feedback",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert fb_list.status_code == 200
        assert fb_list.json()["total"] == 1

        # Operator summary captures aggregated token & latency counts
        ops_summary = client.get(
            "/v1/telemetry/summary",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert ops_summary.status_code == 200
        summary_body = ops_summary.json()
        assert summary_body["total_events"] >= 5
        assert summary_body["input_tokens_total"] == 20
        assert summary_body["output_tokens_total"] == 8
        assert summary_body["median_latency_ms"] is not None

        exported_json = json.dumps(
            [{"attributes": dict(r.attributes), "event_type": r.event_type} for r in exporter.exported_records]
        )
        assert "Slow when passing" not in exported_json
        assert secret_ghp not in exported_json
        assert "secretSignature999" not in exported_json

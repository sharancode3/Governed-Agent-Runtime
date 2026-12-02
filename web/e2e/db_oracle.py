"""Disposable database bootstrap and authoritative backend oracle for Phase 7 Playwright E2E."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict

from app.configuration.settings import Settings
from app.demo import run_reset
from app.domain.entities import (
    Action,
    AuditEvent,
    CanonicalAction,
    PrincipalContext,
    Run,
    RunBudget,
    ToolExecution,
)
from app.domain.states import ActionState, ErrorCode, RunState, ToolResultClass
from app.persistence import (
    PostgresAgentRegistry,
    PostgresPersistenceRepository,
    create_connection_pool,
)
from app.registry import ASSISTANT_PROFILE_ID, OPERATION_EXPENSE_CREATE_DRAFT
from app.tools import PostgresExpenseStore


class _E2ESettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


def _require_disposable_dsn() -> str:
    dsn = os.environ.get("GAR_TEST_DATABASE_URL", "").strip()
    if not dsn:
        raise RuntimeError("GAR_TEST_DATABASE_URL must point to the disposable E2E database.")
    parsed = urlparse(dsn)
    host = (parsed.hostname or "").strip().lower()
    db_name = parsed.path.lstrip("/").split("?")[0].strip().lower()
    if not parsed.scheme or not host or not db_name:
        raise RuntimeError("GAR_TEST_DATABASE_URL is malformed; expected postgresql+psycopg://.../<db_name>.")
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError(
            f"Refusing to run E2E oracle against non-local host '{host}'. "
            "Only local loopback (127.0.0.1, localhost, ::1) is permitted."
        )
    if db_name in {"gar", "postgres", "template0", "template1"} or not db_name.endswith("_test"):
        raise RuntimeError(
            f"Refusing to run E2E oracle against non-test database '{db_name}'. "
            "Use an isolated *_test database such as gar_e2e_test."
        )
    return dsn


def _verify_disposable_db_identity_readonly(dsn: str) -> None:
    import psycopg

    expected_db = urlparse(dsn).path.lstrip("/").split("?")[0].strip().lower()
    raw_dsn = dsn.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(raw_dsn, connect_timeout=5) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), inet_server_addr()::text")
            row = cur.fetchone()
    if row is None or str(row[0]).strip().lower() != expected_db:
        raise RuntimeError(
            f"Database identity check failed: expected '{expected_db}', got '{row[0] if row else None}'."
        )


def _cmd_reset_seed(dsn: str) -> dict[str, Any]:
    _verify_disposable_db_identity_readonly(dsn)
    settings = _E2ESettings(
        environment="test",
        database_url=SecretStr(dsn),
        model_provider="scripted",
        model_name="scripted-deterministic-v1",
        auto_execute_runs=True,
    )
    out = run_reset(settings, reseed=True)
    return {
        "status": out["status"],
        "configured_model_ref": out["configured_model_ref"],
        "seeded_profiles": out["seeded_profiles"],
    }


def _cmd_seed_recovery(dsn: str) -> dict[str, Any]:
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    try:
        repo = PostgresPersistenceRepository(pool)
        now = datetime.now(timezone.utc)
        run_id = f"run_e2e_rec_{uuid4().hex[:8]}"
        act_id = f"act_e2e_rec_{uuid4().hex[:8]}"
        idem_key = f"dk_e2e_absent_{uuid4().hex[:8]}"

        repo.save_run(
            Run(
                run_id=run_id,
                principal_id="emp_101",
                tenant_id="tenant_demo",
                agent_profile_id=ASSISTANT_PROFILE_ID,
                agent_profile_version=1,
                policy_version="demo-policy-1",
                build_version="0.10.0-e2e",
                task_summary="Ambiguous E2E draft creation awaiting recovery",
                budget=RunBudget(max_model_turns=8, max_action_proposals=12),
                created_at=now,
                updated_at=now,
                correlation_id="corr_e2e_rec",
                state=RunState.NEEDS_RECONCILIATION,
                failure_code=ErrorCode.OUTCOME_UNKNOWN,
                effective_model_ref="scripted-deterministic-v1",
            )
        )
        canonical = CanonicalAction(
            tool=OPERATION_EXPENSE_CREATE_DRAFT,
            target={"owner_id": "emp_101"},
            arguments={
                "amount_minor": 12500,
                "currency": "INR",
                "merchant": "Synthetic Hotel E2E",
                "receipt_ref": "rcpt_e2e_rec",
            },
            resource_version=None,
        )
        action = Action(
            action_id=act_id,
            run_id=run_id,
            action_digest=canonical.compute_digest(
                action_id=act_id,
                principal_id="emp_101",
                tenant_id="tenant_demo",
                agent_profile_id=ASSISTANT_PROFILE_ID,
                agent_profile_version=1,
            ),
            canonical_action=canonical,
            idempotency_key=idem_key,
            state=ActionState.OUTCOME_UNKNOWN,
            attempt_count=1,
            failure_code=ErrorCode.OUTCOME_UNKNOWN,
            result_class=ToolResultClass.AMBIGUOUS_TIMEOUT,
            created_at=now,
            updated_at=now,
        )
        repo.save_action(action)
        repo.save_tool_execution(
            ToolExecution(
                execution_id=f"exec_{uuid4().hex[:12]}",
                action_id=act_id,
                downstream_idempotency_key=idem_key,
                attempt_sequence=1,
                dispatched_at=now,
                responded_at=now,
                result_class=ToolResultClass.AMBIGUOUS_TIMEOUT,
                error_code=ErrorCode.OUTCOME_UNKNOWN,
            )
        )
        repo.append_audit_event(
            AuditEvent(
                event_id=f"evt_{uuid4().hex[:12]}",
                run_id=run_id,
                action_id=act_id,
                event_type="ACTION_OUTCOME_UNKNOWN",
                actor_type="system",
                actor_id="EXECUTOR",
                timestamp=now,
                correlation_id="corr_e2e_rec",
                build_version="0.10.0-e2e",
                registry_version=1,
                policy_version="demo-policy-1",
            )
        )
        return {
            "run_id": run_id,
            "action_id": act_id,
            "downstream_idempotency_key": idem_key,
        }
    finally:
        pool.close()


def _cmd_inspect_state(
    dsn: str,
    *,
    run_id: str | None = None,
    action_id: str | None = None,
    approval_id: str | None = None,
    profile_id: str | None = None,
    downstream_key: str | None = None,
) -> dict[str, Any]:
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    try:
        repo = PostgresPersistenceRepository(pool)
        registry = PostgresAgentRegistry(pool)
        expense_store = PostgresExpenseStore(pool)

        claims_emp101 = expense_store.read_claims(
            requester_id="emp_101",
            tenant_id="tenant_demo",
            owner_id="emp_101",
            status="all",
        )
        claim_001 = expense_store.get_claim("claim_demo_001")
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM synthetic_claims")
                row = cur.fetchone()
                total_claims = int(row[0]) if row else 0

        out: dict[str, Any] = {
            "total_claims": total_claims,
            "emp101_claims_count": len(claims_emp101),
            "claim_demo_001_status": claim_001.status if claim_001 else None,
        }

        if run_id:
            run_obj = repo.get_run(run_id)
            events, total_evts = repo.list_audit_events_paginated(run_id, limit=100, offset=0)
            actions = repo.list_actions_for_run(run_id)
            out["run"] = {
                "run_id": run_obj.run_id,
                "state": run_obj.state.value,
                "agent_profile_id": run_obj.agent_profile_id,
                "agent_profile_version": run_obj.agent_profile_version,
                "effective_model_ref": run_obj.effective_model_ref,
                "pending_approval_id": run_obj.pending_approval_id,
                "failure_code": run_obj.failure_code.value if run_obj.failure_code else None,
            } if run_obj else None
            out["events"] = [
                {
                    "event_type": e.event_type,
                    "actor_id": e.actor_id,
                    "details": e.details,
                }
                for e in events
            ]
            out["events_total"] = total_evts
            out["run_actions"] = [
                {
                    "action_id": a.action_id,
                    "state": a.state.value,
                    "attempt_count": a.attempt_count,
                    "failure_code": a.failure_code.value if a.failure_code else None,
                }
                for a in actions
            ]

        if action_id:
            act_obj = repo.get_action(action_id)
            res_obj = repo.get_action_resolution(action_id)
            out["action"] = {
                "action_id": act_obj.action_id,
                "state": act_obj.state.value,
                "attempt_count": act_obj.attempt_count,
                "failure_code": act_obj.failure_code.value if act_obj.failure_code else None,
            } if act_obj else None
            out["manual_resolution"] = {
                "resolution": res_obj.resolution.value,
                "evidence_ref": res_obj.evidence_ref,
                "operator_id": res_obj.operator_id,
            } if res_obj else None

        if approval_id:
            apr_obj = repo.get_approval(approval_id)
            out["approval"] = {
                "approval_id": apr_obj.approval_id,
                "status": apr_obj.status.value,
                "approver_id": apr_obj.approver_id,
            } if apr_obj else None

        if profile_id:
            versions = registry.list_profile_versions(profile_id)
            out["profile_versions"] = [
                {
                    "profile_version": v.profile_version,
                    "lifecycle_state": v.lifecycle_state.value,
                    "is_active": v.is_active,
                    "enabled": v.enabled,
                }
                for v in versions
            ]

        if downstream_key:
            out["downstream_op_present"] = (
                expense_store.lookup_idempotent_operation(downstream_key) is not None
            )

        # Avoid leaking raw PrincipalContext in unused helper
        _ = PrincipalContext
        return out
    finally:
        pool.close()


def main(argv: list[str]) -> int:
    dsn = _require_disposable_dsn()
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "reset_seed":
        print(json.dumps(_cmd_reset_seed(dsn)))
        return 0
    if cmd == "seed_recovery":
        print(json.dumps(_cmd_seed_recovery(dsn)))
        return 0
    if cmd == "inspect_state":
        raw_payload = json.loads(argv[2]) if len(argv) > 2 else {}
        print(json.dumps(_cmd_inspect_state(dsn, **raw_payload)))
        return 0
    raise RuntimeError(f"Unsupported command: {cmd}")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

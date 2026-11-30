"""Direct HTTP API contract, auth fixture, request-size, schema, and OpenAPI tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict

from app.configuration.settings import Settings
from app.domain.entities import (
    Action,
    AgentRegistration,
    Approval,
    AuditEvent,
    AuthorizationDecision,
    PrincipalContext,
    Run,
    RunBudget,
    ToolExecution,
)
from app.domain.states import (
    ActionState,
    ApprovalState,
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
    RunState,
    validate_run_transition,
)
from app.main import create_app
from app.registry import InMemoryAgentRegistry


class _TestSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


class _InMemoryWorkflowStore:
    """Thread-safe in-memory WorkflowStorePort for fast HTTP API contract tests."""

    def __init__(self) -> None:
        self._lock = Lock()
        self.principals: dict[str, PrincipalContext] = {}
        self.runs: dict[str, Run] = {}
        self.run_idem: dict[tuple[str, str, str], tuple[str, str]] = {}
        self.actions: dict[str, Action] = {}
        self.decisions: dict[str, AuthorizationDecision] = {}
        self.approvals: dict[str, Approval] = {}
        self.executions: dict[str, ToolExecution] = {}
        self.events: list[AuditEvent] = []

    def upsert_principal(self, principal: PrincipalContext) -> None:
        with self._lock:
            self.principals[principal.principal_id] = principal

    def get_principal(self, principal_id: str) -> PrincipalContext | None:
        return self.principals.get(principal_id)

    def create_run_idempotent(self, *, run: Run, request_hash: str) -> tuple[Run, bool]:
        with self._lock:
            if run.idempotency_key is not None:
                key = (run.principal_id, run.agent_profile_id, run.idempotency_key)
                existing = self.run_idem.get(key)
                if existing is not None:
                    existing_run_id, existing_hash = existing
                    if existing_hash != request_hash:
                        raise DomainViolationError(
                            ErrorCode.IDEMPOTENCY_CONFLICT,
                            "Idempotency-Key reused with a different normalized run request.",
                        )
                    return self.runs[existing_run_id], True
                self.run_idem[key] = (run.run_id, request_hash)
            self.runs[run.run_id] = run
            return run, False

    def save_run(self, run: Run) -> None:
        with self._lock:
            self.runs[run.run_id] = run

    def get_run(self, run_id: str) -> Run | None:
        return self.runs.get(run_id)

    def save_action(self, action: Action) -> None:
        with self._lock:
            self.actions[action.action_id] = action

    def get_action(self, action_id: str) -> Action | None:
        return self.actions.get(action_id)

    def save_decision(self, decision: AuthorizationDecision) -> None:
        with self._lock:
            self.decisions[decision.decision_id] = decision

    def save_approval(self, approval: Approval) -> None:
        with self._lock:
            self.approvals[approval.approval_id] = approval

    def get_approval(self, approval_id: str) -> Approval | None:
        return self.approvals.get(approval_id)

    def save_tool_execution(self, execution: ToolExecution) -> None:
        with self._lock:
            self.executions[execution.execution_id] = execution

    def append_audit_event(self, event: AuditEvent) -> None:
        with self._lock:
            self.events.append(event)

    def list_actions_for_run(self, run_id: str) -> list[Action]:
        return [a for a in self.actions.values() if a.run_id == run_id]

    def list_audit_events_paginated(
        self, run_id: str, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[AuditEvent], int]:
        matched = [e for e in self.events if e.run_id == run_id]
        return matched[offset : offset + limit], len(matched)

    def list_runs_scoped(
        self,
        *,
        tenant_id: str,
        principal_id: str | None = None,
        state: RunState | None = None,
        agent_profile_id: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Run], int]:
        matched: list[Run] = []
        for run in self.runs.values():
            if run.tenant_id != tenant_id:
                continue
            if principal_id is not None and run.principal_id != principal_id:
                continue
            if state is not None and run.state != state:
                continue
            if agent_profile_id is not None and run.agent_profile_id != agent_profile_id:
                continue
            if created_after is not None and run.created_at < created_after:
                continue
            if created_before is not None and run.created_at > created_before:
                continue
            matched.append(run)
        matched.sort(key=lambda r: (r.created_at, r.run_id), reverse=True)
        return matched[offset : offset + limit], len(matched)

    def list_approvals_scoped(
        self,
        *,
        tenant_id: str,
        status: ApprovalState | None = ApprovalState.PENDING,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[tuple[Approval, Action, AuthorizationDecision | None]], int]:
        rows: list[tuple[Approval, Action, AuthorizationDecision | None]] = []
        for apr in self.approvals.values():
            run = self.runs.get(apr.run_id)
            act = self.actions.get(apr.action_id)
            if run is None or act is None or run.tenant_id != tenant_id:
                continue
            if status is not None and apr.status != status:
                continue
            dec = (
                self.decisions.get(act.authorization_decision_id)
                if act.authorization_decision_id
                else None
            )
            rows.append((apr, act, dec))
        rows.sort(key=lambda item: item[0].created_at, reverse=True)
        return rows[offset : offset + limit], len(rows)

    def get_approval_with_context(
        self, approval_id: str
    ) -> tuple[Approval, Action, Run, AuthorizationDecision | None] | None:
        apr = self.approvals.get(approval_id)
        if apr is None:
            return None
        act = self.actions.get(apr.action_id)
        run = self.runs.get(apr.run_id)
        if act is None or run is None:
            return None
        dec = (
            self.decisions.get(act.authorization_decision_id)
            if act.authorization_decision_id
            else None
        )
        return apr, act, run, dec

    def decide_approval_atomically(
        self,
        *,
        approval_id: str,
        decision: ApprovalState,
        approver: PrincipalContext,
        comment: str | None,
        build_version: str,
        now: datetime,
    ) -> tuple[Approval, Action, Run, bool, bool]:
        raise NotImplementedError

    def cancel_run_atomically(
        self,
        *,
        run_id: str,
        actor: PrincipalContext,
        reason: str,
        build_version: str,
        now: datetime,
    ) -> tuple[Run, bool]:
        with self._lock:
            run = self.runs.get(run_id)
            if run is None:
                raise DomainViolationError(ErrorCode.NOT_FOUND, f"Run '{run_id}' was not found.")
            if not (
                (run.principal_id == actor.principal_id and run.tenant_id == actor.tenant_id)
                or ("operator" in actor.roles and run.tenant_id == actor.tenant_id)
            ):
                raise DomainViolationError(ErrorCode.FORBIDDEN, "Not authorized to cancel Run.")
            validate_run_transition(run.state, RunState.CANCELLED)
            run.transition_to(RunState.CANCELLED, now=now, limit_reason=reason)
            self.events.append(
                AuditEvent(
                    event_id=f"evt_{uuid4().hex[:16]}",
                    run_id=run.run_id,
                    event_type="RUN_CANCELLED",
                    actor_type="principal",
                    actor_id=actor.principal_id,
                    timestamp=now,
                    correlation_id=run.correlation_id,
                    build_version=build_version,
                    details={"reason": reason},
                )
            )
            return run, False

    def commit_transition_atomically(
        self,
        *,
        run: Run,
        action: Action | None = None,
        decision: AuthorizationDecision | None = None,
        approval: Approval | None = None,
        execution: ToolExecution | None = None,
        event: AuditEvent | None = None,
    ) -> None:
        self.save_run(run)
        if action is not None:
            self.save_action(action)
        if decision is not None:
            self.save_decision(decision)
        if approval is not None:
            self.save_approval(approval)
        if execution is not None:
            self.save_tool_execution(execution)
        if event is not None:
            self.append_audit_event(event)

    def reserve_model_turn_atomically(
        self,
        *,
        run_id: str,
        build_version: str,
        now: datetime,
    ) -> tuple[Run, bool]:
        with self._lock:
            run = self.runs.get(run_id)
            if run is None:
                raise DomainViolationError(ErrorCode.NOT_FOUND, f"Run '{run_id}' not found.")
            if run.state == RunState.LIMIT_REACHED:
                return run, False
            if run.state != RunState.RUNNING:
                raise DomainViolationError(ErrorCode.CONFLICT, f"Invalid state {run.state.value}.")
            if run.consumed_model_turns >= run.budget.max_model_turns:
                run.transition_to(
                    RunState.LIMIT_REACHED,
                    now=now,
                    limit_reason="MODEL_TURN_BUDGET_EXCEEDED",
                )
                return run, False
            run.reserve_model_turn(now=now)
            return run, True

    def reserve_action_proposal_atomically(
        self,
        *,
        run_id: str,
        build_version: str,
        now: datetime,
    ) -> tuple[Run, bool]:
        with self._lock:
            run = self.runs.get(run_id)
            if run is None:
                raise DomainViolationError(ErrorCode.NOT_FOUND, f"Run '{run_id}' not found.")
            if run.state == RunState.LIMIT_REACHED:
                return run, False
            if run.state != RunState.RUNNING:
                raise DomainViolationError(ErrorCode.CONFLICT, f"Invalid state {run.state.value}.")
            if run.consumed_action_proposals >= run.budget.max_action_proposals:
                run.transition_to(
                    RunState.LIMIT_REACHED,
                    now=now,
                    limit_reason="ACTION_PROPOSAL_BUDGET_EXCEEDED",
                )
                return run, False
            run.reserve_action_proposal(now=now)
            return run, True

    def list_tool_executions(self, action_id: str) -> list[ToolExecution]:
        return sorted(
            [e for e in self.executions.values() if e.action_id == action_id],
            key=lambda e: e.attempt_sequence,
        )

    def list_stale_pending_approvals(
        self, *, now: datetime
    ) -> list[tuple[Approval, Action, Run]]:
        items: list[tuple[Approval, Action, Run]] = []
        for apr in self.approvals.values():
            if apr.status == ApprovalState.PENDING and apr.expires_at <= now:
                act = self.actions.get(apr.action_id)
                run = self.runs.get(apr.run_id)
                if act is not None and run is not None:
                    items.append((apr, act, run))
        return items

    def list_recoverable_actions(
        self,
    ) -> list[tuple[Action, Run, Approval | None]]:
        items: list[tuple[Action, Run, Approval | None]] = []
        for act in self.actions.values():
            run = self.runs.get(act.run_id)
            if run is None:
                continue
            apr = self.approvals.get(act.approval_id) if act.approval_id else None
            if act.state in (
                ActionState.EXECUTING,
                ActionState.OUTCOME_UNKNOWN,
                ActionState.AUTHORIZED,
            ) or (
                act.state == ActionState.PENDING_APPROVAL
                and apr is not None
                and apr.status == ApprovalState.APPROVED
            ):
                items.append((act, run, apr))
        return items

    def expire_approval_if_pending(
        self,
        *,
        approval_id: str,
        build_version: str,
        now: datetime,
    ) -> bool:
        with self._lock:
            apr = self.approvals.get(approval_id)
            if apr is None or apr.status != ApprovalState.PENDING or now < apr.expires_at:
                return False
            act = self.actions.get(apr.action_id)
            run = self.runs.get(apr.run_id)
            if act is None or run is None:
                return False
            apr.expire()
            if act.state == ActionState.PENDING_APPROVAL:
                act.mark_expired(now=now)
            if run.state == RunState.WAITING_FOR_APPROVAL:
                run.transition_to(
                    RunState.DENIED,
                    now=now,
                    failure_code=ErrorCode.APPROVAL_EXPIRED,
                )
            self.events.append(
                AuditEvent(
                    event_id=f"evt_{uuid4().hex[:16]}",
                    run_id=run.run_id,
                    action_id=act.action_id,
                    event_type="APPROVAL_EXPIRED",
                    actor_type="system",
                    actor_id="RECOVERY_SCANNER",
                    timestamp=now,
                    correlation_id=run.correlation_id,
                    build_version=build_version,
                    details={"approval_id": apr.approval_id},
                )
            )
            return True


class _DummyPolicy:
    def evaluate(
        self,
        *,
        action_id: str,
        input_digest: str,
        policy_input: Any,
    ) -> AuthorizationDecision:
        return AuthorizationDecision(
            decision_id=f"dec_{uuid4().hex[:12]}",
            action_id=action_id,
            source=DecisionSource.OPA,
            decision=DecisionOutcome.ALLOW,
            reason_code="DUMMY",
            input_digest=input_digest,
            evaluated_at=datetime.now(timezone.utc),
            policy_id="expense-policy",
            policy_version="demo-policy-1",
            obligations=(),
        )


def _make_client(
    *,
    settings: Settings | None = None,
    registry: InMemoryAgentRegistry | None = None,
    store: _InMemoryWorkflowStore | None = None,
    readiness: tuple[bool, bool] = (True, True),
) -> tuple[TestClient, _InMemoryWorkflowStore]:
    resolved_store = store or _InMemoryWorkflowStore()
    resolved_registry = registry or InMemoryAgentRegistry.with_p0_seed()
    app = create_app(
        settings or _TestSettings(environment="test", database_url=SecretStr("postgresql://u:p@127.0.0.1:5432/db")),
        registry=resolved_registry,
        store=resolved_store,
        policy_client=_DummyPolicy(),
        readiness_checker=lambda: readiness,
    )
    return TestClient(app), resolved_store


def test_auth_fixtures_fail_closed_and_block_disabled_dev_shortcut() -> None:
    """Missing/bad auth fails with 401; disabled dev header or fail_closed auth_mode blocks shortcuts."""
    client, _ = _make_client()

    assert client.get("/v1/agents").status_code == 401
    assert (
        client.get("/v1/agents", headers={"Authorization": "Bearer wrong-token"}).status_code == 401
    )
    assert (
        client.get("/v1/agents", headers={"X-GAR-Dev-Principal": "unknown_user"}).status_code == 401
    )

    no_shortcut_client, _ = _make_client(
        settings=_TestSettings(environment="ci", allow_dev_identity_fixture=False)
    )
    assert (
        no_shortcut_client.get(
            "/v1/agents", headers={"X-GAR-Dev-Principal": "emp_101"}
        ).status_code
        == 401
    )

    prod_guard_client, _ = _make_client(
        settings=_TestSettings(environment="ci", auth_mode="fail_closed_unconfigured")
    )
    assert (
        prod_guard_client.get(
            "/v1/agents", headers={"Authorization": "Bearer gar-demo-token-emp101"}
        ).status_code
        == 401
    )


def test_agent_catalog_and_unavailable_profile_hide_private_config() -> None:
    """Catalog filters by caller role; disabled or unknown profiles expose no configuration."""
    disabled_profile = AgentRegistration(
        profile_id="disabled_ops_agent",
        profile_version=1,
        owner_id="secret_owner_internal",
        enabled=False,
        capabilities=frozenset({"expense.secret_op"}),
        model_ref="private-model-id",
        policy_bundle_ref="private-policy-1",
        budget=RunBudget(max_model_turns=5, max_action_proposals=5),
        allowed_roles=frozenset({"requester"}),
        created_at=datetime(2026, 11, 29, 0, 0, tzinfo=timezone.utc),
    )
    reg = InMemoryAgentRegistry(
        [*InMemoryAgentRegistry.with_p0_seed().list_accessible_profiles(
            PrincipalContext("emp_101", frozenset({"requester"}), "tenant_demo", "seed")
        ), disabled_profile]
    )
    client, _ = _make_client(registry=reg)

    req_list = client.get(
        "/v1/agents", headers={"Authorization": "Bearer gar-demo-token-emp101"}
    )
    assert req_list.status_code == 200
    ids = [item["agent_profile_id"] for item in req_list.json()["agents"]]
    assert ids == ["expense_assistant", "expense_reader"]
    assert "secret_owner_internal" not in req_list.text

    approver_list = client.get(
        "/v1/agents", headers={"Authorization": "Bearer gar-demo-token-mgr901"}
    )
    assert approver_list.status_code == 200
    assert approver_list.json()["agents"] == []

    disabled_res = client.get(
        "/v1/agents/disabled_ops_agent",
        headers={"Authorization": "Bearer gar-demo-token-emp101"},
    )
    assert disabled_res.status_code == 403
    assert disabled_res.json()["error"]["code"] == "AGENT_PROFILE_DISABLED"
    assert "expense.secret_op" not in disabled_res.text
    assert "private-model-id" not in disabled_res.text

    unknown_res = client.get(
        "/v1/agents/does_not_exist",
        headers={"Authorization": "Bearer gar-demo-token-emp101"},
    )
    assert unknown_res.status_code == 404
    assert unknown_res.json()["error"]["code"] == "AGENT_PROFILE_NOT_FOUND"


def test_create_run_rejects_extra_security_fields_bad_json_and_oversized_body() -> None:
    """Strict schemas forbid identity spoofing fields, invalid JSON, missing idempotency, and oversized payloads."""
    small_settings = _TestSettings(environment="test", max_request_body_bytes=1024)
    client, store = _make_client(settings=small_settings)
    headers = {
        "Authorization": "Bearer gar-demo-token-emp101",
        "Idempotency-Key": "idem_run_1",
    }

    # Forged principal/role/tenant/capability fields must fail 422 before creating any run.
    for extra in (
        {"principal_id": "ops_001"},
        {"role": "operator"},
        {"roles": ["operator", "approver"]},
        {"tenant_id": "other_tenant"},
        {"capabilities": ["expense.release_funds"]},
    ):
        payload = {"task": "Create hotel draft", "agent_profile_id": "expense_assistant", **extra}
        res = client.post("/v1/runs", json=payload, headers=headers)
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"

    assert len(store.runs) == 0

    # Missing Idempotency-Key fails 422
    no_idem = client.post(
        "/v1/runs",
        json={"task": "Create hotel draft", "agent_profile_id": "expense_assistant"},
        headers={"Authorization": "Bearer gar-demo-token-emp101"},
    )
    assert no_idem.status_code == 422

    # Malformed JSON returns safe envelope
    bad_json = client.post(
        "/v1/runs",
        content=b"{malformed json",
        headers={**headers, "Content-Type": "application/json"},
    )
    assert bad_json.status_code == 422
    assert "Traceback" not in bad_json.text

    # Oversized body (>1024 bytes) fails 413 safely
    huge = client.post(
        "/v1/runs",
        json={"task": "A" * 1500, "agent_profile_id": "expense_assistant"},
        headers=headers,
    )
    assert huge.status_code == 413
    assert huge.json()["error"]["code"] == "VALIDATION_ERROR"


def test_openapi_schema_matches_documented_routes_and_health_readiness() -> None:
    """Generated OpenAPI covers all Phase 5 routes and strict schemas; readiness reflects dependency states."""
    client_up, _ = _make_client(readiness=(True, True))
    ready_res = client_up.get("/health/ready")
    assert ready_res.status_code == 200
    assert ready_res.json()["status"] == "ready"
    assert ready_res.json()["dependencies"] == {"postgres": "ready", "opa": "ready"}

    client_partial, _ = _make_client(readiness=(True, False))
    not_ready = client_partial.get("/health/ready")
    assert not_ready.status_code == 503
    assert not_ready.json()["dependencies"] == {"postgres": "ready", "opa": "unavailable"}

    schema = client_up.get("/openapi.json").json()
    expected_paths = {
        "/health/live": {"get"},
        "/health/ready": {"get"},
        "/v1/agents": {"get"},
        "/v1/agents/{agent_profile_id}": {"get"},
        "/v1/runs": {"get", "post"},
        "/v1/runs/{run_id}": {"get"},
        "/v1/runs/{run_id}/events": {"get"},
        "/v1/runs/{run_id}/cancel": {"post"},
        "/v1/approvals": {"get"},
        "/v1/approvals/{approval_id}": {"get"},
        "/v1/approvals/{approval_id}/decision": {"post"},
    }
    for path, methods in expected_paths.items():
        assert path in schema["paths"]
        assert methods.issubset(set(schema["paths"][path].keys()))

    create_run_props = schema["components"]["schemas"]["CreateRunRequest"]["properties"]
    assert "principal_id" not in create_run_props
    assert "roles" not in create_run_props
    assert schema["components"]["schemas"]["CreateRunRequest"]["additionalProperties"] is False
    assert (
        schema["components"]["schemas"]["ApprovalDecisionRequest"]["additionalProperties"] is False
    )
    assert "RunListResponse" in schema["components"]["schemas"]
    assert "RunSummaryItem" in schema["components"]["schemas"]


def test_list_runs_enforces_scoping_ordering_filters_and_bounded_pagination() -> None:
    """GET /v1/runs isolates requester vs operator scope, validates bounds, and orders deterministically."""
    client, store = _make_client()
    t0 = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
    # Seed runs across emp_101, emp_202, and a foreign tenant in same store.
    runs = [
        Run(
            run_id="run_a_emp101",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id="expense_assistant",
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0",
            task_summary="Emp101 oldest draft",
            budget=RunBudget(max_model_turns=8, max_action_proposals=12),
            created_at=t0,
            updated_at=t0,
            correlation_id="corr_a",
            state=RunState.SUCCEEDED,
            effective_model_ref="scripted-deterministic-v1",
        ),
        Run(
            run_id="run_b_emp101",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id="expense_reader",
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0",
            task_summary="Emp101 tie-break A with sk-live-secret99999999",
            budget=RunBudget(max_model_turns=8, max_action_proposals=12),
            created_at=t0 + timedelta(minutes=5),
            updated_at=t0 + timedelta(minutes=5),
            correlation_id="corr_b",
            state=RunState.RUNNING,
            effective_model_ref="scripted-deterministic-v1",
        ),
        Run(
            run_id="run_c_emp101",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id="expense_assistant",
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0",
            task_summary="Emp101 tie-break C",
            budget=RunBudget(max_model_turns=8, max_action_proposals=12),
            created_at=t0 + timedelta(minutes=5),
            updated_at=t0 + timedelta(minutes=5),
            correlation_id="corr_c",
            state=RunState.DENIED,
            effective_model_ref="scripted-deterministic-v1",
        ),
        Run(
            run_id="run_d_emp202",
            principal_id="emp_202",
            tenant_id="tenant_demo",
            agent_profile_id="expense_reader",
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0",
            task_summary="Emp202 private run",
            budget=RunBudget(max_model_turns=8, max_action_proposals=12),
            created_at=t0 + timedelta(minutes=10),
            updated_at=t0 + timedelta(minutes=10),
            correlation_id="corr_d",
            state=RunState.SUCCEEDED,
            effective_model_ref="scripted-deterministic-v1",
        ),
        Run(
            run_id="run_e_other_tenant",
            principal_id="ext_999",
            tenant_id="tenant_other",
            agent_profile_id="expense_reader",
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0",
            task_summary="Foreign tenant secret",
            budget=RunBudget(max_model_turns=8, max_action_proposals=12),
            created_at=t0 + timedelta(minutes=20),
            updated_at=t0 + timedelta(minutes=20),
            correlation_id="corr_e",
            state=RunState.SUCCEEDED,
            effective_model_ref="scripted-deterministic-v1",
        ),
    ]
    for r in runs:
        store.save_run(r)

    emp101_hdr = {"Authorization": "Bearer gar-demo-token-emp101"}
    emp202_hdr = {"Authorization": "Bearer gar-demo-token-emp202"}
    ops_hdr = {"Authorization": "Bearer gar-demo-token-ops001"}
    mgr_hdr = {"Authorization": "Bearer gar-demo-token-mgr901"}

    # Unauthenticated caller fails 401
    assert client.get("/v1/runs").status_code == 401

    # 1. Own-run visibility + deterministic ordering (created_at DESC, run_id DESC) + secret redaction
    list_101 = client.get("/v1/runs", headers=emp101_hdr)
    assert list_101.status_code == 200
    body_101 = list_101.json()
    assert body_101["total"] == 3
    assert [item["run_id"] for item in body_101["runs"]] == [
        "run_c_emp101",
        "run_b_emp101",
        "run_a_emp101",
    ]
    assert "sk-live-secret" not in list_101.text
    assert "run_d_emp202" not in list_101.text
    assert "run_e_other_tenant" not in list_101.text

    # 2. Cross-principal scope isolation: emp_202 sees only own run; filtering for emp_101 returns 403
    list_202 = client.get("/v1/runs", headers=emp202_hdr)
    assert list_202.status_code == 200
    assert [item["run_id"] for item in list_202.json()["runs"]] == ["run_d_emp202"]

    cross_filter = client.get("/v1/runs?requester_principal_id=emp_101", headers=emp202_hdr)
    assert cross_filter.status_code == 403
    assert cross_filter.json()["error"]["code"] == "FORBIDDEN"

    # Approver without operator role cannot widen scope to emp_101 either
    mgr_cross = client.get("/v1/runs?requester_principal_id=emp_101", headers=mgr_hdr)
    assert mgr_cross.status_code == 403

    # 3. Operator sees same-tenant runs across principals (never foreign tenant) and can filter by requester
    list_ops = client.get("/v1/runs", headers=ops_hdr)
    assert list_ops.status_code == 200
    assert list_ops.json()["total"] == 4
    assert [item["run_id"] for item in list_ops.json()["runs"]] == [
        "run_d_emp202",
        "run_c_emp101",
        "run_b_emp101",
        "run_a_emp101",
    ]

    ops_req_filter = client.get("/v1/runs?requester_principal_id=emp_101", headers=ops_hdr)
    assert ops_req_filter.status_code == 200
    assert ops_req_filter.json()["total"] == 3

    # Foreign principal even when queried by operator stays invisible (tenant_id isolation)
    ops_foreign = client.get("/v1/runs?requester_principal_id=ext_999", headers=ops_hdr)
    assert ops_foreign.status_code == 200
    assert ops_foreign.json()["total"] == 0
    assert ops_foreign.json()["runs"] == []

    # 4. State, profile, time-window, empty result, and bounded pagination checks
    by_state = client.get("/v1/runs?state=RUNNING", headers=emp101_hdr)
    assert by_state.status_code == 200
    assert [item["run_id"] for item in by_state.json()["runs"]] == ["run_b_emp101"]

    by_profile = client.get("/v1/runs?agent_profile_id=expense_assistant", headers=emp101_hdr)
    assert by_profile.status_code == 200
    assert by_profile.json()["total"] == 2

    window_res = client.get(
        "/v1/runs",
        params={
            "created_after": (t0 + timedelta(minutes=5)).isoformat(),
            "created_before": (t0 + timedelta(minutes=6)).isoformat(),
        },
        headers=emp101_hdr,
    )
    assert window_res.status_code == 200
    assert window_res.json()["total"] == 2

    page_1 = client.get("/v1/runs?limit=2&offset=0", headers=emp101_hdr)
    page_2 = client.get("/v1/runs?limit=2&offset=2", headers=emp101_hdr)
    assert page_1.status_code == 200 and page_2.status_code == 200
    assert page_1.json()["total"] == 3 and len(page_1.json()["runs"]) == 2
    assert page_2.json()["total"] == 3 and len(page_2.json()["runs"]) == 1
    assert [item["run_id"] for item in page_1.json()["runs"]] == ["run_c_emp101", "run_b_emp101"]
    assert [item["run_id"] for item in page_2.json()["runs"]] == ["run_a_emp101"]

    # 5. Unbounded queries and invalid filters fail 422 cleanly
    for bad_query in (
        "/v1/runs?limit=0",
        "/v1/runs?limit=201",
        "/v1/runs?offset=-1",
        "/v1/runs?state=NOT_A_STATE",
        "/v1/runs?created_after=2026-11-30T10:00:00Z&created_before=2026-11-29T10:00:00Z",
    ):
        bad_res = client.get(bad_query, headers=emp101_hdr)
        assert bad_res.status_code == 422
        assert bad_res.json()["error"]["code"] == "VALIDATION_ERROR"

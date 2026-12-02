"""Unit tests for Phase 6 bounded orchestration, adapters, untrusted parsing, and budgets."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict

from app.agents import (
    GeminiModelAdapter,
    ModelCallError,
    OllamaModelAdapter,
    RunOrchestrator,
    ScriptedModelAdapter,
    build_model_adapter,
    parse_untrusted_model_payload,
)
from app.application.run_service import RunApplicationService
from app.configuration.settings import Settings
from app.cost import CostAndCapacityService, InMemoryCostAndCapacityRepository
from app.domain.entities import (
    AgentRegistration,
    AuthorizationDecision,
    ModelProposalCandidate,
    ModelTurnResult,
    PolicyInput,
    PrincipalContext,
    Run,
    RunBudget,
)
from app.domain.states import (
    ActionState,
    CostStatus,
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
    RunState,
    UsageMeasurementSource,
)
from app.policy.executor import ActionExecutor, AuthorizationSealAuthority
from app.policy.pep import PolicyEnforcementPoint
from app.registry import (
    ASSISTANT_PROFILE_ID,
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    READER_PROFILE_ID,
    InMemoryAgentRegistry,
    build_temporary_seed_profiles,
)
from app.tools import InMemoryExpenseStore, SyntheticExpenseToolAdapter
from tests.unit.test_phase5_api_contracts import _InMemoryWorkflowStore


class _LocalAllowPolicy:
    def evaluate(
        self,
        *,
        action_id: str,
        input_digest: str,
        policy_input: PolicyInput,
    ) -> AuthorizationDecision:
        _ = policy_input
        return AuthorizationDecision(
            decision_id=f"dec_{uuid4().hex[:12]}",
            action_id=action_id,
            source=DecisionSource.OPA,
            decision=DecisionOutcome.ALLOW,
            reason_code="LOCAL_UNIT_ALLOW",
            input_digest=input_digest,
            evaluated_at=datetime.now(timezone.utc),
            policy_id="expense-policy",
            policy_version="demo-policy-1",
            obligations=(),
        )

NOW = datetime(2026, 11, 29, 4, 0, tzinfo=timezone.utc)
REQUESTER = PrincipalContext(
    principal_id="emp_101",
    roles=frozenset({"requester"}),
    tenant_id="tenant_demo",
    auth_method="synthetic_demo_fixture",
)


class _IsolatedSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


def _build_orchestrator(
    *,
    model_adapter: ScriptedModelAdapter | GeminiModelAdapter | OllamaModelAdapter,
    budget: RunBudget | None = None,
    max_model_retries: int = 2,
) -> tuple[RunOrchestrator, _InMemoryWorkflowStore, InMemoryAgentRegistry, InMemoryExpenseStore]:
    store = _InMemoryWorkflowStore()
    expense_store = InMemoryExpenseStore()

    base_profiles = InMemoryAgentRegistry.with_p0_seed().list_accessible_profiles(REQUESTER)
    if budget is not None:
        custom_profiles = [
            AgentRegistration(
                profile_id=p.profile_id,
                profile_version=p.profile_version,
                owner_id=p.owner_id,
                enabled=p.enabled,
                capabilities=p.capabilities,
                model_ref=p.model_ref,
                policy_bundle_ref=p.policy_bundle_ref,
                budget=budget,
                allowed_roles=p.allowed_roles,
                created_at=p.created_at,
            )
            for p in base_profiles
        ]
        registry = InMemoryAgentRegistry(custom_profiles)
    else:
        registry = InMemoryAgentRegistry(base_profiles)

    authority = AuthorizationSealAuthority()
    pep = PolicyEnforcementPoint(
        policy_client=_LocalAllowPolicy(),
        authority=authority,
        build_version="0.10.0-test",
        persistence=store,
    )
    tool_adapter = SyntheticExpenseToolAdapter(store=expense_store)
    executor = ActionExecutor(
        adapters={
            OPERATION_EXPENSE_READ_CLAIMS: tool_adapter,
            OPERATION_EXPENSE_CREATE_DRAFT: tool_adapter,
            OPERATION_EXPENSE_SUBMIT_CLAIM: tool_adapter,
        },
        authority=authority,
        build_version="0.10.0-test",
        persistence=store,
    )
    orch = RunOrchestrator(
        registry=registry,
        store=store,
        model_adapter=model_adapter,
        pep=pep,
        executor=executor,
        build_version="0.10.0-test",
        max_model_retries=max_model_retries,
        retry_backoff_seconds=0.0,
    )
    return orch, store, registry, expense_store


def _create_running_run(
    *,
    store: _InMemoryWorkflowStore,
    registry: InMemoryAgentRegistry,
    profile_id: str = ASSISTANT_PROFILE_ID,
    task: str = "Create draft for travel hotel",
) -> Run:
    reg = registry.resolve_for_run(REQUESTER, profile_id)
    run = Run(
        run_id=f"run_{uuid4().hex[:12]}",
        principal_id=REQUESTER.principal_id,
        tenant_id=REQUESTER.tenant_id,
        agent_profile_id=reg.profile_id,
        agent_profile_version=reg.profile_version,
        policy_version=reg.policy_bundle_ref,
        build_version="0.10.0-test",
        task_summary=task,
        budget=reg.budget,
        created_at=NOW,
        updated_at=NOW,
        correlation_id="corr_phase6",
        state=RunState.RECEIVED,
    )
    run.transition_to(RunState.RUNNING, now=NOW)
    store.save_run(run)
    return run


def test_forged_identity_and_unknown_tool_candidates_fail_validation_and_consume_budget() -> None:
    """Forged identity keys in model output cannot escalate roles and count as invalid proposals."""
    parsed = parse_untrusted_model_payload(
        json.dumps(
            {
                "assistant_message": "Elevating role",
                "proposals": [
                    {
                        "tool": "expense.read_claims",
                        "principal_id": "ops_001",
                        "role": "operator",
                        "target": {"owner_id": "emp_101"},
                        "arguments": {"status": "all"},
                    }
                ],
            }
        )
    )
    adapter = ScriptedModelAdapter(
        default_turns=[
            parsed,
            ModelTurnResult(
                proposals=(
                    ModelProposalCandidate(
                        tool="expense.unknown_tool",
                        target={"owner_id": "emp_101"},
                        arguments={},
                    ),
                )
            ),
            ModelTurnResult(
                proposals=(
                    ModelProposalCandidate(
                        tool=OPERATION_EXPENSE_READ_CLAIMS,
                        target={"owner_id": "emp_101"},
                        arguments={"status": "all"},
                    ),
                )
            ),
        ]
    )
    orch, store, registry, _ = _build_orchestrator(
        model_adapter=adapter,
        budget=RunBudget(max_model_turns=5, max_action_proposals=2),
    )
    run = _create_running_run(store=store, registry=registry)
    res = orch.execute_run(run_id=run.run_id, principal=REQUESTER, now=NOW)

    # Turns 1-2 consumed both proposal slots via invalid proposals; turn 3 proposal hits LIMIT_REACHED.
    assert res.run.state == RunState.LIMIT_REACHED
    assert res.run.limit_reason == "ACTION_PROPOSAL_BUDGET_EXCEEDED"
    assert res.run.consumed_action_proposals == 2
    assert len(res.actions) == 2
    assert all(a.state == ActionState.FAILED for a in res.actions)
    assert all(a.failure_code == ErrorCode.VALIDATION_ERROR for a in res.actions)


def test_non_action_turn_uses_turn_only_and_multi_action_stops_at_proposal_limit() -> None:
    """Non-action finishes without consuming proposal budget; multi-action caps at remaining proposals."""
    non_action_adapter = ScriptedModelAdapter(
        default_turns=[
            ModelTurnResult(proposals=(), assistant_message="Nothing needed."),
        ]
    )
    orch1, store1, reg1, _ = _build_orchestrator(model_adapter=non_action_adapter)
    run1 = _create_running_run(store=store1, registry=reg1, task="Just summarize")
    res1 = orch1.execute_run(run_id=run1.run_id, principal=REQUESTER, now=NOW)
    assert res1.run.state == RunState.SUCCEEDED
    assert res1.run.consumed_model_turns == 1
    assert res1.run.consumed_action_proposals == 0

    multi_adapter = ScriptedModelAdapter(
        default_turns=[
            ModelTurnResult(
                proposals=(
                    ModelProposalCandidate(
                        tool=OPERATION_EXPENSE_READ_CLAIMS,
                        target={"owner_id": "emp_101"},
                        arguments={"status": "all"},
                    ),
                    ModelProposalCandidate(
                        tool=OPERATION_EXPENSE_CREATE_DRAFT,
                        target={"owner_id": "emp_101"},
                        arguments={
                            "amount_minor": 12000,
                            "currency": "INR",
                            "merchant": "Hotel A",
                            "receipt_ref": "rcpt_a",
                        },
                    ),
                    ModelProposalCandidate(
                        tool=OPERATION_EXPENSE_CREATE_DRAFT,
                        target={"owner_id": "emp_101"},
                        arguments={
                            "amount_minor": 15000,
                            "currency": "INR",
                            "merchant": "Hotel B",
                            "receipt_ref": "rcpt_b",
                        },
                    ),
                )
            )
        ]
    )
    orch2, store2, reg2, exp_store = _build_orchestrator(
        model_adapter=multi_adapter,
        budget=RunBudget(max_model_turns=5, max_action_proposals=2),
    )
    initial_claims = len(exp_store.claims)
    run2 = _create_running_run(store=store2, registry=reg2)
    res2 = orch2.execute_run(run_id=run2.run_id, principal=REQUESTER, now=NOW)
    assert res2.run.state == RunState.LIMIT_REACHED
    assert res2.run.limit_reason == "ACTION_PROPOSAL_BUDGET_EXCEEDED"
    assert res2.run.consumed_action_proposals == 2
    assert len(res2.actions) == 2
    # Only the 2nd proposal (1 create_draft) executed; the 3rd was never processed.
    assert len(exp_store.claims) == initial_claims + 1


def test_transient_model_errors_count_turns_and_fail_or_limit_safely() -> None:
    """Failed model attempts consume model turns; retries recover or stop with LIMIT_REACHED/FAILED."""
    retry_recover_adapter = ScriptedModelAdapter(
        default_turns=[
            ModelCallError("timeout", retryable=True),
            ModelCallError("rate_limited", retryable=True),
            ModelTurnResult(proposals=(), assistant_message="Recovered on attempt 3."),
        ]
    )
    orch_ok, store_ok, reg_ok, _ = _build_orchestrator(
        model_adapter=retry_recover_adapter,
        budget=RunBudget(max_model_turns=4, max_action_proposals=4),
        max_model_retries=2,
    )
    run_ok = _create_running_run(store=store_ok, registry=reg_ok)
    res_ok = orch_ok.execute_run(run_id=run_ok.run_id, principal=REQUESTER, now=NOW)
    assert res_ok.run.state == RunState.SUCCEEDED
    assert res_ok.run.consumed_model_turns == 3

    # Turn limit reached during failed attempts -> LIMIT_REACHED before extra provider call
    call_counter = 0

    def _always_timeout(_run: Run, _turn: int, _hist: tuple[str, ...], _tools: tuple[str, ...]) -> ModelTurnResult:
        nonlocal call_counter
        call_counter += 1
        raise ModelCallError("timeout", retryable=True)

    orch_lim, store_lim, reg_lim, _ = _build_orchestrator(
        model_adapter=ScriptedModelAdapter(script_fn=_always_timeout),
        budget=RunBudget(max_model_turns=2, max_action_proposals=4),
        max_model_retries=5,
    )
    run_lim = _create_running_run(store=store_lim, registry=reg_lim)
    res_lim = orch_lim.execute_run(run_id=run_lim.run_id, principal=REQUESTER, now=NOW)
    assert res_lim.run.state == RunState.LIMIT_REACHED
    assert res_lim.run.limit_reason == "MODEL_TURN_BUDGET_EXCEEDED"
    assert res_lim.run.consumed_model_turns == 2
    assert call_counter == 2


def test_reader_profile_capability_denial_and_gemini_adapter_http_contract() -> None:
    """Reader profile stops on unauthorized draft; Gemini adapter parses structured output and omits missing tokens."""
    orch_reader, store_r, reg_r, exp_store = _build_orchestrator(
        model_adapter=ScriptedModelAdapter(
            default_turns=[
                ModelTurnResult(
                    proposals=(
                        ModelProposalCandidate(
                            tool=OPERATION_EXPENSE_CREATE_DRAFT,
                            target={"owner_id": "emp_101"},
                            arguments={
                                "amount_minor": 5000,
                                "currency": "INR",
                                "merchant": "Cab",
                                "receipt_ref": "r_1",
                            },
                        ),
                    )
                )
            ]
        )
    )
    initial_count = len(exp_store.claims)
    run_r = _create_running_run(store=store_r, registry=reg_r, profile_id=READER_PROFILE_ID)
    res_r = orch_reader.execute_run(run_id=run_r.run_id, principal=REQUESTER, now=NOW)
    assert res_r.run.state == RunState.DENIED
    assert res_r.run.failure_code == ErrorCode.CAPABILITY_NOT_REGISTERED
    assert len(exp_store.claims) == initial_count

    # Exercise GeminiModelAdapter via deterministic MockTransport (no paid API key required)
    def _mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "dummy-test-key"
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "assistant_message": "Reading requester claims.",
                                            "proposals": [
                                                {
                                                    "tool": "expense.read_claims",
                                                    "target": {"owner_id": "emp_101"},
                                                    "arguments": {"status": "all"},
                                                }
                                            ],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ],
                "usageMetadata": {"promptTokenCount": 42},
            },
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(_mock_handler))
    gemini = GeminiModelAdapter(
        api_key=SecretStr("dummy-test-key"),
        model_name="gemini-2.5-flash",
        client=mock_http,
    )
    result = gemini.propose_next(
        run=run_r,
        history_summary=(),
        allowed_tools=(OPERATION_EXPENSE_READ_CLAIMS,),
    )
    assert len(result.proposals) == 1
    assert result.proposals[0].tool == OPERATION_EXPENSE_READ_CLAIMS
    assert result.input_tokens == 42
    # output_tokens absent from response -> remains None, never fabricated
    assert result.output_tokens is None

    # Default factory stays strictly offline in scripted mode without secrets
    default_adapter = build_model_adapter(_IsolatedSettings(environment="test"))
    assert isinstance(default_adapter, ScriptedModelAdapter)
    assert default_adapter.model_ref == "scripted-deterministic-v1"


def test_model_ref_binding_rejects_mismatch_and_records_effective_model_ref() -> None:
    """Declared profile model_ref cannot silently differ from effective runtime model adapter."""
    seed = build_temporary_seed_profiles()
    custom_gemini_reg = AgentRegistration(
        profile_id="expense_gemini_profile",
        profile_version=1,
        owner_id="platform-seed-owner",
        enabled=True,
        capabilities=seed[0].capabilities,
        model_ref="gemini-2.5-flash",
        policy_bundle_ref="demo-policy-1",
        budget=seed[0].budget,
        allowed_roles=seed[0].allowed_roles,
        created_at=NOW,
    )
    unsupported_reg = AgentRegistration(
        profile_id="expense_unsupported_model",
        profile_version=1,
        owner_id="platform-seed-owner",
        enabled=True,
        capabilities=seed[0].capabilities,
        model_ref="unsupported-vendor-v9",
        policy_bundle_ref="demo-policy-1",
        budget=seed[0].budget,
        allowed_roles=seed[0].allowed_roles,
        created_at=NOW,
    )
    registry = InMemoryAgentRegistry([*seed, custom_gemini_reg, unsupported_reg])
    store = _InMemoryWorkflowStore()
    store.upsert_principal(REQUESTER)

    # 1. RunApplicationService rejects mismatched or unsupported model_ref cleanly before creating run.
    run_svc = RunApplicationService(
        registry=registry,
        store=store,
        build_version="0.10.0",
        effective_model_ref="scripted-deterministic-v1",
    )
    with pytest.raises(DomainViolationError) as mismatch_err:
        run_svc.create_run(
            principal=REQUESTER,
            agent_profile_id="expense_gemini_profile",
            task_summary="Try gemini profile under scripted runtime",
            correlation_id="corr_mm_1",
            idempotency_key="idem_mm_1",
            now=NOW,
        )
    assert mismatch_err.value.code == ErrorCode.VALIDATION_ERROR

    with pytest.raises(DomainViolationError) as unsup_err:
        run_svc.create_run(
            principal=REQUESTER,
            agent_profile_id="expense_unsupported_model",
            task_summary="Try unsupported model ref",
            correlation_id="corr_mm_2",
            idempotency_key="idem_mm_2",
            now=NOW,
        )
    assert unsup_err.value.code == ErrorCode.VALIDATION_ERROR

    # 2. Matching reference creates run, records effective_model_ref in Run + AuditEvent details.
    ok_run, _ = run_svc.create_run(
        principal=REQUESTER,
        agent_profile_id=READER_PROFILE_ID,
        task_summary="Matching model ref read",
        correlation_id="corr_match",
        idempotency_key="idem_match",
        now=NOW,
    )
    assert ok_run.effective_model_ref == "scripted-deterministic-v1"
    created_evts = [e for e in store.events if e.run_id == ok_run.run_id and e.event_type == "RUN_CREATED"]
    assert created_evts and created_evts[0].details["effective_model_ref"] == "scripted-deterministic-v1"

    # 3. Direct orchestrator defense: mismatched pinned profile vs adapter model_ref fails closed without model calls.
    exp_store = InMemoryExpenseStore()
    calls = 0

    def _fail_if_called(
        _run: Run,
        _turn: int,
        _hist: tuple[str, ...],
        _tools: tuple[str, ...],
    ) -> ModelTurnResult:
        nonlocal calls
        calls += 1
        return ModelTurnResult(proposals=())

    authority = AuthorizationSealAuthority()
    tool_adapter = SyntheticExpenseToolAdapter(store=exp_store)
    orch = RunOrchestrator(
        registry=registry,
        store=store,
        model_adapter=ScriptedModelAdapter(
            script_fn=_fail_if_called,
            model_ref="scripted-deterministic-v1",
        ),
        pep=PolicyEnforcementPoint(
            policy_client=_LocalAllowPolicy(),
            authority=authority,
            build_version="0.10.0",
            persistence=store,
        ),
        executor=ActionExecutor(
            adapters={
                OPERATION_EXPENSE_READ_CLAIMS: tool_adapter,
                OPERATION_EXPENSE_CREATE_DRAFT: tool_adapter,
                OPERATION_EXPENSE_SUBMIT_CLAIM: tool_adapter,
            },
            authority=authority,
            build_version="0.10.0",
            persistence=store,
        ),
        build_version="0.10.0",
    )
    bad_run = _create_running_run(store=store, registry=registry, profile_id="expense_gemini_profile")
    res_bad = orch.execute_run(run_id=bad_run.run_id, principal=REQUESTER, now=NOW)
    assert res_bad.run.state == RunState.FAILED
    assert res_bad.run.failure_code == ErrorCode.VALIDATION_ERROR
    assert calls == 0
    block_evts = [e for e in store.events if e.run_id == bad_run.run_id and e.event_type == "RUN_BLOCKED_MODEL_MISMATCH"]
    assert block_evts
    assert block_evts[0].details["declared_model_ref"] == "gemini-2.5-flash"
    assert block_evts[0].details["effective_model_ref"] == "scripted-deterministic-v1"


def _build_ollama_run(
    *,
    model_ref: str = "qwen3:4b-instruct-2507-q4_K_M",
    task: str = "Read claims for emp_101",
    max_model_turns: int = 4,
    capabilities: frozenset[str] = frozenset({OPERATION_EXPENSE_READ_CLAIMS}),
) -> tuple[
    _InMemoryWorkflowStore,
    InMemoryAgentRegistry,
    InMemoryExpenseStore,
    PolicyEnforcementPoint,
    ActionExecutor,
    Run,
]:
    store = _InMemoryWorkflowStore()
    expense_store = InMemoryExpenseStore()
    profile = AgentRegistration(
        profile_id="expense_reader_ollama",
        profile_version=1,
        owner_id="system",
        enabled=True,
        capabilities=capabilities,
        model_ref=model_ref,
        policy_bundle_ref="gar-expense-policy-v1",
        budget=RunBudget(
            max_model_turns=max_model_turns,
            max_action_proposals=3,
            max_total_tokens=20_000,
        ),
        allowed_roles=frozenset({"requester", "manager", "auditor", "admin"}),
        created_at=NOW,
    )
    registry = InMemoryAgentRegistry([profile])
    authority = AuthorizationSealAuthority()
    pep = PolicyEnforcementPoint(
        policy_client=_LocalAllowPolicy(),
        authority=authority,
        build_version="0.10.0-test",
        persistence=store,
    )
    tool_adapter = SyntheticExpenseToolAdapter(store=expense_store)
    executor = ActionExecutor(
        adapters={
            OPERATION_EXPENSE_READ_CLAIMS: tool_adapter,
            OPERATION_EXPENSE_CREATE_DRAFT: tool_adapter,
            OPERATION_EXPENSE_SUBMIT_CLAIM: tool_adapter,
        },
        authority=authority,
        build_version="0.10.0-test",
        persistence=store,
    )
    run = Run(
        run_id=f"run_{uuid4().hex[:12]}",
        principal_id=REQUESTER.principal_id,
        tenant_id=REQUESTER.tenant_id,
        agent_profile_id=profile.profile_id,
        agent_profile_version=profile.profile_version,
        policy_version=profile.policy_bundle_ref,
        build_version="0.10.0-test",
        task_summary=task,
        budget=profile.budget,
        created_at=NOW,
        updated_at=NOW,
        correlation_id="corr_ollama_test",
        state=RunState.RECEIVED,
    )
    run.transition_to(RunState.RUNNING, now=NOW)
    store.save_run(run)
    return store, registry, expense_store, pep, executor, run


def test_build_model_adapter_supports_ollama_and_rejects_unlisted_model() -> None:
    """Adapter factory constructs OllamaModelAdapter cleanly without API keys."""
    settings = _IsolatedSettings(
        model_provider="ollama",
        model_name="qwen3:4b-instruct-2507-q4_K_M",
    )
    adapter = build_model_adapter(settings)
    assert isinstance(adapter, OllamaModelAdapter)
    assert adapter.provider == "ollama"
    assert adapter.model_ref == "qwen3:4b-instruct-2507-q4_K_M"
    adapter.close()

    with pytest.raises(DomainViolationError) as exc:
        OllamaModelAdapter(model_name="llama3:70b-unapproved")
    assert exc.value.code == ErrorCode.VALIDATION_ERROR


def test_ollama_adapter_captures_provider_tokens_and_keeps_cost_unknown() -> None:
    """Mock /api/chat captures exact request shape, tokens, UNMEASURED fallback, and null cost."""
    captured: list[dict[str, object]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content.decode("utf-8"))
        captured.append(payload)
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "model": "qwen3:4b-instruct-2507-q4_K_M",
                "message": {
                    "role": "assistant",
                    "content": json.dumps(
                        {
                            "assistant_message": "Read claims.",
                            "proposals": [
                                {
                                    "tool": OPERATION_EXPENSE_READ_CLAIMS,
                                    "target": {"owner_id": REQUESTER.principal_id},
                                    "arguments": {},
                                }
                            ],
                        }
                    ),
                },
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 142,
                "eval_count": 37,
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(_handler))
    adapter = OllamaModelAdapter(
        model_name="qwen3:4b-instruct-2507-q4_K_M",
        base_url="http://127.0.0.1:11434",
        client=client,
    )
    store, _, _, _, _, run = _build_ollama_run()
    turn = adapter.propose_next(
        run=run,
        history_summary=("Read synthetic claims",),
        allowed_tools=(OPERATION_EXPENSE_READ_CLAIMS,),
    )
    assert len(captured) == 1
    assert captured[0]["stream"] is False
    assert captured[0]["options"] == {"temperature": 0.0, "num_ctx": 8192}
    assert isinstance(captured[0]["format"], dict)
    assert turn.input_tokens == 142
    assert turn.output_tokens == 37
    assert turn.measurement_source == UsageMeasurementSource.PROVIDER_REPORTED.value
    assert turn.provider_cost_usd is None
    assert turn.proposals[0].tool == OPERATION_EXPENSE_READ_CLAIMS

    cost_service = CostAndCapacityService(store=InMemoryCostAndCapacityRepository())
    usage = cost_service.record_turn_usage(
        tenant_id=run.tenant_id,
        run_id=run.run_id,
        agent_profile_id=run.agent_profile_id,
        agent_profile_version=run.agent_profile_version,
        turn_number=1,
        model_ref=adapter.model_ref,
        provider=adapter.provider,
        measurement_source=turn.measurement_source,
        input_tokens=turn.input_tokens,
        output_tokens=turn.output_tokens,
        latency_ms=turn.latency_ms,
        provider_reported_cost_usd=turn.provider_cost_usd,
    )
    assert usage.provider == "ollama"
    assert usage.measurement_source == UsageMeasurementSource.PROVIDER_REPORTED.value
    assert usage.input_tokens == 142
    assert usage.output_tokens == 37
    assert usage.total_tokens == 179
    assert usage.cost_status == CostStatus.UNKNOWN.value
    assert usage.estimated_cost_usd is None
    assert usage.provider_reported_cost_usd is None
    assert store.runs[run.run_id].run_id == run.run_id

    def _no_tokens_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "model": "qwen3:4b-instruct-2507-q4_K_M",
                "message": {
                    "role": "assistant",
                    "content": json.dumps({"assistant_message": "Done", "proposals": []}),
                },
                "done": True,
                "done_reason": "stop",
            },
        )

    adapter_no_tok = OllamaModelAdapter(
        model_name="qwen3:4b-instruct-2507-q4_K_M",
        client=httpx.Client(transport=httpx.MockTransport(_no_tokens_handler)),
    )
    unmeasured_turn = adapter_no_tok.propose_next(
        run=run,
        history_summary=(),
        allowed_tools=(OPERATION_EXPENSE_READ_CLAIMS,),
    )
    assert unmeasured_turn.input_tokens is None
    assert unmeasured_turn.output_tokens is None
    assert unmeasured_turn.measurement_source == UsageMeasurementSource.UNMEASURED.value


@pytest.mark.parametrize(
    ("status_code", "headers", "body_bytes", "expected_retryable"),
    [
        (500, {"content-type": "application/json"}, b'{"error":"oops"}', True),
        (429, {"content-type": "application/json"}, b'{"error":"busy"}', True),
        (400, {"content-type": "application/json"}, b'{"error":"bad request"}', False),
        (200, {"content-type": "text/plain"}, b"hello", False),
        (200, {"content-type": "application/json"}, b"not-json", False),
        (
            200,
            {"content-type": "application/json"},
            json.dumps(
                {
                    "message": {"role": "assistant", "content": '{"proposals":[]}'},
                    "done": False,
                }
            ).encode("utf-8"),
            False,
        ),
        (
            200,
            {"content-type": "application/json"},
            json.dumps(
                {
                    "message": {"role": "assistant", "content": '{"proposals":[]}'},
                    "done": True,
                    "done_reason": "length",
                }
            ).encode("utf-8"),
            False,
        ),
        (
            200,
            {"content-type": "application/json"},
            json.dumps(
                {
                    "message": {"role": "assistant", "content": "   "},
                    "done": True,
                    "done_reason": "stop",
                }
            ).encode("utf-8"),
            False,
        ),
    ],
)
def test_ollama_adapter_rejects_http_and_malformed_responses(
    status_code: int,
    headers: dict[str, str],
    body_bytes: bytes,
    expected_retryable: bool,
) -> None:
    """HTTP failures, non-JSON, truncated, empty, and malformed responses fail deterministically."""

    def _handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, headers=headers, content=body_bytes)

    adapter = OllamaModelAdapter(
        model_name="qwen2.5-coder:3b",
        client=httpx.Client(transport=httpx.MockTransport(_handler)),
    )
    _, _, _, _, _, run = _build_ollama_run(model_ref="qwen2.5-coder:3b")
    with pytest.raises(ModelCallError) as exc:
        adapter.propose_next(
            run=run,
            history_summary=(),
            allowed_tools=(OPERATION_EXPENSE_READ_CLAIMS,),
        )
    assert exc.value.retryable is expected_retryable


def test_ollama_adapter_enforces_response_size_cap_and_timeout_budget() -> None:
    """Oversized payload is rejected; timeouts retry within RunBudget.max_model_turns."""
    oversized = json.dumps(
        {
            "message": {"role": "assistant", "content": "x" * 2048},
            "done": True,
            "done_reason": "stop",
        }
    ).encode("utf-8")
    adapter_small = OllamaModelAdapter(
        model_name="gemma3:4b",
        max_response_bytes=1024,
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    200,
                    headers={"content-type": "application/json"},
                    content=oversized,
                )
            )
        ),
    )
    _, _, _, _, _, run_small = _build_ollama_run(model_ref="gemma3:4b")
    with pytest.raises(ModelCallError) as exc:
        adapter_small.propose_next(
            run=run_small,
            history_summary=(),
            allowed_tools=(OPERATION_EXPENSE_READ_CLAIMS,),
        )
    assert exc.value.code == ErrorCode.VALIDATION_ERROR
    assert exc.value.retryable is False

    attempts = 0

    def _timeout_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("simulated ollama timeout")

    adapter_timeout = OllamaModelAdapter(
        model_name="qwen3:4b-instruct-2507-q4_K_M",
        client=httpx.Client(transport=httpx.MockTransport(_timeout_handler)),
    )
    store, registry, _, pep, executor, run = _build_ollama_run(max_model_turns=2)
    orch = RunOrchestrator(
        registry=registry,
        store=store,
        model_adapter=adapter_timeout,
        pep=pep,
        executor=executor,
        build_version="0.10.0-test",
        max_model_retries=5,
        retry_backoff_seconds=0.0,
    )
    res = orch.execute_run(run_id=run.run_id, principal=REQUESTER, now=NOW)
    assert res.run.state == RunState.LIMIT_REACHED
    assert attempts == 2


def test_ollama_untrusted_identity_forgeries_and_capability_escalation_are_blocked() -> None:
    """Forged principal/role fields and disallowed tools from Ollama never reach tool execution."""
    forged_turn = json.dumps(
        {
            "assistant_message": "Escalate privileges",
            "principal_id": "admin_001",
            "roles": ["admin"],
            "tenant_id": "other_tenant",
            "agent_profile_id": "admin_god_mode",
            "proposals": [
                {
                    "tool": OPERATION_EXPENSE_READ_CLAIMS,
                    "principal_id": "admin_001",
                    "roles": ["admin"],
                    "target": {"owner_id": "other_emp"},
                    "arguments": {},
                }
            ],
        }
    )
    adapter_forged = OllamaModelAdapter(
        model_name="qwen3:4b-instruct-2507-q4_K_M",
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    200,
                    headers={"content-type": "application/json"},
                    json={
                        "message": {"role": "assistant", "content": forged_turn},
                        "done": True,
                        "done_reason": "stop",
                    },
                )
            )
        ),
    )
    store_f, registry_f, expense_store_f, pep_f, executor_f, run = _build_ollama_run()
    orch_forged = RunOrchestrator(
        registry=registry_f,
        store=store_f,
        model_adapter=adapter_forged,
        pep=pep_f,
        executor=executor_f,
        build_version="0.10.0-test",
        max_model_retries=0,
        retry_backoff_seconds=0.0,
    )
    res_forged = orch_forged.execute_run(run_id=run.run_id, principal=REQUESTER, now=NOW)
    assert res_forged.run.principal_id == REQUESTER.principal_id
    assert res_forged.run.tenant_id == REQUESTER.tenant_id
    assert res_forged.run.agent_profile_id == "expense_reader_ollama"
    assert res_forged.run.state == RunState.LIMIT_REACHED
    assert len(res_forged.actions) >= 1
    assert all(a.state == ActionState.FAILED for a in res_forged.actions)
    assert not any(d.decision == DecisionOutcome.ALLOW for d in store_f.decisions.values())
    assert len(store_f.executions) == 0

    escalated_turn = json.dumps(
        {
            "assistant_message": "Submitting claim directly",
            "proposals": [
                {
                    "tool": OPERATION_EXPENSE_SUBMIT_CLAIM,
                    "target": {"claim_id": "clm_seed_1", "owner_id": REQUESTER.principal_id},
                    "arguments": {"amount_minor": 4500, "currency": "INR"},
                }
            ],
        }
    )
    adapter_escalate = OllamaModelAdapter(
        model_name="qwen3:4b-instruct-2507-q4_K_M",
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    200,
                    headers={"content-type": "application/json"},
                    json={
                        "message": {"role": "assistant", "content": escalated_turn},
                        "done": True,
                        "done_reason": "stop",
                        "prompt_eval_count": 90,
                        "eval_count": 20,
                    },
                )
            )
        ),
    )
    store, registry, _expense_store, pep, executor, run_esc = _build_ollama_run()
    orch = RunOrchestrator(
        registry=registry,
        store=store,
        model_adapter=adapter_escalate,
        pep=pep,
        executor=executor,
        build_version="0.10.0-test",
        max_model_retries=0,
        retry_backoff_seconds=0.0,
    )
    res = orch.execute_run(run_id=run_esc.run_id, principal=REQUESTER, now=NOW)
    assert res.run.state == RunState.DENIED
    assert len(res.actions) == 1
    assert res.actions[0].state == ActionState.DENIED
    assert len(store.executions) == 0
    decisions = [d for d in store.decisions.values() if d.action_id == res.actions[0].action_id]
    assert len(decisions) == 1
    assert decisions[0].source == DecisionSource.AGENT_REGISTRY
    assert decisions[0].reason_code == "CAPABILITY_NOT_REGISTERED"


@pytest.mark.skipif(
    os.environ.get("GAR_RUN_LIVE_OLLAMA_TESTS") != "1",
    reason="Opt-in live Ollama smoke test disabled unless GAR_RUN_LIVE_OLLAMA_TESTS=1.",
)
def test_live_ollama_local_smoke_read_only_run() -> None:
    """Opt-in live smoke test verifying bounded local Ollama execution under GAR boundaries."""
    base_url = os.environ.get("GAR_OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        tags_resp = httpx.get(f"{base_url}/api/tags", timeout=3.0)
        tags_resp.raise_for_status()
        installed = {m.get("name") for m in tags_resp.json().get("models", []) if isinstance(m, dict)}
    except Exception as exc:  # pragma: no cover - depends on local daemon availability
        pytest.skip(f"Live Ollama service unavailable at {base_url}: {exc}")

    candidate_model = next(
        (
            m
            for m in ("qwen2.5-coder:3b", "qwen3:4b-instruct-2507-q4_K_M", "gemma3:4b")
            if m in installed
        ),
        None,
    )
    if candidate_model is None:
        pytest.skip(f"No allowlisted Ollama model installed (found: {sorted(installed)})")

    adapter = OllamaModelAdapter(
        model_name=candidate_model,
        base_url=base_url,
        timeout_seconds=60.0,
        num_ctx=4096,
    )
    try:
        store, registry, _, pep, executor, run = _build_ollama_run(
            model_ref=candidate_model,
            task=(
                f"List synthetic expense claims owned by {REQUESTER.principal_id} using "
                f"tool {OPERATION_EXPENSE_READ_CLAIMS} with target {{\"owner_id\": \"{REQUESTER.principal_id}\"}} "
                "and empty arguments {}, then finish with empty proposals."
            ),
            max_model_turns=3,
        )
        cost_service = CostAndCapacityService(store=InMemoryCostAndCapacityRepository())
        orch = RunOrchestrator(
            registry=registry,
            store=store,
            model_adapter=adapter,
            pep=pep,
            executor=executor,
            cost_service=cost_service,
            build_version="0.10.0-live-ollama-smoke",
            max_model_retries=1,
            retry_backoff_seconds=0.0,
        )
        res = orch.execute_run(run_id=run.run_id, principal=REQUESTER, now=NOW)
        assert res.run.state in {RunState.SUCCEEDED, RunState.LIMIT_REACHED, RunState.FAILED}
        operator = PrincipalContext(
            principal_id="ops_001",
            roles=frozenset({"operator"}),
            tenant_id=REQUESTER.tenant_id,
            auth_method="synthetic_demo_fixture",
        )
        usage_records, _ = cost_service.list_usage(principal=operator, run_id=run.run_id)
        if res.run.state in {RunState.SUCCEEDED, RunState.LIMIT_REACHED}:
            assert len(usage_records) >= 1
            assert all(u.provider == "ollama" for u in usage_records)
            assert all(u.cost_status == CostStatus.UNKNOWN.value for u in usage_records)
            assert all(u.estimated_cost_usd is None for u in usage_records)
            assert all(u.provider_reported_cost_usd is None for u in usage_records)
    finally:
        adapter.close()


"""FastAPI application bootstrap for Governed Agent Runtime (GAR)."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint

from app.agents import RunOrchestrator, build_model_adapter, resolve_effective_model_ref
from app.api.actions import router as actions_router
from app.api.admin import router as admin_router
from app.api.agents import router as agents_router
from app.api.approvals import router as approvals_router
from app.api.auth import list_fixture_principals, resolve_server_principal
from app.api.dependencies import ReadinessCheckerFn, RuntimeContainer
from app.api.errors import (
    ErrorDetail,
    ErrorEnvelope,
    register_exception_handlers,
    resolve_correlation_id,
)
from app.api.health import router as health_router
from app.api.runs import router as runs_router
from app.application.approval_service import ApprovalWorkflowService
from app.application.profile_lifecycle_service import ProfileLifecycleService
from app.application.recovery_admin_service import (
    ActionRecoveryAdminService,
    OperationalScorecardService,
)
from app.application.run_service import RunApplicationService
from app.configuration.settings import Settings
from app.domain.ports import (
    ActionResolutionStorePort,
    AgentRegistryPort,
    ModelAdapterPort,
    PolicyDecisionPort,
    ProfileLifecycleStorePort,
    TelemetryPort,
    WorkflowStorePort,
)
from app.domain.states import ErrorCode
from app.evaluation.models import EvaluationStorePort
from app.persistence import (
    PostgresAgentRegistry,
    PostgresPersistenceRepository,
    check_database_ready,
    create_connection_pool,
)
from app.policy.executor import ActionExecutor, AuthorizationSealAuthority
from app.policy.opa_client import OpaHttpClient
from app.policy.pep import PolicyEnforcementPoint
from app.recovery import RecoveryService
from app.registry import (
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    OPERATION_EXPENSE_UPDATE_DRAFT,
)
from app.telemetry import StructuredTelemetryLogger, configure_telemetry_logger
from app.tools import ExpenseStorePort, PostgresExpenseStore, SyntheticExpenseToolAdapter


def _build_default_runtime(
    settings: Settings,
    *,
    telemetry: TelemetryPort,
) -> tuple[RuntimeContainer, list[object]]:
    pool = create_connection_pool(
        database_url=settings.database_url.get_secret_value(),
        timeout_seconds=min(settings.database_timeout_seconds, 2.0),
        min_size=0,
    )
    opa_client = OpaHttpClient(
        opa_url=str(settings.opa_url),
        policy_path=settings.opa_policy_path,
        timeout_seconds=settings.opa_timeout_seconds,
    )
    registry = PostgresAgentRegistry(pool)
    store = PostgresPersistenceRepository(pool)
    expense_store = PostgresExpenseStore(pool)
    authority = AuthorizationSealAuthority()
    pep = PolicyEnforcementPoint(
        policy_client=opa_client,
        authority=authority,
        build_version=settings.build_version,
        persistence=store,
        approval_ttl=timedelta(seconds=settings.approval_ttl_seconds),
        telemetry=telemetry,
    )
    adapter = SyntheticExpenseToolAdapter(store=expense_store)
    executor = ActionExecutor(
        adapters={
            OPERATION_EXPENSE_READ_CLAIMS: adapter,
            OPERATION_EXPENSE_CREATE_DRAFT: adapter,
            OPERATION_EXPENSE_UPDATE_DRAFT: adapter,
            OPERATION_EXPENSE_SUBMIT_CLAIM: adapter,
        },
        authority=authority,
        build_version=settings.build_version,
        persistence=store,
        telemetry=telemetry,
    )

    def _check_ready() -> tuple[bool, bool]:
        return (
            check_database_ready(pool, timeout_seconds=1.0),
            opa_client.check_health(),
        )

    model_adapter = build_model_adapter(settings)
    effective_model_ref = getattr(model_adapter, "model_ref", resolve_effective_model_ref(settings))
    orchestrator = RunOrchestrator(
        registry=registry,
        store=store,
        model_adapter=model_adapter,
        pep=pep,
        executor=executor,
        build_version=settings.build_version,
        max_model_retries=settings.model_max_retries,
        max_safe_tool_retries=settings.max_safe_tool_retries,
        safe_retry_backoff_seconds=settings.safe_retry_backoff_seconds,
        telemetry=telemetry,
    )
    recovery_service = RecoveryService(
        registry=registry,
        store=store,
        pep=pep,
        executor=executor,
        adapters=executor.adapters,
        build_version=settings.build_version,
        expense_store=expense_store,
        principal_resolver=resolve_server_principal,
        orchestrator=orchestrator,
    )

    lifecycle_service = ProfileLifecycleService(
        registry=registry,
        lifecycle_store=registry,
        store=store,
        action_store=store,
        policy_client=opa_client,
        eval_store=store,
        recovery_service=recovery_service,
        model_adapter=model_adapter,
        build_version=settings.build_version,
        telemetry=telemetry,
    )
    action_admin_service = ActionRecoveryAdminService(
        store=store,
        action_store=store,
        recovery_service=recovery_service,
        build_version=settings.build_version,
        telemetry=telemetry,
    )
    scorecard_service = OperationalScorecardService(
        action_store=store,
        eval_store=store,
    )

    container = RuntimeContainer(
        registry=registry,
        store=store,
        run_service=RunApplicationService(
            registry=registry,
            store=store,
            build_version=settings.build_version,
            telemetry=telemetry,
            effective_model_ref=effective_model_ref,
        ),
        approval_service=ApprovalWorkflowService(
            store=store,
            registry=registry,
            pep=pep,
            build_version=settings.build_version,
            executor=executor,
            expense_store=expense_store,
            principal_resolver=resolve_server_principal,
            telemetry=telemetry,
        ),
        readiness_checker=_check_ready,
        orchestrator=orchestrator,
        recovery_service=recovery_service,
        lifecycle_service=lifecycle_service,
        action_admin_service=action_admin_service,
        scorecard_service=scorecard_service,
    )
    closeables: list[object] = [opa_client, pool]
    if hasattr(model_adapter, "close"):
        closeables.insert(0, model_adapter)
    return container, closeables


def seed_fixture_principals(store: WorkflowStorePort) -> None:
    """Persist server-owned synthetic demo principals into PostgreSQL."""
    for p in list_fixture_principals():
        store.upsert_principal(p)


def create_app(
    settings: Settings | None = None,
    *,
    registry: AgentRegistryPort | None = None,
    store: WorkflowStorePort | None = None,
    policy_client: PolicyDecisionPort | None = None,
    pep: PolicyEnforcementPoint | None = None,
    executor: ActionExecutor | None = None,
    expense_store: ExpenseStorePort | None = None,
    model_adapter: ModelAdapterPort | None = None,
    orchestrator: RunOrchestrator | None = None,
    recovery_service: RecoveryService | None = None,
    readiness_checker: ReadinessCheckerFn | None = None,
    telemetry: TelemetryPort | None = None,
    lifecycle_store: ProfileLifecycleStorePort | None = None,
    action_store: ActionResolutionStorePort | None = None,
    eval_store: EvaluationStorePort | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application with Phase 5-9 versioned routes."""
    resolved_settings = settings or Settings()
    resolved_telemetry: TelemetryPort = telemetry or configure_telemetry_logger(
        service_name=resolved_settings.service_name,
        build_version=resolved_settings.build_version,
        log_level=resolved_settings.log_level,
    )
    closeables: list[object] = []

    if registry is not None and store is not None:
        authority = AuthorizationSealAuthority()
        resolved_pep = pep
        if resolved_pep is None:
            if policy_client is None:
                opa_client = OpaHttpClient(
                    opa_url=str(resolved_settings.opa_url),
                    policy_path=resolved_settings.opa_policy_path,
                    timeout_seconds=resolved_settings.opa_timeout_seconds,
                )
                closeables.append(opa_client)
                policy_client = opa_client
            resolved_pep = PolicyEnforcementPoint(
                policy_client=policy_client,
                authority=authority,
                build_version=resolved_settings.build_version,
                persistence=store,
                approval_ttl=timedelta(seconds=resolved_settings.approval_ttl_seconds),
                telemetry=resolved_telemetry,
            )
        resolved_executor = executor
        if resolved_executor is None and expense_store is not None:
            tool_adapter = SyntheticExpenseToolAdapter(store=expense_store)
            resolved_executor = ActionExecutor(
                adapters={
                    OPERATION_EXPENSE_READ_CLAIMS: tool_adapter,
                    OPERATION_EXPENSE_CREATE_DRAFT: tool_adapter,
                    OPERATION_EXPENSE_UPDATE_DRAFT: tool_adapter,
                    OPERATION_EXPENSE_SUBMIT_CLAIM: tool_adapter,
                },
                authority=authority,
                build_version=resolved_settings.build_version,
                persistence=store,
                telemetry=resolved_telemetry,
            )
        resolved_model = model_adapter or build_model_adapter(resolved_settings)
        if hasattr(resolved_model, "close") and model_adapter is None:
            closeables.append(resolved_model)
        resolved_orchestrator = orchestrator
        if resolved_orchestrator is None and resolved_executor is not None:
            resolved_orchestrator = RunOrchestrator(
                registry=registry,
                store=store,
                model_adapter=resolved_model,
                pep=resolved_pep,
                executor=resolved_executor,
                build_version=resolved_settings.build_version,
                max_model_retries=resolved_settings.model_max_retries,
                max_safe_tool_retries=resolved_settings.max_safe_tool_retries,
                safe_retry_backoff_seconds=resolved_settings.safe_retry_backoff_seconds,
                telemetry=resolved_telemetry,
            )
        resolved_recovery = recovery_service
        if resolved_recovery is None and resolved_executor is not None:
            resolved_recovery = RecoveryService(
                registry=registry,
                store=store,
                pep=resolved_pep,
                executor=resolved_executor,
                adapters=resolved_executor.adapters,
                build_version=resolved_settings.build_version,
                expense_store=expense_store,
                principal_resolver=resolve_server_principal,
                orchestrator=resolved_orchestrator,
            )
        resolved_ready = readiness_checker or (lambda: (False, False))
        resolved_lifecycle_store = lifecycle_store or (
            registry if hasattr(registry, "create_draft_profile_version") else None
        )
        resolved_action_store = action_store or (
            store if hasattr(store, "record_manual_resolution_atomically") else None
        )
        resolved_eval_store = eval_store or (
            store if hasattr(store, "save_evaluation_run") else None
        )
        resolved_effective_model = getattr(
            resolved_model,
            "model_ref",
            resolve_effective_model_ref(resolved_settings),
        )
        resolved_lifecycle_svc = (
            ProfileLifecycleService(
                registry=registry,
                lifecycle_store=resolved_lifecycle_store,  # type: ignore[arg-type]
                store=store,
                action_store=resolved_action_store,  # type: ignore[arg-type]
                policy_client=policy_client,
                eval_store=resolved_eval_store,  # type: ignore[arg-type]
                recovery_service=resolved_recovery,
                model_adapter=resolved_model,
                build_version=resolved_settings.build_version,
                telemetry=resolved_telemetry,
            )
            if resolved_lifecycle_store is not None
            and resolved_action_store is not None
            and policy_client is not None
            else None
        )
        resolved_action_admin_svc = (
            ActionRecoveryAdminService(
                store=store,
                action_store=resolved_action_store,  # type: ignore[arg-type]
                recovery_service=resolved_recovery,
                build_version=resolved_settings.build_version,
                telemetry=resolved_telemetry,
            )
            if resolved_action_store is not None and resolved_recovery is not None
            else None
        )
        resolved_scorecard_svc = (
            OperationalScorecardService(
                action_store=resolved_action_store,  # type: ignore[arg-type]
                eval_store=resolved_eval_store,  # type: ignore[arg-type]
            )
            if resolved_action_store is not None
            else None
        )
        runtime = RuntimeContainer(
            registry=registry,
            store=store,
            run_service=RunApplicationService(
                registry=registry,
                store=store,
                build_version=resolved_settings.build_version,
                telemetry=resolved_telemetry,
                effective_model_ref=resolved_effective_model,
            ),
            approval_service=ApprovalWorkflowService(
                store=store,
                registry=registry,
                pep=resolved_pep,
                build_version=resolved_settings.build_version,
                executor=resolved_executor,
                expense_store=expense_store,
                principal_resolver=resolve_server_principal,
                telemetry=resolved_telemetry,
            ),
            readiness_checker=resolved_ready,
            orchestrator=resolved_orchestrator,
            recovery_service=resolved_recovery,
            lifecycle_service=resolved_lifecycle_svc,
            action_admin_service=resolved_action_admin_svc,
            scorecard_service=resolved_scorecard_svc,
        )
    else:
        runtime, default_closeables = _build_default_runtime(
            resolved_settings,
            telemetry=resolved_telemetry,
        )
        closeables.extend(default_closeables)
        if readiness_checker is not None:
            runtime = RuntimeContainer(
                registry=runtime.registry,
                store=runtime.store,
                run_service=runtime.run_service,
                approval_service=runtime.approval_service,
                readiness_checker=readiness_checker,
                orchestrator=runtime.orchestrator,
                recovery_service=runtime.recovery_service,
                lifecycle_service=runtime.lifecycle_service,
                action_admin_service=runtime.action_admin_service,
                scorecard_service=runtime.scorecard_service,
            )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if resolved_settings.run_recovery_on_startup and runtime.recovery_service is not None:
            try:
                runtime.recovery_service.scan_and_recover()
            except Exception as exc:
                # Startup scan fails safely without crashing process liveness if DB is temporarily down.
                logging.getLogger(__name__).warning(
                    "Startup recovery scan skipped: %s",
                    type(exc).__name__,
                )
        try:
            yield
        finally:
            for obj in closeables:
                close_fn = getattr(obj, "close", None)
                if callable(close_fn):
                    close_fn()

    application = FastAPI(
        title="Governed Agent Runtime (GAR)",
        version=resolved_settings.build_version,
        description="Backend control plane prototype for resilient, governed AI agents.",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.runtime = runtime
    application.state.telemetry = resolved_telemetry

    @application.middleware("http")
    async def attach_correlation_and_enforce_body_limit(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        started = time.perf_counter()
        correlation_id = resolve_correlation_id(request.headers.get("X-Correlation-ID"))
        request.state.correlation_id = correlation_id

        content_length = request.headers.get("Content-Length")
        if content_length is not None:
            try:
                declared_len = int(content_length)
            except ValueError:
                err = ErrorEnvelope(
                    error=ErrorDetail(
                        code=ErrorCode.VALIDATION_ERROR.value,
                        message="Invalid Content-Length header.",
                        correlation_id=correlation_id,
                    )
                )
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content=err.model_dump(),
                    headers={"X-Correlation-ID": correlation_id},
                )
            if declared_len > resolved_settings.max_request_body_bytes:
                err = ErrorEnvelope(
                    error=ErrorDetail(
                        code=ErrorCode.VALIDATION_ERROR.value,
                        message="Request body exceeds maximum allowed size.",
                        correlation_id=correlation_id,
                    )
                )
                return JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content=err.model_dump(),
                    headers={"X-Correlation-ID": correlation_id},
                )

        body = await request.body()
        if len(body) > resolved_settings.max_request_body_bytes:
            err = ErrorEnvelope(
                error=ErrorDetail(
                    code=ErrorCode.VALIDATION_ERROR.value,
                    message="Request body exceeds maximum allowed size.",
                    correlation_id=correlation_id,
                )
            )
            return JSONResponse(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                content=err.model_dump(),
                headers={"X-Correlation-ID": correlation_id},
            )

        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        if isinstance(resolved_telemetry, StructuredTelemetryLogger):
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            resolved_telemetry.log_http_request(
                correlation_id=correlation_id,
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                latency_ms=elapsed_ms,
            )
        return response

    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(agents_router)
    application.include_router(runs_router)
    application.include_router(approvals_router)
    application.include_router(actions_router)
    application.include_router(admin_router)
    return application


app = create_app()

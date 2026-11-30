"""FastAPI runtime container and trusted authentication dependencies."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, Request

from app.agents import RunOrchestrator
from app.api.auth import authenticate_request
from app.application.approval_service import ApprovalWorkflowService
from app.application.run_service import RunApplicationService
from app.domain.entities import PrincipalContext
from app.domain.ports import AgentRegistryPort, WorkflowStorePort

if TYPE_CHECKING:
    from app.application.profile_lifecycle_service import ProfileLifecycleService
    from app.application.recovery_admin_service import (
        ActionRecoveryAdminService,
        OperationalScorecardService,
    )
    from app.recovery import RecoveryService

ReadinessCheckerFn = Callable[[], tuple[bool, bool]]


@dataclass(frozen=True)
class RuntimeContainer:
    """Bundled runtime services wired into FastAPI app.state."""

    registry: AgentRegistryPort
    store: WorkflowStorePort
    run_service: RunApplicationService
    approval_service: ApprovalWorkflowService
    readiness_checker: ReadinessCheckerFn
    orchestrator: RunOrchestrator | None = None
    recovery_service: RecoveryService | None = None
    lifecycle_service: ProfileLifecycleService | None = None
    action_admin_service: ActionRecoveryAdminService | None = None
    scorecard_service: OperationalScorecardService | None = None


def get_runtime(request: Request) -> RuntimeContainer:
    """Resolve wired runtime container from FastAPI application state."""
    return request.app.state.runtime  # type: ignore[no-any-return]


def get_current_principal(request: Request) -> PrincipalContext:
    """Resolve authenticated principal context exclusively from trusted server auth fixtures."""
    return authenticate_request(request)


CurrentPrincipal = Annotated[PrincipalContext, Depends(get_current_principal)]
CurrentRuntime = Annotated[RuntimeContainer, Depends(get_runtime)]

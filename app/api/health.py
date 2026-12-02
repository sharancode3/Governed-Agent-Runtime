"""Liveness and dependency-backed readiness health routes."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel

from app.api.dependencies import CurrentRuntime
from app.api.schemas import ReadinessDependencies, ReadinessResponse
from app.configuration.settings import Settings

router = APIRouter(tags=["health"])


class LivenessResponse(BaseModel):
    """Lightweight process liveness status."""

    status: str
    service: str
    environment: str
    build_version: str


@router.api_route("/", methods=["GET", "HEAD"], response_model=LivenessResponse, include_in_schema=False)
def get_root_health(request: Request) -> LivenessResponse:
    """Serve lightweight liveness metadata on / for platform and uptime probes."""
    return get_health_live(request)


@router.get("/health/live", response_model=LivenessResponse)
def get_health_live(request: Request) -> LivenessResponse:
    """Confirm the API process is alive."""
    settings: Settings = request.app.state.settings
    return LivenessResponse(
        status="alive",
        service=settings.service_name,
        environment=settings.environment,
        build_version=settings.build_version,
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
def get_health_ready(
    request: Request,
    response: Response,
    runtime: CurrentRuntime,
) -> ReadinessResponse:
    """Verify PostgreSQL and OPA readiness without leaking credentials or internals."""
    settings: Settings = request.app.state.settings
    pg_ok, opa_ok = runtime.readiness_checker()
    all_ready = pg_ok and opa_ok
    if not all_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="ready" if all_ready else "not_ready",
        service=settings.service_name,
        build_version=settings.build_version,
        dependencies=ReadinessDependencies(
            postgres="ready" if pg_ok else "unavailable",
            opa="ready" if opa_ok else "unavailable",
        ),
    )

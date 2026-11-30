"""Structured JSON error envelope and safe correlation ID handling."""

from __future__ import annotations

import re
from uuid import uuid4

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain.states import DomainViolationError, ErrorCode

_CORRELATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")

_DOMAIN_ERROR_STATUS: dict[ErrorCode, int] = {
    ErrorCode.VALIDATION_ERROR: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ErrorCode.AUTHENTICATION_REQUIRED: status.HTTP_401_UNAUTHORIZED,
    ErrorCode.FORBIDDEN: status.HTTP_403_FORBIDDEN,
    ErrorCode.AGENT_PROFILE_NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ErrorCode.AGENT_PROFILE_DISABLED: status.HTTP_403_FORBIDDEN,
    ErrorCode.CAPABILITY_NOT_REGISTERED: status.HTTP_403_FORBIDDEN,
    ErrorCode.NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ErrorCode.IDEMPOTENCY_CONFLICT: status.HTTP_409_CONFLICT,
    ErrorCode.APPROVAL_EXPIRED: status.HTTP_409_CONFLICT,
    ErrorCode.APPROVAL_MISMATCH: status.HTTP_409_CONFLICT,
    ErrorCode.POLICY_UNAVAILABLE: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorCode.POLICY_UNDEFINED: status.HTTP_502_BAD_GATEWAY,
    ErrorCode.TOOL_FAILURE: status.HTTP_502_BAD_GATEWAY,
    ErrorCode.OUTCOME_UNKNOWN: status.HTTP_202_ACCEPTED,
    ErrorCode.BUDGET_EXCEEDED: status.HTTP_429_TOO_MANY_REQUESTS,
    ErrorCode.DEPENDENCY_NOT_READY: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorCode.CONFLICT: status.HTTP_409_CONFLICT,
}


class ErrorDetail(BaseModel):
    """Machine-readable error payload conforming to API_AND_DATA_CONTRACTS §6."""

    code: str
    message: str
    correlation_id: str


class ErrorEnvelope(BaseModel):
    """Top-level JSON error wrapper."""

    error: ErrorDetail


def resolve_correlation_id(header_value: str | None) -> str:
    """Validate incoming correlation header or generate a safe trace identifier."""
    if header_value and _CORRELATION_ID_PATTERN.fullmatch(header_value.strip()):
        return header_value.strip()
    return f"trace_{uuid4().hex[:16]}"


def get_correlation_id(request: Request) -> str:
    """Fetch per-request correlation ID populated by middleware."""
    existing = getattr(request.state, "correlation_id", None)
    if isinstance(existing, str) and existing:
        return existing
    cid = resolve_correlation_id(request.headers.get("X-Correlation-ID"))
    request.state.correlation_id = cid
    return cid


def register_exception_handlers(app: FastAPI) -> None:
    """Attach safe, non-leaking exception handlers matching the error contract."""

    @app.exception_handler(DomainViolationError)
    async def handle_domain_error(request: Request, exc: DomainViolationError) -> JSONResponse:
        status_code = _DOMAIN_ERROR_STATUS.get(exc.code, status.HTTP_400_BAD_REQUEST)
        payload = ErrorEnvelope(
            error=ErrorDetail(
                code=exc.code.value,
                message=str(exc),
                correlation_id=get_correlation_id(request),
            )
        )
        return JSONResponse(status_code=status_code, content=payload.model_dump())

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        _ = exc  # Do not reflect raw input values or stack traces to callers.
        payload = ErrorEnvelope(
            error=ErrorDetail(
                code=ErrorCode.VALIDATION_ERROR.value,
                message="Request payload failed schema validation.",
                correlation_id=get_correlation_id(request),
            )
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = (
            ErrorCode.NOT_FOUND.value
            if exc.status_code == status.HTTP_404_NOT_FOUND
            else ErrorCode.VALIDATION_ERROR.value
        )
        message = (
            "Requested resource was not found."
            if exc.status_code == status.HTTP_404_NOT_FOUND
            else "Request could not be processed."
        )
        payload = ErrorEnvelope(
            error=ErrorDetail(
                code=code,
                message=message,
                correlation_id=get_correlation_id(request),
            )
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        _ = exc
        payload = ErrorEnvelope(
            error=ErrorDetail(
                code="INTERNAL_ERROR",
                message="An internal error prevented completing the request.",
                correlation_id=get_correlation_id(request),
            )
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=payload.model_dump(),
        )

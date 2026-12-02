"""Controlled synthetic authentication fixtures for the local GAR prototype.

These fixtures simulate authenticated requester, approver, and operator contexts
from server-owned records only. They are explicitly NOT production authentication:
caller-supplied roles, tenants, or arbitrary principal claims are never trusted, and
the dev-header shortcut can be disabled independently via Settings.
"""

from __future__ import annotations

from fastapi import Request

from app.configuration.settings import Settings
from app.domain.entities import PrincipalContext
from app.domain.states import DomainViolationError, ErrorCode

_DEMO_PRINCIPALS: dict[str, PrincipalContext] = {
    "emp_101": PrincipalContext(
        principal_id="emp_101",
        roles=frozenset({"requester"}),
        tenant_id="tenant_demo",
        auth_method="synthetic_demo_fixture",
    ),
    "emp_202": PrincipalContext(
        principal_id="emp_202",
        roles=frozenset({"requester"}),
        tenant_id="tenant_demo",
        auth_method="synthetic_demo_fixture",
    ),
    "mgr_901": PrincipalContext(
        principal_id="mgr_901",
        roles=frozenset({"approver"}),
        tenant_id="tenant_demo",
        auth_method="synthetic_demo_fixture",
    ),
    "ops_001": PrincipalContext(
        principal_id="ops_001",
        roles=frozenset({"operator", "approver"}),
        tenant_id="tenant_demo",
        auth_method="synthetic_demo_fixture",
    ),
    "ops_002": PrincipalContext(
        principal_id="ops_002",
        roles=frozenset({"operator"}),
        tenant_id="tenant_demo",
        auth_method="synthetic_demo_fixture",
    ),
}

# Fixed opaque demo bearer tokens mapped strictly on the server side.
_DEMO_BEARER_TOKENS: dict[str, str] = {
    "gar-demo-token-emp101": "emp_101",
    "gar-demo-token-emp202": "emp_202",
    "gar-demo-token-mgr901": "mgr_901",
    "gar-demo-token-ops001": "ops_001",
    "gar-demo-token-ops002": "ops_002",
}


def list_fixture_principals() -> tuple[PrincipalContext, ...]:
    """Return all server-owned synthetic demo principals (for database fixture seeding)."""
    return tuple(_DEMO_PRINCIPALS.values())


def resolve_server_principal(principal_id: str) -> PrincipalContext | None:
    """Resolve a stored principal_id against trusted server-owned synthetic records."""
    cleaned = principal_id.strip() if isinstance(principal_id, str) else ""
    if not cleaned:
        return None
    return _DEMO_PRINCIPALS.get(cleaned)


def authenticate_request(request: Request) -> PrincipalContext:
    """Derive PrincipalContext solely from server-side synthetic auth bindings."""
    settings: Settings = request.app.state.settings

    if settings.auth_mode != "synthetic_fixture_only":
        raise DomainViolationError(
            ErrorCode.AUTHENTICATION_REQUIRED,
            "Authentication provider is not configured for this environment.",
        )

    auth_header = request.headers.get("Authorization", "").strip()
    dev_principal_header = request.headers.get("X-GAR-Dev-Principal", "").strip()

    if auth_header:
        if not auth_header.lower().startswith("bearer "):
            raise DomainViolationError(
                ErrorCode.AUTHENTICATION_REQUIRED,
                "Invalid authorization scheme.",
            )
        token = auth_header[7:].strip()
        principal_id = _DEMO_BEARER_TOKENS.get(token)
        if principal_id is None:
            raise DomainViolationError(
                ErrorCode.AUTHENTICATION_REQUIRED,
                "Unrecognized bearer token.",
            )
        principal = _DEMO_PRINCIPALS[principal_id]
        return principal

    if dev_principal_header:
        if not settings.allow_dev_identity_fixture:
            raise DomainViolationError(
                ErrorCode.AUTHENTICATION_REQUIRED,
                "Development identity header shortcut is disabled.",
            )
        principal_opt = _DEMO_PRINCIPALS.get(dev_principal_header)
        if principal_opt is None:
            raise DomainViolationError(
                ErrorCode.AUTHENTICATION_REQUIRED,
                "Unknown synthetic development principal.",
            )
        return PrincipalContext(
            principal_id=principal_opt.principal_id,
            roles=principal_opt.roles,
            tenant_id=principal_opt.tenant_id,
            auth_method="synthetic_dev_header_fixture",
        )

    raise DomainViolationError(
        ErrorCode.AUTHENTICATION_REQUIRED,
        "Authentication credentials are required.",
    )

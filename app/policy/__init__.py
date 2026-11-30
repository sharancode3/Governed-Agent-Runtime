"""Policy Enforcement Point (PEP), OPA client, and Action Executor boundary."""

from app.policy.executor import (
    ActionExecutor,
    AuthorizationSealAuthority,
    ExecutionResult,
)
from app.policy.normalizer import (
    KNOWN_TOOL_OPERATIONS,
    validate_and_canonicalize_proposal,
)
from app.policy.opa_client import OpaHttpClient, build_opa_input_document
from app.policy.pep import (
    DEFAULT_APPROVAL_TTL,
    SUPPORTED_ALLOW_OBLIGATIONS,
    SUPPORTED_APPROVAL_OBLIGATIONS,
    GatewayOutcome,
    PolicyEnforcementPoint,
)

__all__ = [
    "ActionExecutor",
    "AuthorizationSealAuthority",
    "DEFAULT_APPROVAL_TTL",
    "ExecutionResult",
    "GatewayOutcome",
    "KNOWN_TOOL_OPERATIONS",
    "OpaHttpClient",
    "PolicyEnforcementPoint",
    "SUPPORTED_ALLOW_OBLIGATIONS",
    "SUPPORTED_APPROVAL_OBLIGATIONS",
    "build_opa_input_document",
    "validate_and_canonicalize_proposal",
]

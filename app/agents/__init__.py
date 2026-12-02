"""Provider-neutral model adapters and bounded run orchestration for GAR."""

from app.agents.model_adapter import (
    SUPPORTED_MODEL_REFS,
    GeminiModelAdapter,
    ModelCallError,
    OllamaModelAdapter,
    ScriptedModelAdapter,
    build_model_adapter,
    parse_untrusted_model_payload,
    resolve_effective_model_ref,
)
from app.agents.orchestrator import OrchestrationResult, RunOrchestrator

__all__ = [
    "GeminiModelAdapter",
    "ModelCallError",
    "OllamaModelAdapter",
    "OrchestrationResult",
    "RunOrchestrator",
    "SUPPORTED_MODEL_REFS",
    "ScriptedModelAdapter",
    "build_model_adapter",
    "parse_untrusted_model_payload",
    "resolve_effective_model_ref",
]

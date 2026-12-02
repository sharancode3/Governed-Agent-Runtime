# Stage 03 Prompt — Bounded Ollama Local-Model Adapter

Paste the shared context and Stage 00–02 findings before this prompt. Add provider support only if the audit confirms it is absent or incomplete.

## Goal

Allow representative testing with a real locally hosted model while preserving the existing provider abstraction and every GAR security boundary. Ollama is a model-serving dependency, **not** an authorization or tool-execution service.

## Preflight

1. Check whether Ollama is installed, its version, whether its local service is running, and which model identifiers are already installed. Record the exact results.
2. Do not start services, install Ollama, download model weights, change the default model, or send data to a hosted Ollama endpoint without explicit user authorization. A large model download is not an implementation prerequisite.
3. If service/model is unavailable or local network access is denied, implement transport- and adapter-level tests with a fake HTTP server/client, label the live test `NOT RUN`, and provide the exact user command/precondition needed to run it. Do not claim a live model pass.

## Implementation method

1. Inspect the existing model port, settings validation, adapter factory, profile-version validation, timeouts/retries, telemetry, usage ledger, fallback policy, and tests.
2. Use Ollama's official local API documentation (`https://docs.ollama.com/api/introduction` and the chat endpoint docs) to confirm endpoint/response semantics at implementation time. Keep the base URL configurable and local by default (`http://127.0.0.1:11434` or repository convention). Prefer a bounded non-streaming request for the prototype's typed proposal path unless the current port requires streaming.
3. Implement provider transport behind the existing `ModelAdapterPort`; keep `scripted` as the deterministic test/default path and keep Gemini behavior unchanged. Do not allow a request or model output to choose an arbitrary provider/model; resolve the configured allowlisted model from the pinned profile.
4. Validate response status, JSON shape, content type, response size, timeout, cancellation, and typed proposal schema. Treat empty, malformed, truncated, or unexpected output as a bounded model failure. Preserve the invariant that the returned proposal is untrusted and passes the existing normalizer, registry capability gate, PEP, approval, and allowlisted tool adapter.
5. Normalize Ollama usage counters only when the response actually supplies them. Store actual model/provider and latency. If token counts are unavailable, record `UNMEASURED`; if a local model has no verified price, cost stays `null`/unpriced, never zero. Never send prompts or secrets into default telemetry.
6. Keep network retries bounded and safe: retry only idempotent inference requests under a small policy; never retry a tool side effect here. Avoid retry storms and respect run/model budgets.
7. Add settings validation and tests for unknown model/provider, malformed response, timeout, empty response, HTTP error, oversized output, and correct mapping. Add one opt-in live smoke test/command that skips with an explicit reason if Ollama is unavailable; it must not make CI depend on a local model.
8. Update `.env.example`, adapter/config docs, model lifecycle validation, telemetry/usage docs, and architecture integration status. Do not put local addresses, prompts, user data, or downloaded model weights into committed artifacts.
9. Run focused tests and inspect the diff for hidden network calls or widened model permissions. Repeat until adapter contracts and documentation agree.

## Acceptance gates

- Existing scripted/Gemini tests remain valid.
- No direct model-to-tool execution path exists.
- Profile pinning, provider identity, output validation, budgets, fail-closed policy behavior, and authorization invariants remain unchanged.
- Live Ollama success is reported only if an installed model actually served a request in the target environment.
- Model/version/quantization/context/options and usage availability are captured for experiments; unknown price remains unknown.

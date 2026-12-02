"""Secret and sensitive-field redaction helpers for API audit and error views."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

_SENSITIVE_KEY_FRAGMENTS: tuple[str, ...] = (
    "password",
    "secret",
    "token",
    "api_key",
    "authorization",
    "credential",
    "private_key",
    "dsn",
    "database_url",
    "raw_prompt",
    "prompt",
    "system_prompt",
    "user_message",
    "chain_of_thought",
    "bearer",
    "raw_text",
    "raw_payload",
    "raw_arguments",
    "raw_result",
    "raw_messages",
    "tool_arguments",
    "tool_result",
    "assistant_message",
    "private_record",
    "x-goog-api-key",
    "x-api-key",
    "cookie",
    "bank_account",
    "card_number",
    "iban",
    "ssn",
)
_DSN_PATTERN = re.compile(r"postgresql(?:\+psycopg)?://[^\s\"']+", re.IGNORECASE)
_BEARER_PATTERN = re.compile(r"\bBearer\s+[A-Za-z0-9._\-+/=]{6,}", re.IGNORECASE)
_JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
_API_KEY_PATTERN = re.compile(
    r"\b(?:AIza[0-9A-Za-z\-_]{16,}|sk-[A-Za-z0-9\-_]{10,}|ghp_[A-Za-z0-9]{16,}|gar-demo-token-[A-Za-z0-9\-_]+)"
)


def redact_text(value: str) -> str:
    """Scrub database credentials, bearer tokens, JWTs, API keys, and inline DSNs."""
    scrubbed = _DSN_PATTERN.sub("postgresql://[REDACTED]", value)
    scrubbed = _BEARER_PATTERN.sub("Bearer [REDACTED]", scrubbed)
    scrubbed = _JWT_PATTERN.sub("[REDACTED_JWT]", scrubbed)
    return _API_KEY_PATTERN.sub("[REDACTED_KEY]", scrubbed)


def redact_value(value: Any) -> Any:
    """Recursively redact sensitive fields and credential strings inside nested structures."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, Mapping):
        return redact_mapping(value)
    if isinstance(value, (list, tuple)):
        return [redact_value(item) for item in value]
    return value


def redact_mapping(details: Mapping[str, Any]) -> dict[str, Any]:
    """Return a JSON-safe copy of a mapping with sensitive keys redacted."""
    clean: dict[str, Any] = {}
    for key, val in details.items():
        key_str = str(key)
        lowered = key_str.lower()
        if any(frag in lowered for frag in _SENSITIVE_KEY_FRAGMENTS):
            clean[key_str] = "[REDACTED]"
        else:
            clean[key_str] = redact_value(val)
    return clean

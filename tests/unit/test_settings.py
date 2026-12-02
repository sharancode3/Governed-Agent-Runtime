"""Configuration validation and secret-redaction tests."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import SecretStr, ValidationError
from pydantic_settings import SettingsConfigDict

from app.configuration.settings import Settings


class _IsolatedSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


def _build_settings(**kwargs: Any) -> Settings:
    return _IsolatedSettings(**kwargs)


def test_settings_safe_local_defaults_and_redaction() -> None:
    """Default local settings initialize cleanly without leaking secrets."""
    settings = _build_settings(
        model_api_key=SecretStr("super-secret-token-value"),
        database_url=SecretStr("postgresql+psycopg://gar:super-secret-db-pass@127.0.0.1:5432/gar"),
    )
    assert settings.default_max_model_turns > 0
    assert settings.default_max_action_proposals > 0

    summary_text = str(settings.redacted_summary())
    repr_text = repr(settings)
    assert "super-secret-token-value" not in summary_text
    assert "super-secret-db-pass" not in summary_text
    assert "super-secret-token-value" not in repr_text
    assert "super-secret-db-pass" not in repr_text


def test_settings_reject_invalid_budget_and_missing_provider_key() -> None:
    """Negative/zero budgets and non-scripted providers without API keys fail validation safely."""
    with pytest.raises(ValidationError):
        _build_settings(default_max_model_turns=0)

    with pytest.raises(ValidationError):
        _build_settings(default_max_action_proposals=-5)

    with pytest.raises(ValidationError):
        _build_settings(default_max_model_turns=True)

    with pytest.raises(ValidationError):
        _build_settings(model_provider="openai", model_api_key=None)


def test_settings_reject_unsupported_or_mismatched_providers_and_expose_consistent_build_version() -> None:
    """Unsupported providers fail settings validation even with an API key; build_version aligns."""
    default_settings = _build_settings()
    assert default_settings.build_version == "0.10.0"

    gemini_settings = _build_settings(
        model_provider="gemini",
        model_name="gemini-2.5-flash",
        model_api_key=SecretStr("dummy-gemini-key"),
    )
    assert gemini_settings.model_provider == "gemini"
    assert gemini_settings.model_name == "gemini-2.5-flash"

    for unsupported in ("openai", "anthropic"):
        with pytest.raises(ValidationError):
            _build_settings(
                model_provider=unsupported,
                model_name="gpt-4o",
                model_api_key=SecretStr("dummy-key-even-when-present"),
            )

    with pytest.raises(ValidationError):
        _build_settings(model_provider="scripted", model_name="gemini-2.5-flash")

    with pytest.raises(ValidationError):
        _build_settings(
            model_provider="gemini",
            model_name="scripted-deterministic-v1",
            model_api_key=SecretStr("dummy-gemini-key"),
        )

    with pytest.raises(ValidationError):
        _build_settings(
            model_provider="ollama",
            model_name="gemini-2.5-flash",
        )


def test_settings_accept_allowlisted_ollama_model_without_api_key() -> None:
    """Allowlisted local Ollama models work without an API key while preserving defaults."""
    settings = _build_settings(
        model_provider="ollama",
        model_name="qwen3:4b-instruct-2507-q4_K_M",
    )
    assert settings.model_provider == "ollama"
    assert settings.model_name == "qwen3:4b-instruct-2507-q4_K_M"
    assert str(settings.ollama_base_url) == "http://127.0.0.1:11434/"
    assert settings.ollama_max_response_bytes == 65536
    assert settings.ollama_num_ctx == 8192
    summary = settings.redacted_summary()
    assert summary["model_provider"] == "ollama"
    assert summary["model_name"] == "qwen3:4b-instruct-2507-q4_K_M"
    assert summary["ollama_base_url"] == "http://127.0.0.1:11434/"


def test_settings_reject_invalid_database_scheme_without_echoing_secret() -> None:
    """Invalid DSN error never echoes embedded credentials."""
    fake_secret = "untrusted_secret_password_987"
    with pytest.raises(ValidationError) as exc_info:
        _build_settings(
            database_url=SecretStr(f"mysql://user:{fake_secret}@localhost:3306/db"),
        )
    assert fake_secret not in str(exc_info.value)

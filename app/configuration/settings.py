"""Validated backend configuration loaded from environment variables."""

from __future__ import annotations

from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_BUILD_VERSION = "0.10.0"

SUPPORTED_GEMINI_MODELS: frozenset[str] = frozenset({"gemini-2.5-flash", "gemini-2.5-pro"})
SUPPORTED_OLLAMA_MODELS: frozenset[str] = frozenset(
    {"qwen3:4b-instruct-2507-q4_K_M", "qwen2.5-coder:3b", "gemma3:4b"}
)
SUPPORTED_ALL_MODEL_REFS: frozenset[str] = frozenset(
    {"scripted-deterministic-v1", *SUPPORTED_GEMINI_MODELS, *SUPPORTED_OLLAMA_MODELS}
)


class Settings(BaseSettings):
    """Application settings with safe local defaults and explicit secret masking."""

    model_config = SettingsConfigDict(
        env_prefix="GAR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Literal["local", "test", "ci", "dev", "render"] = "local"
    service_name: str = Field(default="gar-api", min_length=1)
    build_version: str = Field(default=DEFAULT_BUILD_VERSION, min_length=1)
    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Controlled local identity fixture (never production authentication)
    auth_mode: Literal["synthetic_fixture_only", "fail_closed_unconfigured"] = (
        "synthetic_fixture_only"
    )
    allow_dev_identity_fixture: bool = True

    # Edge / workflow bounds
    max_request_body_bytes: int = Field(default=65536, ge=1024, le=1_048_576)
    approval_ttl_seconds: int = Field(default=900, ge=30, le=86400)

    # P0 positive runtime budgets
    default_max_model_turns: int = Field(default=8, ge=1, le=100)
    default_max_action_proposals: int = Field(default=12, ge=1, le=200)

    # OPA configuration (wired in Phase 3)
    opa_url: AnyHttpUrl = Field(default="http://127.0.0.1:8181")  # type: ignore[assignment]
    opa_policy_path: str = Field(default="gar/expense/decision", min_length=1)
    opa_timeout_seconds: float = Field(default=2.0, gt=0.0, le=30.0)

    # PostgreSQL configuration (wired in Phase 4)
    database_url: SecretStr = Field(
        default=SecretStr("postgresql+psycopg://gar:CHANGE_ME_LOCAL@127.0.0.1:5432/gar")
    )
    database_timeout_seconds: float = Field(default=5.0, gt=0.0, le=60.0)

    # Model adapter configuration (scripted offline default, optional gemini, or local ollama)
    model_provider: Literal["scripted", "gemini", "ollama"] = "scripted"
    model_name: str = Field(default="scripted-deterministic-v1", min_length=1)
    model_api_key: SecretStr | None = None
    model_timeout_seconds: float = Field(default=30.0, gt=0.0, le=120.0)
    model_max_retries: int = Field(default=2, ge=0, le=5)
    gemini_api_base_url: AnyHttpUrl = Field(
        default="https://generativelanguage.googleapis.com/v1beta"  # type: ignore[assignment]
    )
    ollama_base_url: AnyHttpUrl = Field(
        default="http://127.0.0.1:11434"  # type: ignore[assignment]
    )
    ollama_max_response_bytes: int = Field(default=65536, ge=1024, le=1_048_576)
    ollama_num_ctx: int | None = Field(default=8192, ge=512, le=131072)
    auto_execute_runs: bool = False

    # Resilience and recovery bounds (Phase 7)
    max_safe_tool_retries: int = Field(default=2, ge=0, le=5)
    safe_retry_backoff_seconds: float = Field(default=0.05, ge=0.0, le=5.0)
    run_recovery_on_startup: bool = False

    @field_validator("default_max_model_turns", "default_max_action_proposals", mode="before")
    @classmethod
    def _reject_bool_budgets(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("Budget limit must be a positive integer, not a boolean.")
        return value

    @field_validator("service_name", "build_version", "host", "opa_policy_path", "model_name")
    @classmethod
    def _reject_blank_strings(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Configuration string value must not be blank.")
        return stripped

    @field_validator("database_url")
    @classmethod
    def _validate_database_dsn(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value().strip()
        if not raw or not (raw.startswith("postgresql://") or raw.startswith("postgresql+psycopg://")):
            # Do not echo raw DSN in exception text in case it embeds credentials.
            raise ValueError(
                "database_url must use a 'postgresql://' or 'postgresql+psycopg://' scheme."
            )
        return value

    @model_validator(mode="after")
    def _validate_cross_field_constraints(self) -> Settings:
        if self.model_provider == "scripted":
            if self.model_name != "scripted-deterministic-v1":
                raise ValueError(
                    "model_name must be 'scripted-deterministic-v1' when model_provider is 'scripted'."
                )
        elif self.model_provider == "gemini":
            key_val = self.model_api_key.get_secret_value().strip() if self.model_api_key else ""
            if not key_val:
                raise ValueError(
                    "model_api_key is required when model_provider is 'gemini'."
                )
            if self.model_name not in SUPPORTED_GEMINI_MODELS:
                raise ValueError(
                    f"Unsupported model_name '{self.model_name}' for provider 'gemini'."
                )
        elif self.model_provider == "ollama":
            if self.model_name not in SUPPORTED_OLLAMA_MODELS:
                raise ValueError(
                    f"Unsupported model_name '{self.model_name}' for provider 'ollama'."
                )
        return self

    def redacted_summary(self) -> dict[str, object]:
        """Return safe non-secret configuration metadata for startup diagnostics."""
        return {
            "environment": self.environment,
            "service_name": self.service_name,
            "build_version": self.build_version,
            "opa_url": str(self.opa_url),
            "opa_policy_path": self.opa_policy_path,
            "model_provider": self.model_provider,
            "model_name": self.model_name,
            "ollama_base_url": str(self.ollama_base_url),
            "default_max_model_turns": self.default_max_model_turns,
            "default_max_action_proposals": self.default_max_action_proposals,
            "database_configured": True,
            "model_api_key_configured": bool(
                self.model_api_key and self.model_api_key.get_secret_value().strip()
            ),
        }

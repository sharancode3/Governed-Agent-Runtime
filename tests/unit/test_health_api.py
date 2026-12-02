"""FastAPI bootstrap, correlation ID, error envelope, and health liveness tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict

from app.configuration.settings import Settings
from app.domain.states import DomainViolationError, ErrorCode
from app.main import create_app


class _TestSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


def _test_settings() -> Settings:
    return _TestSettings(
        environment="test",
        service_name="gar-api",
        build_version="0.10.0-test",
        database_url=SecretStr("postgresql+psycopg://gar:secret-pass@127.0.0.1:5432/gar"),
        opa_url="http://127.0.0.1:1",  # type: ignore[arg-type]
        model_provider="scripted",
    )


def test_health_live_and_ready_fail_closed_without_dependencies() -> None:
    """Liveness confirms process health; readiness fails closed (503) when DB/OPA are unreachable."""
    client = TestClient(create_app(_test_settings()))
    response = client.get("/health/live", headers={"X-Correlation-ID": "req_abc123"})
    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "req_abc123"
    assert response.json() == {
        "status": "alive",
        "service": "gar-api",
        "environment": "test",
        "build_version": "0.10.0-test",
    }

    ready_response = client.get("/health/ready")
    assert ready_response.status_code == 503
    body = ready_response.json()
    assert body["status"] == "not_ready"
    assert body["dependencies"]["postgres"] == "unavailable"
    assert body["dependencies"]["opa"] == "unavailable"
    assert "secret-pass" not in ready_response.text


def test_invalid_correlation_id_header_is_replaced() -> None:
    """Unsafe correlation headers are rejected and replaced with a generated trace ID."""
    client = TestClient(create_app(_test_settings()))
    response = client.get("/health/live", headers={"X-Correlation-ID": "bad header with spaces!"})
    assert response.status_code == 200
    cid = response.headers["X-Correlation-ID"]
    assert cid.startswith("trace_")
    assert " " not in cid


def test_domain_error_uses_safe_error_envelope() -> None:
    """DomainViolationError maps to API_AND_DATA_CONTRACTS ErrorEnvelope without internals."""
    app = create_app(_test_settings())

    @app.get("/_test/domain-error")
    def _raise_domain_error() -> None:
        raise DomainViolationError(ErrorCode.CONFLICT, "Invalid test transition")

    client = TestClient(app)
    res = client.get("/_test/domain-error", headers={"X-Correlation-ID": "corr_err_1"})
    assert res.status_code == 409
    assert res.json() == {
        "error": {
            "code": "CONFLICT",
            "message": "Invalid test transition",
            "correlation_id": "corr_err_1",
        }
    }

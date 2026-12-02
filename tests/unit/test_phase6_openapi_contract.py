"""Phase 6 OpenAPI, TypeScript client, and API documentation contract checks."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict

from app.api.auth import list_fixture_principals
from app.api.errors import ErrorEnvelope
from app.configuration.settings import Settings
from app.domain.states import ErrorCode
from app.main import create_app


class _OpenApiSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


class _StubPort:
    """Minimal placeholder port for constructing FastAPI app to inspect OpenAPI."""


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _normalize_schema(value: Any) -> Any:
    return json.loads(json.dumps(value, sort_keys=True))


def test_web_openapi_snapshot_matches_live_fastapi_schema() -> None:
    """Fail clearly when backend routes or Pydantic schemas diverge from web/openapi.json."""
    settings = _OpenApiSettings(
        environment="test",
        database_url=SecretStr("postgresql+psycopg://user:pass@127.0.0.1:5432/gar_test"),
    )
    stub: Any = _StubPort()
    app = create_app(
        settings,
        registry=stub,
        store=stub,
        policy_client=stub,
        expense_store=stub,
    )

    live_openapi = _normalize_schema(app.openapi())
    snapshot_path = _repo_root() / "web" / "openapi.json"
    assert snapshot_path.exists(), "Missing web/openapi.json snapshot."
    committed_openapi = _normalize_schema(json.loads(snapshot_path.read_text(encoding="utf-8")))

    assert live_openapi == committed_openapi, (
        "web/openapi.json is out of sync with FastAPI app.openapi(). "
        "Regenerate web/openapi.json and run `npm --prefix web run generate:api`."
    )


def test_frontend_client_endpoints_exist_in_openapi_and_contracts_doc() -> None:
    """Verify every HTTP path/method in GarApiClient matches OpenAPI and API_AND_DATA_CONTRACTS.md."""
    root = _repo_root()
    snapshot = json.loads((root / "web" / "openapi.json").read_text(encoding="utf-8"))
    openapi_paths: dict[str, dict[str, Any]] = snapshot["paths"]

    client_ts = (root / "web" / "src" / "api" / "client.ts").read_text(encoding="utf-8")
    # Match calls such as `this.request<...>("GET", `/v1/runs${qs}` ...)` or `"POST", "/v1/runs"`
    raw_calls = re.findall(
        r'this\.request(?:<[^>]+>)?\(\s*"(GET|POST)"\s*,\s*([`"])([^`"\n]+)\2',
        client_ts,
    )
    assert len(raw_calls) >= 18, f"Expected all API client methods to be discovered, got {len(raw_calls)}"

    doc_text = (root / "docs" / "backend" / "API_AND_DATA_CONTRACTS.md").read_text(encoding="utf-8")

    # Normalize template literals like `/v1/runs/${encodeURIComponent(runId)}/events${qs}`
    discovered: list[tuple[str, str]] = []
    for method, _quote, raw_path in raw_calls:
        no_qs = re.sub(r"\$\{qs\}$", "", raw_path)
        if "/v1/admin/agents/" in no_qs and "/versions/" in no_qs and no_qs.endswith("/activate"):
            normalized = "/v1/admin/agents/{agent_profile_id}/versions/{version}/activate"
        elif "/v1/admin/agents/" in no_qs and no_qs.endswith("/versions"):
            normalized = "/v1/admin/agents/{agent_profile_id}/versions"
        elif "/v1/admin/agents/" in no_qs and no_qs.endswith("/revoke"):
            normalized = "/v1/admin/agents/{agent_profile_id}/revoke"
        elif "/v1/admin/agents/" in no_qs and no_qs.endswith("/rollback"):
            normalized = "/v1/admin/agents/{agent_profile_id}/rollback"
        elif "/v1/agents/" in no_qs:
            normalized = "/v1/agents/{agent_profile_id}"
        elif "/v1/inventory/agents/" in no_qs and no_qs.endswith("/lifecycle"):
            normalized = "/v1/inventory/agents/{asset_id}/lifecycle"
        elif "/v1/inventory/agents/" in no_qs and no_qs.endswith("/assess"):
            normalized = "/v1/inventory/agents/{asset_id}/assess"
        elif "/v1/inventory/agents/" in no_qs:
            normalized = "/v1/inventory/agents/{asset_id}"
        elif "/v1/evaluation/samples/" in no_qs and no_qs.endswith("/review"):
            normalized = "/v1/evaluation/samples/{sample_id}/review"
        elif "/v1/evaluation/samples/" in no_qs and no_qs.endswith("/semantic-annotations"):
            normalized = "/v1/evaluation/samples/{sample_id}/semantic-annotations"
        elif "/v1/evaluation/samples/" in no_qs and no_qs.endswith("/semantic-adjudicate"):
            normalized = "/v1/evaluation/samples/{sample_id}/semantic-adjudicate"
        elif "/v1/reports/agents/" in no_qs and no_qs.endswith("/assessment"):
            normalized = "/v1/reports/agents/{profile_id}/assessment"
        elif no_qs == "/v1/incidents/detect":
            normalized = "/v1/incidents/detect"
        elif "/v1/incidents/" in no_qs and no_qs.endswith("/triage"):
            normalized = "/v1/incidents/{incident_id}/triage"
        elif "/v1/incidents/" in no_qs and no_qs.endswith("/contain"):
            normalized = "/v1/incidents/{incident_id}/contain"
        elif "/v1/incidents/" in no_qs and no_qs.endswith("/resolve"):
            normalized = "/v1/incidents/{incident_id}/resolve"
        elif "/v1/incidents/" in no_qs:
            normalized = "/v1/incidents/{incident_id}"
        elif "/v1/resilience/breakers/" in no_qs and no_qs.endswith("/control"):
            normalized = "/v1/resilience/breakers/{dependency_name}/control"
        elif "/v1/cost/recommendations/" in no_qs and no_qs.endswith("/decision"):
            normalized = "/v1/cost/recommendations/{rec_id}/decision"
        elif "/v1/runs/" in no_qs and no_qs.endswith("/feedback"):
            normalized = "/v1/runs/{run_id}/feedback"
        elif "/v1/runs/" in no_qs and no_qs.endswith("/events"):
            normalized = "/v1/runs/{run_id}/events"
        elif "/v1/runs/" in no_qs and no_qs.endswith("/cancel"):
            normalized = "/v1/runs/{run_id}/cancel"
        elif "/v1/runs/" in no_qs:
            normalized = "/v1/runs/{run_id}"
        elif "/v1/approvals/" in no_qs and no_qs.endswith("/decision"):
            normalized = "/v1/approvals/{approval_id}/decision"
        elif "/v1/approvals/" in no_qs:
            normalized = "/v1/approvals/{approval_id}"
        elif "/v1/actions/" in no_qs and no_qs.endswith("/reconcile"):
            normalized = "/v1/actions/{action_id}/reconcile"
        elif "/v1/actions/" in no_qs and no_qs.endswith("/resolution"):
            normalized = "/v1/actions/{action_id}/resolution"
        elif "/v1/actions/" in no_qs:
            normalized = "/v1/actions/{action_id}"
        else:
            normalized = no_qs

        discovered.append((method, normalized))
        assert normalized in openapi_paths, f"Client endpoint {normalized} missing from web/openapi.json"
        assert method.lower() in openapi_paths[normalized], (
            f"HTTP {method} missing for {normalized} in web/openapi.json"
        )
        assert f"`{method} {normalized}`" in doc_text, (
            f"`{method} {normalized}` missing from docs/backend/API_AND_DATA_CONTRACTS.md"
        )


def test_frontend_demo_fixtures_and_error_contract_hygiene() -> None:
    """Confirm frontend fixtures mirror server demo identities without embedding bearer secrets."""
    root = _repo_root()
    demo_ts = (root / "web" / "src" / "api" / "demoIdentity.ts").read_text(encoding="utf-8")
    client_ts = (root / "web" / "src" / "api" / "client.ts").read_text(encoding="utf-8")
    openapi_text = (root / "web" / "openapi.json").read_text(encoding="utf-8")

    server_ids = {p.principal_id for p in list_fixture_principals()}
    for pid in server_ids:
        assert f'"{pid}"' in demo_ts

    # Frontend client uses local-demo X-GAR-Dev-Principal header and never embeds static bearer secrets.
    assert "gar-demo-token-" not in demo_ts
    assert "gar-demo-token-" not in client_ts
    assert "X-GAR-Dev-Principal" in client_ts

    # OpenAPI schemas never include raw internal exception/SQL/secret constructs.
    for forbidden in ("Traceback", "postgresql://", "gar-demo-token-"):
        assert forbidden not in openapi_text

    # Confirm backend ErrorEnvelope matches the fields expected by web/src/api/client.ts extractApiError.
    envelope_props = set(ErrorEnvelope.model_json_schema()["$defs"]["ErrorDetail"]["properties"])
    assert {"code", "message", "correlation_id"}.issubset(envelope_props)
    assert ErrorCode.FORBIDDEN.value == "FORBIDDEN"

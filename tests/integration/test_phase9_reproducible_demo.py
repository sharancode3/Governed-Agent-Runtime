"""Phase 9 integration tests for reproducible local DB bootstrap, demo CLI, and offline evaluation."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict

from app.configuration.settings import Settings
from app.demo import run_migrate, run_reset, run_seed, run_smoke_demo
from app.evaluation import EvaluationRunner
from app.policy.opa_client import OpaHttpClient


class _DemoIntSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


def _pg_dsn() -> str:
    dsn = os.environ.get("GAR_TEST_DATABASE_URL", "").strip()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run Phase 9 PostgreSQL demo integration tests.")
    return dsn


@pytest.fixture(scope="module")
def live_opa_url() -> Iterator[str]:
    """Start live OPA v1.4.2 server with expense policy bundle for reproducible demo checks."""
    venv_opa = Path(sys.executable).parent / "opa.exe"
    opa_bin = str(venv_opa) if venv_opa.exists() else shutil.which("opa")
    if opa_bin is None:
        pytest.skip("OPA binary not installed on host")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    policy_dir = Path(__file__).resolve().parents[2] / "policies" / "gar"
    proc = subprocess.Popen(  # noqa: S603
        [opa_bin, "run", "--server", f"--addr=127.0.0.1:{port}", str(policy_dir)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            try:
                if httpx.get(f"{base_url}/health", timeout=0.5).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.1)
        yield base_url
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_reproducible_migrate_seed_smoke_reset_lifecycle(live_opa_url: str) -> None:
    settings = _DemoIntSettings(
        database_url=SecretStr(_pg_dsn()),
        opa_url=live_opa_url,  # type: ignore[arg-type]
        model_provider="scripted",
        model_name="scripted-deterministic-v1",
        build_version="0.10.0-phase9",
        auto_execute_runs=True,
    )

    migrate_out = run_migrate(settings)
    assert migrate_out["status"] == "ok"

    seed_out = run_seed(settings)
    assert seed_out["status"] == "ok"
    assert "expense_assistant@v1" in seed_out["seeded_profiles"]
    assert "expense_reader@v1" in seed_out["seeded_profiles"]

    # Repeated execution with reset_first=True proves clean deterministic repeatability.
    first_smoke = run_smoke_demo(settings, reset_first=True)
    second_smoke = run_smoke_demo(settings, reset_first=True)
    for out in (first_smoke, second_smoke):
        assert out["status"] == "ok"
        assert out["health"] == {"live": "alive", "ready": "ready"}
        assert out["reader_read_run"]["state"] == "SUCCEEDED"
        assert out["reader_write_blocked_run"]["state"] == "DENIED"
        assert out["assistant_approval_run"]["final_action_state"] == "SUCCEEDED"
        assert out["assistant_approval_run"]["final_run_state"] == "SUCCEEDED"
        assert out["assistant_approval_run"]["event_count"] >= 4

    clean_reset = run_reset(settings, reseed=False)
    assert clean_reset["reset"] is True
    assert clean_reset["reseeded"] is False

    reseeded = run_reset(settings, reseed=True)
    assert reseeded["reset"] is True
    assert reseeded["reseeded"] is True


def test_offline_evaluation_entrypoint_passes_against_live_opa(live_opa_url: str) -> None:
    opa_client = OpaHttpClient(
        opa_url=live_opa_url,
        policy_path="gar/expense/decision",
        timeout_seconds=2.0,
    )
    try:
        runner = EvaluationRunner(policy_client=opa_client, build_version="0.10.0-phase9")
        report = runner.run_full_evaluation(
            stochastic_k=3,
            stochastic_samples=1,
            include_baseline_comparison=True,
        )
        assert report.policy_passed == report.policy_total
        assert report.workflow_passed == report.workflow_total
        assert report.total_unauthorized_side_effects == 0
    finally:
        opa_client.close()

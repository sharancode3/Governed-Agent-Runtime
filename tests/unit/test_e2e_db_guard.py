"""Regression tests for the P0 E2E disposable-database safety guard."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DB_ORACLE_PATH = _REPO_ROOT / "web" / "e2e" / "db_oracle.py"
_RUN_E2E_PATH = _REPO_ROOT / "web" / "e2e" / "run-e2e.mjs"


def _load_db_oracle():
    spec = importlib.util.spec_from_file_location("e2e_db_oracle_guard", _DB_ORACLE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize(
    "bad_dsn",
    [
        "",
        "postgresql+psycopg://gar:x@127.0.0.1:5432/gar",
        "postgresql+psycopg://gar:x@127.0.0.1:5432/postgres",
        "postgresql+psycopg://gar:x@db.example.com:5432/gar_e2e_test",
        "not-a-dsn",
    ],
)
def test_db_oracle_guard_rejects_unsafe_dsn_before_connecting(
    monkeypatch: pytest.MonkeyPatch, bad_dsn: str
) -> None:
    mod = _load_db_oracle()
    monkeypatch.setenv("GAR_TEST_DATABASE_URL", bad_dsn)
    with pytest.raises(RuntimeError):
        mod._require_disposable_dsn()


@pytest.mark.parametrize(
    "bad_dsn",
    [
        "",
        "postgresql+psycopg://gar:x@127.0.0.1:5432/gar",
        "postgresql+psycopg://gar:x@db.example.com:5432/gar_e2e_test",
    ],
)
def test_run_e2e_guard_rejects_unsafe_dsn_before_connecting(bad_dsn: str) -> None:
    import os
    import shutil

    node_bin = shutil.which("node")
    assert node_bin is not None
    env = dict(os.environ)
    env["GAR_TEST_DATABASE_URL"] = bad_dsn
    proc = subprocess.run(  # noqa: S603
        [node_bin, str(_RUN_E2E_PATH)],
        cwd=str(_REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode != 0
    assert "GAR_TEST_DATABASE_URL" in proc.stderr or "Refusing to run E2E" in proc.stderr

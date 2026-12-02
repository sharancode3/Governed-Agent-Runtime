"""PostgreSQL connection pool, migrations, transactions, and safe local reset."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg_pool import ConnectionPool

from app.domain.states import DomainViolationError, ErrorCode

_DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def create_connection_pool(
    *,
    database_url: str,
    timeout_seconds: float = 5.0,
    min_size: int = 1,
    max_size: int = 5,
) -> ConnectionPool:
    """Create a pinned PostgreSQL connection pool from an environment DSN."""
    # psycopg uses standard 'postgresql://' DSN rather than SQLAlchemy '+psycopg' prefix.
    normalized_dsn = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    return ConnectionPool(
        conninfo=normalized_dsn,
        min_size=min_size,
        max_size=max_size,
        open=True,
        timeout=timeout_seconds,
        kwargs={"autocommit": False, "connect_timeout": max(1, int(timeout_seconds))},
    )


@contextmanager
def db_transaction(pool: ConnectionPool) -> Iterator[psycopg.Connection]:
    """Yield a transactional psycopg Connection, mapping DB failures to DEPENDENCY_NOT_READY."""
    try:
        with pool.connection() as conn:
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
    except DomainViolationError:
        raise
    except psycopg.Error as exc:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Database persistence operation failed.",
        ) from exc


def apply_migrations(
    pool: ConnectionPool,
    migrations_dir: Path | None = None,
) -> list[str]:
    """Apply sorted SQL migrations idempotently and return newly applied filenames."""
    target_dir = migrations_dir or _DEFAULT_MIGRATIONS_DIR
    sql_files = sorted(target_dir.glob("*.sql"))
    applied_now: list[str] = []

    with db_transaction(pool) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cur.execute("SELECT version FROM schema_migrations")
            already_applied = {row[0] for row in cur.fetchall()}

            for sql_path in sql_files:
                version = sql_path.name
                if version in already_applied:
                    continue
                sql_text = sql_path.read_text(encoding="utf-8")
                cur.execute(sql_text)
                cur.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (version,),
                )
                applied_now.append(version)

    return applied_now


def check_database_ready(pool: ConnectionPool, *, timeout_seconds: float = 1.5) -> bool:
    """Return True iff PostgreSQL accepts a connection and executes SELECT 1."""
    try:
        with pool.connection(timeout=timeout_seconds) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                row = cur.fetchone()
                return row is not None and row[0] == 1
    except Exception:
        return False


def reset_local_data(pool: ConnectionPool) -> None:
    """Safely truncate prototype tables for clean local resets while preserving schema."""
    with db_transaction(pool) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                TRUNCATE TABLE
                    optimization_recommendations,
                    cost_anomalies,
                    budget_reservations,
                    budget_pools,
                    usage_ledger,
                    pricing_catalog,
                    containment_idempotency,
                    profile_suspensions,
                    dependency_breakers,
                    incident_events,
                    incidents,
                    agent_assessment_reports,
                    online_eval_samples,
                    run_feedback,
                    telemetry_records,
                    fleet_inventory_events,
                    fleet_inventory_assets,
                    action_resolutions,
                    agent_lifecycle_events,
                    synthetic_tool_idempotency,
                    synthetic_claims,
                    audit_events,
                    tool_executions,
                    approvals,
                    authorization_decisions,
                    actions,
                    runs,
                    evaluation_runs,
                    agent_registry,
                    principals
                RESTART IDENTITY CASCADE
                """
            )

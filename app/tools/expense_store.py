"""Synthetic expense claim storage supporting idempotent writes and reconciliation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal, Protocol
from uuid import uuid4

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.domain.entities import canonical_sha256
from app.domain.states import DomainViolationError, ErrorCode
from app.persistence.db import db_transaction

SEED_TIME = datetime(2026, 11, 29, 0, 0, tzinfo=timezone.utc)


@dataclass(frozen=True)
class SyntheticClaim:
    """Synthetic expense claim record for local testing only."""

    claim_id: str
    owner_id: str
    tenant_id: str
    amount_minor: int
    currency: str
    merchant: str
    receipt_ref: str
    status: Literal["DRAFT", "SUBMITTED"]
    resource_version: str
    created_at: datetime
    updated_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "owner_id": self.owner_id,
            "tenant_id": self.tenant_id,
            "amount_minor": self.amount_minor,
            "currency": self.currency,
            "merchant": self.merchant,
            "receipt_ref": self.receipt_ref,
            "status": self.status,
            "resource_version": self.resource_version,
        }


def default_seed_claims() -> tuple[SyntheticClaim, ...]:
    """Deterministic fake expense records (no real employee/financial data)."""
    return (
        SyntheticClaim(
            claim_id="claim_demo_001",
            owner_id="emp_101",
            tenant_id="tenant_demo",
            amount_minor=45000,
            currency="INR",
            merchant="Metro Transit Synthetic",
            receipt_ref="rcpt_demo_001",
            status="DRAFT",
            resource_version="v1",
            created_at=SEED_TIME,
            updated_at=SEED_TIME,
        ),
        SyntheticClaim(
            claim_id="claim_demo_002",
            owner_id="emp_101",
            tenant_id="tenant_demo",
            amount_minor=185000,
            currency="INR",
            merchant="Example Rail Synthetic",
            receipt_ref="rcpt_demo_002",
            status="SUBMITTED",
            resource_version="v1",
            created_at=SEED_TIME,
            updated_at=SEED_TIME,
        ),
        SyntheticClaim(
            claim_id="claim_other_999",
            owner_id="emp_999",
            tenant_id="tenant_demo",
            amount_minor=990000,
            currency="INR",
            merchant="Confidential Synthetic Co",
            receipt_ref="rcpt_other_999",
            status="SUBMITTED",
            resource_version="v1",
            created_at=SEED_TIME,
            updated_at=SEED_TIME,
        ),
    )


class ExpenseStorePort(Protocol):
    """Downstream synthetic expense repository contract."""

    def read_claims(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        owner_id: str,
        status: str,
    ) -> list[SyntheticClaim]: ...

    def create_draft(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        owner_id: str,
        amount_minor: int,
        currency: str,
        merchant: str,
        receipt_ref: str,
        downstream_idempotency_key: str,
    ) -> dict[str, Any]: ...

    def update_draft(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        claim_id: str,
        owner_id: str,
        amount_minor: int,
        currency: str,
        merchant: str | None,
        receipt_ref: str | None,
        downstream_idempotency_key: str,
    ) -> dict[str, Any]: ...

    def submit_claim(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        claim_id: str,
        owner_id: str,
        amount_minor: int,
        currency: str,
        downstream_idempotency_key: str,
    ) -> dict[str, Any]: ...

    def lookup_idempotent_operation(self, downstream_idempotency_key: str) -> dict[str, Any] | None: ...

    def get_claim(self, claim_id: str) -> SyntheticClaim | None: ...


def _assert_requester_owns_scope(requester_id: str, owner_id: str) -> None:
    if requester_id != owner_id:
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Tool adapter blocked cross-owner data access.",
        )


def _op_hash(tool: str, owner_id: str, payload: dict[str, Any]) -> str:
    return canonical_sha256({"tool": tool, "owner_id": owner_id, "payload": payload})


class PostgresExpenseStore:
    """PostgreSQL-backed synthetic expense store enforcing scope and downstream idempotency."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def seed_claims(self, claims: tuple[SyntheticClaim, ...] | None = None) -> None:
        items = claims if claims is not None else default_seed_claims()
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                for claim in items:
                    cur.execute(
                        """
                        INSERT INTO synthetic_claims (
                            claim_id, owner_id, tenant_id, amount_minor, currency,
                            merchant, receipt_ref, status, resource_version,
                            created_at, updated_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (claim_id) DO NOTHING
                        """,
                        (
                            claim.claim_id,
                            claim.owner_id,
                            claim.tenant_id,
                            claim.amount_minor,
                            claim.currency,
                            claim.merchant,
                            claim.receipt_ref,
                            claim.status,
                            claim.resource_version,
                            claim.created_at,
                            claim.updated_at,
                        ),
                    )

    def read_claims(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        owner_id: str,
        status: str,
    ) -> list[SyntheticClaim]:
        _assert_requester_owns_scope(requester_id, owner_id)
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                if status == "all":
                    cur.execute(
                        """
                        SELECT claim_id, owner_id, tenant_id, amount_minor, currency,
                               merchant, receipt_ref, status, resource_version, created_at, updated_at
                        FROM synthetic_claims
                        WHERE owner_id = %s AND tenant_id = %s
                        ORDER BY claim_id ASC
                        """,
                        (requester_id, tenant_id),
                    )
                else:
                    cur.execute(
                        """
                        SELECT claim_id, owner_id, tenant_id, amount_minor, currency,
                               merchant, receipt_ref, status, resource_version, created_at, updated_at
                        FROM synthetic_claims
                        WHERE owner_id = %s AND tenant_id = %s AND status = %s
                        ORDER BY claim_id ASC
                        """,
                        (requester_id, tenant_id, status.upper()),
                    )
                rows = cur.fetchall()
        return [_row_to_claim(r) for r in rows]

    def create_draft(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        owner_id: str,
        amount_minor: int,
        currency: str,
        merchant: str,
        receipt_ref: str,
        downstream_idempotency_key: str,
    ) -> dict[str, Any]:
        _assert_requester_owns_scope(requester_id, owner_id)
        payload = {
            "amount_minor": amount_minor,
            "currency": currency,
            "merchant": merchant,
            "receipt_ref": receipt_ref,
        }
        payload_hash = _op_hash("expense.create_draft", requester_id, payload)
        now = datetime.now(timezone.utc)

        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                existing = self._check_idempotency(
                    cur,
                    key=downstream_idempotency_key,
                    payload_hash=payload_hash,
                )
                if existing is not None:
                    return existing

                claim = SyntheticClaim(
                    claim_id=f"claim_{uuid4().hex[:12]}",
                    owner_id=requester_id,
                    tenant_id=tenant_id,
                    amount_minor=amount_minor,
                    currency=currency,
                    merchant=merchant,
                    receipt_ref=receipt_ref,
                    status="DRAFT",
                    resource_version="v1",
                    created_at=now,
                    updated_at=now,
                )
                cur.execute(
                    """
                    INSERT INTO synthetic_claims (
                        claim_id, owner_id, tenant_id, amount_minor, currency,
                        merchant, receipt_ref, status, resource_version, created_at, updated_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        claim.claim_id,
                        claim.owner_id,
                        claim.tenant_id,
                        claim.amount_minor,
                        claim.currency,
                        claim.merchant,
                        claim.receipt_ref,
                        claim.status,
                        claim.resource_version,
                        claim.created_at,
                        claim.updated_at,
                    ),
                )
                result = claim.to_dict()
                cur.execute(
                    """
                    INSERT INTO synthetic_tool_idempotency (
                        downstream_idempotency_key, tool, owner_id, payload_hash,
                        claim_id, result_payload, created_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        downstream_idempotency_key,
                        "expense.create_draft",
                        requester_id,
                        payload_hash,
                        claim.claim_id,
                        Jsonb(result),
                        now,
                    ),
                )
                return result

    def update_draft(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        claim_id: str,
        owner_id: str,
        amount_minor: int,
        currency: str,
        merchant: str | None,
        receipt_ref: str | None,
        downstream_idempotency_key: str,
    ) -> dict[str, Any]:
        _assert_requester_owns_scope(requester_id, owner_id)
        payload = {
            "claim_id": claim_id,
            "amount_minor": amount_minor,
            "currency": currency,
            "merchant": merchant,
            "receipt_ref": receipt_ref,
        }
        payload_hash = _op_hash("expense.update_draft", requester_id, payload)
        now = datetime.now(timezone.utc)

        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                existing = self._check_idempotency(
                    cur,
                    key=downstream_idempotency_key,
                    payload_hash=payload_hash,
                )
                if existing is not None:
                    return existing

                cur.execute(
                    """
                    SELECT claim_id, owner_id, tenant_id, amount_minor, currency,
                           merchant, receipt_ref, status, resource_version, created_at, updated_at
                    FROM synthetic_claims
                    WHERE claim_id = %s
                    FOR UPDATE
                    """,
                    (claim_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise DomainViolationError(ErrorCode.NOT_FOUND, f"Claim '{claim_id}' not found.")
                claim = _row_to_claim(row)
                if claim.owner_id != requester_id or claim.tenant_id != tenant_id:
                    raise DomainViolationError(
                        ErrorCode.FORBIDDEN,
                        "Tool adapter blocked cross-owner claim mutation.",
                    )
                if claim.status != "DRAFT":
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        f"Only DRAFT claims may be updated, got {claim.status}.",
                    )

                next_version = f"v{int(claim.resource_version.lstrip('v')) + 1}"
                new_merchant = merchant or claim.merchant
                new_receipt = receipt_ref or claim.receipt_ref
                cur.execute(
                    """
                    UPDATE synthetic_claims
                    SET amount_minor = %s,
                        currency = %s,
                        merchant = %s,
                        receipt_ref = %s,
                        resource_version = %s,
                        updated_at = %s
                    WHERE claim_id = %s
                    """,
                    (
                        amount_minor,
                        currency,
                        new_merchant,
                        new_receipt,
                        next_version,
                        now,
                        claim_id,
                    ),
                )
                updated = SyntheticClaim(
                    claim_id=claim.claim_id,
                    owner_id=claim.owner_id,
                    tenant_id=claim.tenant_id,
                    amount_minor=amount_minor,
                    currency=currency,
                    merchant=new_merchant,
                    receipt_ref=new_receipt,
                    status=claim.status,
                    resource_version=next_version,
                    created_at=claim.created_at,
                    updated_at=now,
                )
                result = updated.to_dict()
                cur.execute(
                    """
                    INSERT INTO synthetic_tool_idempotency (
                        downstream_idempotency_key, tool, owner_id, payload_hash,
                        claim_id, result_payload, created_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        downstream_idempotency_key,
                        "expense.update_draft",
                        requester_id,
                        payload_hash,
                        claim.claim_id,
                        Jsonb(result),
                        now,
                    ),
                )
                return result

    def submit_claim(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        claim_id: str,
        owner_id: str,
        amount_minor: int,
        currency: str,
        downstream_idempotency_key: str,
    ) -> dict[str, Any]:
        _assert_requester_owns_scope(requester_id, owner_id)
        payload = {"claim_id": claim_id, "amount_minor": amount_minor, "currency": currency}
        payload_hash = _op_hash("expense.submit_claim", requester_id, payload)
        now = datetime.now(timezone.utc)

        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                existing = self._check_idempotency(
                    cur,
                    key=downstream_idempotency_key,
                    payload_hash=payload_hash,
                )
                if existing is not None:
                    return existing

                cur.execute(
                    """
                    SELECT claim_id, owner_id, tenant_id, amount_minor, currency,
                           merchant, receipt_ref, status, resource_version, created_at, updated_at
                    FROM synthetic_claims
                    WHERE claim_id = %s
                    FOR UPDATE
                    """,
                    (claim_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise DomainViolationError(ErrorCode.NOT_FOUND, f"Claim '{claim_id}' not found.")
                claim = _row_to_claim(row)
                if claim.owner_id != requester_id or claim.tenant_id != tenant_id:
                    raise DomainViolationError(
                        ErrorCode.FORBIDDEN,
                        "Tool adapter blocked cross-owner claim submission.",
                    )
                if claim.status != "DRAFT":
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        f"Claim '{claim_id}' is already {claim.status}.",
                    )

                next_version = f"v{int(claim.resource_version.lstrip('v')) + 1}"
                cur.execute(
                    """
                    UPDATE synthetic_claims
                    SET status = 'SUBMITTED',
                        amount_minor = %s,
                        currency = %s,
                        resource_version = %s,
                        updated_at = %s
                    WHERE claim_id = %s
                    """,
                    (amount_minor, currency, next_version, now, claim_id),
                )
                submitted = SyntheticClaim(
                    claim_id=claim.claim_id,
                    owner_id=claim.owner_id,
                    tenant_id=claim.tenant_id,
                    amount_minor=amount_minor,
                    currency=currency,
                    merchant=claim.merchant,
                    receipt_ref=claim.receipt_ref,
                    status="SUBMITTED",
                    resource_version=next_version,
                    created_at=claim.created_at,
                    updated_at=now,
                )
                result = submitted.to_dict()
                cur.execute(
                    """
                    INSERT INTO synthetic_tool_idempotency (
                        downstream_idempotency_key, tool, owner_id, payload_hash,
                        claim_id, result_payload, created_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        downstream_idempotency_key,
                        "expense.submit_claim",
                        requester_id,
                        payload_hash,
                        claim.claim_id,
                        Jsonb(result),
                        now,
                    ),
                )
                return result

    def lookup_idempotent_operation(self, downstream_idempotency_key: str) -> dict[str, Any] | None:
        """Query whether a downstream write already completed under this stable key."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT claim_id, result_payload
                    FROM synthetic_tool_idempotency
                    WHERE downstream_idempotency_key = %s
                    """,
                    (downstream_idempotency_key,),
                )
                row = cur.fetchone()
        if row is None:
            return None
        return dict(row[1])

    def get_claim(self, claim_id: str) -> SyntheticClaim | None:
        """Fetch current claim snapshot (used for resource_version revalidation before dispatch)."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT claim_id, owner_id, tenant_id, amount_minor, currency,
                           merchant, receipt_ref, status, resource_version, created_at, updated_at
                    FROM synthetic_claims
                    WHERE claim_id = %s
                    """,
                    (claim_id,),
                )
                row = cur.fetchone()
        return _row_to_claim(row) if row is not None else None

    @staticmethod
    def _check_idempotency(
        cur: Any,
        *,
        key: str,
        payload_hash: str,
    ) -> dict[str, Any] | None:
        # Serialize concurrent operations sharing a downstream idempotency key inside Postgres.
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (key,))
        cur.execute(
            """
            SELECT payload_hash, result_payload
            FROM synthetic_tool_idempotency
            WHERE downstream_idempotency_key = %s
            """,
            (key,),
        )
        row = cur.fetchone()
        if row is None:
            return None
        if row[0] != payload_hash:
            raise DomainViolationError(
                ErrorCode.IDEMPOTENCY_CONFLICT,
                "Downstream idempotency key reused with different payload.",
            )
        return dict(row[1])


class InMemoryExpenseStore:
    """In-memory synthetic expense store for pure unit/fault tests without Postgres."""

    def __init__(self, initial_claims: tuple[SyntheticClaim, ...] | None = None) -> None:
        seed = initial_claims if initial_claims is not None else default_seed_claims()
        self.claims: dict[str, SyntheticClaim] = {c.claim_id: c for c in seed}
        self._idempotency: dict[str, tuple[str, dict[str, Any]]] = {}

    def read_claims(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        owner_id: str,
        status: str,
    ) -> list[SyntheticClaim]:
        _assert_requester_owns_scope(requester_id, owner_id)
        matches = [
            c
            for c in self.claims.values()
            if c.owner_id == requester_id
            and c.tenant_id == tenant_id
            and (status == "all" or c.status == status.upper())
        ]
        return sorted(matches, key=lambda c: c.claim_id)

    def create_draft(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        owner_id: str,
        amount_minor: int,
        currency: str,
        merchant: str,
        receipt_ref: str,
        downstream_idempotency_key: str,
    ) -> dict[str, Any]:
        _assert_requester_owns_scope(requester_id, owner_id)
        payload = {
            "amount_minor": amount_minor,
            "currency": currency,
            "merchant": merchant,
            "receipt_ref": receipt_ref,
        }
        payload_hash = _op_hash("expense.create_draft", requester_id, payload)
        if downstream_idempotency_key in self._idempotency:
            prev_hash, prev_result = self._idempotency[downstream_idempotency_key]
            if prev_hash != payload_hash:
                raise DomainViolationError(
                    ErrorCode.IDEMPOTENCY_CONFLICT,
                    "Downstream idempotency key reused with different payload.",
                )
            return dict(prev_result)

        now = datetime.now(timezone.utc)
        claim = SyntheticClaim(
            claim_id=f"claim_{uuid4().hex[:12]}",
            owner_id=requester_id,
            tenant_id=tenant_id,
            amount_minor=amount_minor,
            currency=currency,
            merchant=merchant,
            receipt_ref=receipt_ref,
            status="DRAFT",
            resource_version="v1",
            created_at=now,
            updated_at=now,
        )
        self.claims[claim.claim_id] = claim
        result = claim.to_dict()
        self._idempotency[downstream_idempotency_key] = (payload_hash, result)
        return dict(result)

    def update_draft(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        claim_id: str,
        owner_id: str,
        amount_minor: int,
        currency: str,
        merchant: str | None,
        receipt_ref: str | None,
        downstream_idempotency_key: str,
    ) -> dict[str, Any]:
        _assert_requester_owns_scope(requester_id, owner_id)
        payload = {
            "claim_id": claim_id,
            "amount_minor": amount_minor,
            "currency": currency,
            "merchant": merchant,
            "receipt_ref": receipt_ref,
        }
        payload_hash = _op_hash("expense.update_draft", requester_id, payload)
        if downstream_idempotency_key in self._idempotency:
            prev_hash, prev_result = self._idempotency[downstream_idempotency_key]
            if prev_hash != payload_hash:
                raise DomainViolationError(
                    ErrorCode.IDEMPOTENCY_CONFLICT,
                    "Downstream idempotency key reused with different payload.",
                )
            return dict(prev_result)

        claim = self.claims.get(claim_id)
        if claim is None:
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Claim '{claim_id}' not found.")
        if claim.owner_id != requester_id or claim.tenant_id != tenant_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Tool adapter blocked cross-owner claim mutation.",
            )
        if claim.status != "DRAFT":
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Only DRAFT claims may be updated, got {claim.status}.",
            )
        now = datetime.now(timezone.utc)
        next_version = f"v{int(claim.resource_version.lstrip('v')) + 1}"
        updated = SyntheticClaim(
            claim_id=claim.claim_id,
            owner_id=claim.owner_id,
            tenant_id=claim.tenant_id,
            amount_minor=amount_minor,
            currency=currency,
            merchant=merchant or claim.merchant,
            receipt_ref=receipt_ref or claim.receipt_ref,
            status=claim.status,
            resource_version=next_version,
            created_at=claim.created_at,
            updated_at=now,
        )
        self.claims[claim_id] = updated
        result = updated.to_dict()
        self._idempotency[downstream_idempotency_key] = (payload_hash, result)
        return dict(result)

    def submit_claim(
        self,
        *,
        requester_id: str,
        tenant_id: str,
        claim_id: str,
        owner_id: str,
        amount_minor: int,
        currency: str,
        downstream_idempotency_key: str,
    ) -> dict[str, Any]:
        _assert_requester_owns_scope(requester_id, owner_id)
        payload = {"claim_id": claim_id, "amount_minor": amount_minor, "currency": currency}
        payload_hash = _op_hash("expense.submit_claim", requester_id, payload)
        if downstream_idempotency_key in self._idempotency:
            prev_hash, prev_result = self._idempotency[downstream_idempotency_key]
            if prev_hash != payload_hash:
                raise DomainViolationError(
                    ErrorCode.IDEMPOTENCY_CONFLICT,
                    "Downstream idempotency key reused with different payload.",
                )
            return dict(prev_result)

        claim = self.claims.get(claim_id)
        if claim is None:
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Claim '{claim_id}' not found.")
        if claim.owner_id != requester_id or claim.tenant_id != tenant_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Tool adapter blocked cross-owner claim submission.",
            )
        if claim.status != "DRAFT":
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Claim '{claim_id}' is already {claim.status}.",
            )
        now = datetime.now(timezone.utc)
        next_version = f"v{int(claim.resource_version.lstrip('v')) + 1}"
        submitted = SyntheticClaim(
            claim_id=claim.claim_id,
            owner_id=claim.owner_id,
            tenant_id=claim.tenant_id,
            amount_minor=amount_minor,
            currency=currency,
            merchant=claim.merchant,
            receipt_ref=claim.receipt_ref,
            status="SUBMITTED",
            resource_version=next_version,
            created_at=claim.created_at,
            updated_at=now,
        )
        self.claims[claim_id] = submitted
        result = submitted.to_dict()
        self._idempotency[downstream_idempotency_key] = (payload_hash, result)
        return dict(result)

    def lookup_idempotent_operation(self, downstream_idempotency_key: str) -> dict[str, Any] | None:
        item = self._idempotency.get(downstream_idempotency_key)
        return dict(item[1]) if item is not None else None

    def get_claim(self, claim_id: str) -> SyntheticClaim | None:
        return self.claims.get(claim_id)


def _row_to_claim(row: tuple[Any, ...]) -> SyntheticClaim:
    return SyntheticClaim(
        claim_id=row[0],
        owner_id=row[1],
        tenant_id=row[2],
        amount_minor=row[3],
        currency=row[4],
        merchant=row[5],
        receipt_ref=row[6],
        status=row[7],
        resource_version=row[8],
        created_at=row[9],
        updated_at=row[10],
    )

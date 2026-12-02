"""Phase 02 role-scoped telemetry query, windowed summary, and run feedback service."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.domain.entities import PrincipalContext, RunFeedback, TelemetryRecord
from app.domain.ports import TelemetryStorePort, WorkflowStorePort
from app.domain.states import (
    DomainViolationError,
    ErrorCode,
    FeedbackRating,
    TelemetryOutcomeCategory,
)
from app.telemetry.exporter import TelemetryHealthSnapshot
from app.telemetry.logger import StructuredTelemetryLogger
from app.telemetry.redaction import redact_text

_TELEMETRY_ADMIN_ROLES = frozenset({"operator", "approver"})


class TelemetryService:
    """Role-scoped operational telemetry query, aggregation, and feedback service."""

    def __init__(
        self,
        *,
        telemetry_store: TelemetryStorePort,
        workflow_store: WorkflowStorePort,
        telemetry_logger: StructuredTelemetryLogger | None = None,
    ) -> None:
        self._telemetry_store = telemetry_store
        self._workflow_store = workflow_store
        self._telemetry_logger = telemetry_logger

    def get_health(self) -> TelemetryHealthSnapshot:
        """Return bounded telemetry dispatcher and exporter health snapshot."""
        if self._telemetry_logger is not None:
            return self._telemetry_logger.health_snapshot()
        return TelemetryHealthSnapshot(
            status="healthy",
            queue_capacity=256,
            buffered_count=0,
            exported_count=0,
            dropped_count=0,
            failure_count=0,
            last_error_code=None,
            last_failure_at=None,
        )

    def list_records(
        self,
        *,
        principal: PrincipalContext,
        run_id: str | None = None,
        action_id: str | None = None,
        correlation_id: str | None = None,
        category: str | None = None,
        outcome_category: str | None = None,
        agent_profile_id: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[TelemetryRecord], int]:
        """List redacted telemetry records enforcing tenant & run-ownership RBAC."""
        if created_after is not None and created_before is not None and created_after > created_before:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "created_after must be earlier than or equal to created_before.",
            )

        is_fleet_reader = bool(principal.roles & _TELEMETRY_ADMIN_ROLES)
        if not is_fleet_reader:
            if not run_id:
                raise DomainViolationError(
                    ErrorCode.FORBIDDEN,
                    "Operator or approver role is required for cross-run telemetry queries.",
                )
            run = self._workflow_store.get_run(run_id)
            if run is None or run.tenant_id != principal.tenant_id:
                raise DomainViolationError(
                    ErrorCode.NOT_FOUND,
                    f"Run '{run_id}' was not found.",
                )
            if run.principal_id != principal.principal_id:
                raise DomainViolationError(
                    ErrorCode.FORBIDDEN,
                    "Run telemetry is restricted to its owning principal or operator/approver roles.",
                )

        parsed_outcome: TelemetryOutcomeCategory | None = None
        if outcome_category is not None:
            try:
                parsed_outcome = TelemetryOutcomeCategory(outcome_category.strip().upper())
            except ValueError as exc:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Unsupported outcome_category filter '{outcome_category}'.",
                ) from exc

        normalized_category = category.strip().lower() if isinstance(category, str) and category.strip() else None
        return self._telemetry_store.list_telemetry_records(
            tenant_id=principal.tenant_id,
            run_id=run_id,
            action_id=action_id,
            correlation_id=correlation_id,
            category=normalized_category,
            outcome_category=parsed_outcome,
            agent_profile_id=agent_profile_id,
            created_after=created_after,
            created_before=created_before,
            limit=limit,
            offset=offset,
        )

    def get_summary(
        self,
        *,
        principal: PrincipalContext,
        agent_profile_id: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
    ) -> dict[str, object]:
        """Compute time-windowed summary metrics with explicit denominators and exporter health."""
        if not (principal.roles & _TELEMETRY_ADMIN_ROLES):
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Operator or approver role is required to view telemetry summaries.",
            )
        if created_after is not None and created_before is not None and created_after > created_before:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "created_after must be earlier than or equal to created_before.",
            )
        summary = dict(
            self._telemetry_store.summarize_telemetry(
                tenant_id=principal.tenant_id,
                agent_profile_id=agent_profile_id,
                created_after=created_after,
                created_before=created_before,
            )
        )
        health = self.get_health()
        summary["exporter_health"] = {
            "status": health.status,
            "queue_capacity": health.queue_capacity,
            "buffered_count": health.buffered_count,
            "exported_count": health.exported_count,
            "dropped_count": health.dropped_count,
            "failure_count": health.failure_count,
            "last_error_code": health.last_error_code,
            "last_failure_at": health.last_failure_at,
        }
        return summary

    def submit_feedback(
        self,
        *,
        principal: PrincipalContext,
        run_id: str,
        rating: str,
        category: str = "outcome_quality",
        comment: str | None = None,
        correlation_id: str = "corr-feedback",
        now: datetime | None = None,
    ) -> RunFeedback:
        """Record role-authorized qualitative feedback linked to an existing run."""
        run = self._workflow_store.get_run(run_id)
        if run is None or run.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Run '{run_id}' was not found.",
            )
        if run.principal_id != principal.principal_id and not (
            principal.roles & _TELEMETRY_ADMIN_ROLES
        ):
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Run feedback is restricted to its owning principal or operator/approver roles.",
            )

        try:
            parsed_rating = FeedbackRating(rating.strip().upper())
        except ValueError as exc:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                f"Unsupported feedback rating '{rating}'.",
            ) from exc

        cleaned_category = category.strip()
        if not cleaned_category or len(cleaned_category) > 64:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Feedback category must be between 1 and 64 characters.",
            )

        scrubbed_comment: str | None = None
        if comment is not None:
            stripped = comment.strip()
            if len(stripped) > 500:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    "Feedback comment must not exceed 500 characters.",
                )
            scrubbed_comment = redact_text(stripped) if stripped else None

        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        feedback = RunFeedback(
            feedback_id=f"fb_{uuid4().hex[:16]}",
            run_id=run.run_id,
            tenant_id=run.tenant_id,
            principal_id=principal.principal_id,
            rating=parsed_rating,
            category=cleaned_category,
            comment=scrubbed_comment,
            created_at=utc_now,
        )
        self._telemetry_store.save_run_feedback(feedback)
        if self._telemetry_logger is not None:
            self._telemetry_logger.record_telemetry_event(
                event_type="RUN_FEEDBACK_RECORDED",
                actor_type="principal",
                actor_id=principal.principal_id,
                correlation_id=correlation_id,
                tenant_id=run.tenant_id,
                run_id=run.run_id,
                registry_version=run.agent_profile_version,
                policy_version=run.policy_version,
                event_time=utc_now,
                details={
                    "agent_profile_id": run.agent_profile_id,
                    "agent_profile_version": run.agent_profile_version,
                    "outcome": parsed_rating.value,
                    "source": cleaned_category,
                },
            )
        return feedback

    def list_feedback(
        self,
        *,
        principal: PrincipalContext,
        run_id: str,
    ) -> list[RunFeedback]:
        """List role-authorized feedback items for an existing run."""
        run = self._workflow_store.get_run(run_id)
        if run is None or run.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Run '{run_id}' was not found.",
            )
        if run.principal_id != principal.principal_id and not (
            principal.roles & _TELEMETRY_ADMIN_ROLES
        ):
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Run feedback is restricted to its owning principal or operator/approver roles.",
            )
        return self._telemetry_store.list_run_feedback(
            run_id=run.run_id,
            tenant_id=run.tenant_id,
        )

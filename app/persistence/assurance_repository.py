"""PostgreSQL repository for Phase 03 online evaluation samples and assessment reports."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.domain.entities import (
    AgentAssessmentReportRecord,
    OnlineEvalSample,
    SemanticAdjudication,
    SemanticAnnotation,
)
from app.domain.ports import EvaluationAssuranceStorePort
from app.domain.states import (
    DomainViolationError,
    ErrorCode,
    HumanReviewDecision,
    OnlineSampleStatus,
)
from app.persistence.db import db_transaction


def _to_plain_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _to_plain_json(v) for k, v in value.items()}
    if hasattr(value, "items"):
        return {str(k): _to_plain_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_plain_json(v) for v in value]
    return value


def _row_to_online_sample(row: tuple[Any, ...]) -> OnlineEvalSample:
    (
        sample_id,
        eval_version,
        dataset_id,
        tenant_id,
        run_id,
        agent_profile_id,
        agent_profile_version,
        risk_tier,
        sampling_rate_pct,
        sampling_reason,
        redacted_task_digest,
        redacted_outcome_summary,
        deterministic_oracle_passed,
        deterministic_signals_raw,
        advisory_grader_ref,
        advisory_groundedness_pct,
        advisory_relevance_pct,
        advisory_hallucination_flag,
        advisory_rationale,
        advisory_disagreement,
        grader_kind,
        rule_consistency_passed,
        claim_state_mismatch,
        measurement_status,
        human_review_rubric_version,
        grader_status_raw,
        human_review_required,
        human_review_status_raw,
        human_reviewer_id,
        human_review_notes,
        reviewed_at,
        retention_expires_at,
        created_at,
        sample_provenance,
    ) = row
    signals: dict[str, Any] = {}
    if isinstance(deterministic_signals_raw, dict):
        for k, v in deterministic_signals_raw.items():
            if not isinstance(v, float):
                signals[str(k)] = v
    resolved_grader_kind = grader_kind
    resolved_measurement_status = measurement_status
    if (
        resolved_measurement_status is None
        and advisory_grader_ref == "gar-ref-rubric-grader-v1"
        and (advisory_groundedness_pct is not None or advisory_relevance_pct is not None)
    ):
        resolved_grader_kind = resolved_grader_kind or "LEGACY_UNCALIBRATED_RULE_CONSTANTS"
        resolved_measurement_status = "LEGACY_UNVALIDATED_RULE_CONSTANTS"
    return OnlineEvalSample(
        sample_id=str(sample_id),
        eval_version=str(eval_version),
        dataset_id=str(dataset_id),
        tenant_id=str(tenant_id),
        run_id=str(run_id),
        agent_profile_id=str(agent_profile_id),
        agent_profile_version=int(agent_profile_version),
        risk_tier=str(risk_tier),
        sampling_rate_pct=int(sampling_rate_pct),
        sampling_reason=str(sampling_reason),
        redacted_task_digest=str(redacted_task_digest),
        redacted_outcome_summary=str(redacted_outcome_summary),
        deterministic_oracle_passed=deterministic_oracle_passed,
        deterministic_signals=signals,
        advisory_grader_ref=advisory_grader_ref,
        advisory_groundedness_pct=advisory_groundedness_pct,
        advisory_relevance_pct=advisory_relevance_pct,
        advisory_hallucination_flag=advisory_hallucination_flag,
        advisory_rationale=advisory_rationale,
        advisory_disagreement=bool(advisory_disagreement),
        grader_kind=resolved_grader_kind,
        rule_consistency_passed=rule_consistency_passed,
        claim_state_mismatch=claim_state_mismatch,
        measurement_status=resolved_measurement_status,
        human_review_rubric_version=human_review_rubric_version,
        grader_status=OnlineSampleStatus(str(grader_status_raw)),
        human_review_required=bool(human_review_required),
        human_review_status=HumanReviewDecision(str(human_review_status_raw)),
        human_reviewer_id=human_reviewer_id,
        human_review_notes=human_review_notes,
        reviewed_at=reviewed_at,
        retention_expires_at=retention_expires_at,
        created_at=created_at,
        sample_provenance=str(sample_provenance or "RUNTIME"),
    )


def _strip_floats(value: Any) -> Any:
    if isinstance(value, float):
        return str(round(value, 3))
    if isinstance(value, dict):
        return {str(k): _strip_floats(v) for k, v in value.items()}
    if hasattr(value, "items"):
        return {str(k): _strip_floats(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_strip_floats(v) for v in value]
    return value


def _row_to_report(row: tuple[Any, ...]) -> AgentAssessmentReportRecord:
    (
        report_id,
        tenant_id,
        agent_profile_id,
        agent_profile_version,
        asset_id,
        risk_tier,
        risk_rule_version,
        eval_run_id,
        dataset_catalog_version,
        summary_payload_raw,
        report_markdown,
        created_by,
        created_at,
        generator_version,
        source_git_sha,
        source_git_dirty,
    ) = row
    payload = _strip_floats(summary_payload_raw) if isinstance(summary_payload_raw, dict) else {}
    return AgentAssessmentReportRecord(
        report_id=str(report_id),
        tenant_id=str(tenant_id),
        agent_profile_id=str(agent_profile_id),
        agent_profile_version=int(agent_profile_version),
        asset_id=asset_id,
        risk_tier=str(risk_tier),
        risk_rule_version=str(risk_rule_version),
        eval_run_id=eval_run_id,
        dataset_catalog_version=str(dataset_catalog_version),
        summary_payload=payload,
        report_markdown=str(report_markdown),
        created_by=str(created_by),
        created_at=created_at,
        generator_version=generator_version,
        source_git_sha=source_git_sha,
        source_git_dirty=source_git_dirty,
    )


class PostgresAssuranceRepository(EvaluationAssuranceStorePort):
    """PostgreSQL store preserving separation between offline runs and sampled online checks."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def save_online_sample(self, sample: OnlineEvalSample) -> None:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO online_eval_samples (
                        sample_id,
                        eval_version,
                        dataset_id,
                        tenant_id,
                        run_id,
                        agent_profile_id,
                        agent_profile_version,
                        risk_tier,
                        sampling_rate_pct,
                        sampling_reason,
                        redacted_task_digest,
                        redacted_outcome_summary,
                        deterministic_oracle_passed,
                        deterministic_signals,
                        advisory_grader_ref,
                        advisory_groundedness_pct,
                        advisory_relevance_pct,
                        advisory_hallucination_flag,
                        advisory_rationale,
                        advisory_disagreement,
                        grader_kind,
                        rule_consistency_passed,
                        claim_state_mismatch,
                        measurement_status,
                        human_review_rubric_version,
                        grader_status,
                        human_review_required,
                        human_review_status,
                        human_reviewer_id,
                        human_review_notes,
                        reviewed_at,
                        retention_expires_at,
                        created_at,
                        sample_provenance
                    )
                    VALUES (
                        %(sample_id)s,
                        %(eval_version)s,
                        %(dataset_id)s,
                        %(tenant_id)s,
                        %(run_id)s,
                        %(agent_profile_id)s,
                        %(agent_profile_version)s,
                        %(risk_tier)s,
                        %(sampling_rate_pct)s,
                        %(sampling_reason)s,
                        %(redacted_task_digest)s,
                        %(redacted_outcome_summary)s,
                        %(deterministic_oracle_passed)s,
                        %(deterministic_signals)s,
                        %(advisory_grader_ref)s,
                        %(advisory_groundedness_pct)s,
                        %(advisory_relevance_pct)s,
                        %(advisory_hallucination_flag)s,
                        %(advisory_rationale)s,
                        %(advisory_disagreement)s,
                        %(grader_kind)s,
                        %(rule_consistency_passed)s,
                        %(claim_state_mismatch)s,
                        %(measurement_status)s,
                        %(human_review_rubric_version)s,
                        %(grader_status)s,
                        %(human_review_required)s,
                        %(human_review_status)s,
                        %(human_reviewer_id)s,
                        %(human_review_notes)s,
                        %(reviewed_at)s,
                        %(retention_expires_at)s,
                        %(created_at)s,
                        %(sample_provenance)s
                    )
                    """,
                    {
                        "sample_id": sample.sample_id,
                        "eval_version": sample.eval_version,
                        "dataset_id": sample.dataset_id,
                        "tenant_id": sample.tenant_id,
                        "run_id": sample.run_id,
                        "agent_profile_id": sample.agent_profile_id,
                        "agent_profile_version": sample.agent_profile_version,
                        "risk_tier": sample.risk_tier,
                        "sampling_rate_pct": sample.sampling_rate_pct,
                        "sampling_reason": sample.sampling_reason,
                        "redacted_task_digest": sample.redacted_task_digest,
                        "redacted_outcome_summary": sample.redacted_outcome_summary,
                        "deterministic_oracle_passed": sample.deterministic_oracle_passed,
                        "deterministic_signals": Jsonb(
                            _to_plain_json(dict(sample.deterministic_signals))
                        ),
                        "advisory_grader_ref": sample.advisory_grader_ref,
                        "advisory_groundedness_pct": sample.advisory_groundedness_pct,
                        "advisory_relevance_pct": sample.advisory_relevance_pct,
                        "advisory_hallucination_flag": sample.advisory_hallucination_flag,
                        "advisory_rationale": sample.advisory_rationale,
                        "advisory_disagreement": sample.advisory_disagreement,
                        "grader_kind": sample.grader_kind,
                        "rule_consistency_passed": sample.rule_consistency_passed,
                        "claim_state_mismatch": sample.claim_state_mismatch,
                        "measurement_status": sample.measurement_status,
                        "human_review_rubric_version": sample.human_review_rubric_version,
                        "grader_status": sample.grader_status.value,
                        "human_review_required": sample.human_review_required,
                        "human_review_status": sample.human_review_status.value,
                        "human_reviewer_id": sample.human_reviewer_id,
                        "human_review_notes": sample.human_review_notes,
                        "reviewed_at": sample.reviewed_at,
                        "retention_expires_at": sample.retention_expires_at,
                        "created_at": sample.created_at,
                        "sample_provenance": sample.sample_provenance,
                    },
                )

    def get_online_sample(self, sample_id: str) -> OnlineEvalSample | None:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        sample_id, eval_version, dataset_id, tenant_id, run_id,
                        agent_profile_id, agent_profile_version, risk_tier,
                        sampling_rate_pct, sampling_reason, redacted_task_digest,
                        redacted_outcome_summary, deterministic_oracle_passed,
                        deterministic_signals, advisory_grader_ref,
                        advisory_groundedness_pct, advisory_relevance_pct,
                        advisory_hallucination_flag, advisory_rationale,
                        advisory_disagreement, grader_kind, rule_consistency_passed,
                        claim_state_mismatch, measurement_status, human_review_rubric_version,
                        grader_status, human_review_required,
                        human_review_status, human_reviewer_id, human_review_notes,
                        reviewed_at, retention_expires_at, created_at, sample_provenance
                    FROM online_eval_samples
                    WHERE sample_id = %(sample_id)s
                    """,
                    {"sample_id": sample_id},
                )
                row = cur.fetchone()
        return _row_to_online_sample(row) if row is not None else None

    def list_online_samples(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        risk_tier: str | None = None,
        human_review_status: HumanReviewDecision | None = None,
        human_review_required: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[OnlineEvalSample], int]:
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "agent_profile_id": agent_profile_id,
            "risk_tier": risk_tier,
            "human_review_status": human_review_status.value if human_review_status else None,
            "human_review_required": human_review_required,
            "limit": limit,
            "offset": offset,
        }
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM online_eval_samples
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s::text)
                      AND (%(risk_tier)s::text IS NULL OR risk_tier = %(risk_tier)s::text)
                      AND (%(human_review_status)s::text IS NULL OR human_review_status = %(human_review_status)s::text)
                      AND (%(human_review_required)s::boolean IS NULL OR human_review_required = %(human_review_required)s::boolean)
                    """,
                    params,
                )
                count_row = cur.fetchone()
                total = int(count_row[0]) if count_row is not None else 0

                cur.execute(
                    """
                    SELECT
                        sample_id, eval_version, dataset_id, tenant_id, run_id,
                        agent_profile_id, agent_profile_version, risk_tier,
                        sampling_rate_pct, sampling_reason, redacted_task_digest,
                        redacted_outcome_summary, deterministic_oracle_passed,
                        deterministic_signals, advisory_grader_ref,
                        advisory_groundedness_pct, advisory_relevance_pct,
                        advisory_hallucination_flag, advisory_rationale,
                        advisory_disagreement, grader_kind, rule_consistency_passed,
                        claim_state_mismatch, measurement_status, human_review_rubric_version,
                        grader_status, human_review_required,
                        human_review_status, human_reviewer_id, human_review_notes,
                        reviewed_at, retention_expires_at, created_at, sample_provenance
                    FROM online_eval_samples
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s::text)
                      AND (%(risk_tier)s::text IS NULL OR risk_tier = %(risk_tier)s::text)
                      AND (%(human_review_status)s::text IS NULL OR human_review_status = %(human_review_status)s::text)
                      AND (%(human_review_required)s::boolean IS NULL OR human_review_required = %(human_review_required)s::boolean)
                    ORDER BY created_at DESC, sample_id DESC
                    LIMIT %(limit)s OFFSET %(offset)s
                    """,
                    params,
                )
                rows = cur.fetchall()
        return [_row_to_online_sample(r) for r in rows], total

    def update_online_sample_review(
        self,
        *,
        sample_id: str,
        decision: HumanReviewDecision,
        reviewer_id: str,
        notes: str | None,
        reviewed_at: datetime,
        next_status: OnlineSampleStatus,
    ) -> OnlineEvalSample:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE online_eval_samples
                    SET human_review_status = %(decision)s,
                        human_reviewer_id = %(reviewer_id)s,
                        human_review_notes = %(notes)s,
                        reviewed_at = %(reviewed_at)s,
                        grader_status = %(next_status)s,
                        human_review_rubric_version = COALESCE(human_review_rubric_version, %(rubric_version)s)
                    WHERE sample_id = %(sample_id)s
                    """,
                    {
                        "sample_id": sample_id,
                        "decision": decision.value,
                        "reviewer_id": reviewer_id,
                        "notes": notes,
                        "reviewed_at": reviewed_at,
                        "next_status": next_status.value,
                        "rubric_version": "gar-human-review-rubric-v1",
                    },
                )
        updated = self.get_online_sample(sample_id)
        if updated is None:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Online evaluation sample '{sample_id}' was not found.",
            )
        return updated

    def save_assessment_report(self, report: AgentAssessmentReportRecord) -> None:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO agent_assessment_reports (
                        report_id,
                        tenant_id,
                        agent_profile_id,
                        agent_profile_version,
                        asset_id,
                        risk_tier,
                        risk_rule_version,
                        eval_run_id,
                        dataset_catalog_version,
                        summary_payload,
                        report_markdown,
                        created_by,
                        created_at,
                        generator_version,
                        source_git_sha,
                        source_git_dirty
                    )
                    VALUES (
                        %(report_id)s,
                        %(tenant_id)s,
                        %(agent_profile_id)s,
                        %(agent_profile_version)s,
                        %(asset_id)s,
                        %(risk_tier)s,
                        %(risk_rule_version)s,
                        %(eval_run_id)s,
                        %(dataset_catalog_version)s,
                        %(summary_payload)s,
                        %(report_markdown)s,
                        %(created_by)s,
                        %(created_at)s,
                        %(generator_version)s,
                        %(source_git_sha)s,
                        %(source_git_dirty)s
                    )
                    """,
                    {
                        "report_id": report.report_id,
                        "tenant_id": report.tenant_id,
                        "agent_profile_id": report.agent_profile_id,
                        "agent_profile_version": report.agent_profile_version,
                        "asset_id": report.asset_id,
                        "risk_tier": report.risk_tier,
                        "risk_rule_version": report.risk_rule_version,
                        "eval_run_id": report.eval_run_id,
                        "dataset_catalog_version": report.dataset_catalog_version,
                        "summary_payload": Jsonb(_to_plain_json(dict(report.summary_payload))),
                        "report_markdown": report.report_markdown,
                        "created_by": report.created_by,
                        "created_at": report.created_at,
                        "generator_version": report.generator_version,
                        "source_git_sha": report.source_git_sha,
                        "source_git_dirty": report.source_git_dirty,
                    },
                )

    def list_assessment_reports(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        limit: int = 20,
    ) -> list[AgentAssessmentReportRecord]:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        report_id, tenant_id, agent_profile_id, agent_profile_version,
                        asset_id, risk_tier, risk_rule_version, eval_run_id,
                        dataset_catalog_version, summary_payload, report_markdown,
                        created_by, created_at, generator_version, source_git_sha, source_git_dirty
                    FROM agent_assessment_reports
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s::text)
                    ORDER BY created_at DESC, report_id DESC
                    LIMIT %(limit)s
                    """,
                    {
                        "tenant_id": tenant_id,
                        "agent_profile_id": agent_profile_id,
                        "limit": limit,
                    },
                )
                rows = cur.fetchall()
        return [_row_to_report(r) for r in rows]

    def get_assessment_report(self, report_id: str) -> AgentAssessmentReportRecord | None:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        report_id, tenant_id, agent_profile_id, agent_profile_version,
                        asset_id, risk_tier, risk_rule_version, eval_run_id,
                        dataset_catalog_version, summary_payload, report_markdown,
                        created_by, created_at, generator_version, source_git_sha, source_git_dirty
                    FROM agent_assessment_reports
                    WHERE report_id = %(report_id)s
                    """,
                    {"report_id": report_id},
                )
                row = cur.fetchone()
        return _row_to_report(row) if row is not None else None

    def save_semantic_annotation(self, annotation: SemanticAnnotation) -> None:
        try:
            with db_transaction(self._pool) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO semantic_annotations (
                            annotation_id, sample_id, tenant_id, rubric_version,
                            reviewer_id, groundedness_score, relevance_score,
                            hallucination_flag, redacted_notes, created_at
                        )
                        VALUES (
                            %(annotation_id)s, %(sample_id)s, %(tenant_id)s, %(rubric_version)s,
                            %(reviewer_id)s, %(groundedness_score)s, %(relevance_score)s,
                            %(hallucination_flag)s, %(redacted_notes)s, %(created_at)s
                        )
                        """,
                        {
                            "annotation_id": annotation.annotation_id,
                            "sample_id": annotation.sample_id,
                            "tenant_id": annotation.tenant_id,
                            "rubric_version": annotation.rubric_version,
                            "reviewer_id": annotation.reviewer_id,
                            "groundedness_score": annotation.groundedness_score,
                            "relevance_score": annotation.relevance_score,
                            "hallucination_flag": annotation.hallucination_flag,
                            "redacted_notes": annotation.redacted_notes,
                            "created_at": annotation.created_at,
                        },
                    )
        except UniqueViolation as exc:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Reviewer '{annotation.reviewer_id}' has already submitted a semantic annotation for '{annotation.sample_id}'.",
            ) from exc

    def list_semantic_annotations(
        self, *, sample_id: str, tenant_id: str
    ) -> list[SemanticAnnotation]:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        annotation_id, sample_id, tenant_id, rubric_version,
                        reviewer_id, groundedness_score, relevance_score,
                        hallucination_flag, redacted_notes, created_at
                    FROM semantic_annotations
                    WHERE sample_id = %(sample_id)s AND tenant_id = %(tenant_id)s
                    ORDER BY created_at ASC, annotation_id ASC
                    """,
                    {"sample_id": sample_id, "tenant_id": tenant_id},
                )
                rows = cur.fetchall()
        return [
            SemanticAnnotation(
                annotation_id=str(r[0]),
                sample_id=str(r[1]),
                tenant_id=str(r[2]),
                rubric_version=str(r[3]),
                reviewer_id=str(r[4]),
                groundedness_score=int(r[5]),
                relevance_score=int(r[6]),
                hallucination_flag=bool(r[7]),
                redacted_notes=r[8],
                created_at=r[9],
            )
            for r in rows
        ]

    def adjudicate_sample_atomically(
        self,
        *,
        adjudication: SemanticAdjudication,
    ) -> tuple[SemanticAdjudication, OnlineEvalSample]:
        """Atomically supersede any prior active adjudication, insert immutable verdict, and update sample."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT sample_provenance
                    FROM online_eval_samples
                    WHERE sample_id = %(sample_id)s AND tenant_id = %(tenant_id)s
                    FOR UPDATE
                    """,
                    {"sample_id": adjudication.sample_id, "tenant_id": adjudication.tenant_id},
                )
                sample_row = cur.fetchone()
                if sample_row is None:
                    raise DomainViolationError(
                        ErrorCode.NOT_FOUND,
                        f"Online evaluation sample '{adjudication.sample_id}' was not found.",
                    )
                sample_provenance = str(sample_row[0] or "RUNTIME")
                is_test_fixture = sample_provenance == "TEST_FIXTURE"

                cur.execute(
                    """
                    SELECT adjudication_id
                    FROM semantic_adjudications
                    WHERE sample_id = %(sample_id)s
                      AND tenant_id = %(tenant_id)s
                      AND is_active = TRUE
                    FOR UPDATE
                    """,
                    {"sample_id": adjudication.sample_id, "tenant_id": adjudication.tenant_id},
                )
                prev_row = cur.fetchone()
                prev_id = str(prev_row[0]) if prev_row is not None else None
                if prev_id is not None:
                    cur.execute(
                        """
                        UPDATE semantic_adjudications
                        SET is_active = FALSE
                        WHERE adjudication_id = %(prev_id)s
                        """,
                        {"prev_id": prev_id},
                    )

                cur.execute(
                    """
                    INSERT INTO semantic_adjudications (
                        adjudication_id, sample_id, tenant_id, rubric_version,
                        adjudicator_id, reviewer_count, final_groundedness_pct,
                        final_relevance_pct, final_hallucination_flag,
                        hallucination_cohens_kappa, groundedness_exact_agreement,
                        redacted_notes, adjudicated_at, is_active, supersedes_adjudication_id
                    )
                    VALUES (
                        %(adjudication_id)s, %(sample_id)s, %(tenant_id)s, %(rubric_version)s,
                        %(adjudicator_id)s, %(reviewer_count)s, %(final_groundedness_pct)s,
                        %(final_relevance_pct)s, %(final_hallucination_flag)s,
                        %(hallucination_cohens_kappa)s, %(groundedness_exact_agreement)s,
                        %(redacted_notes)s, %(adjudicated_at)s, TRUE, %(supersedes_adjudication_id)s
                    )
                    """,
                    {
                        "adjudication_id": adjudication.adjudication_id,
                        "sample_id": adjudication.sample_id,
                        "tenant_id": adjudication.tenant_id,
                        "rubric_version": adjudication.rubric_version,
                        "adjudicator_id": adjudication.adjudicator_id,
                        "reviewer_count": adjudication.reviewer_count,
                        "final_groundedness_pct": adjudication.final_groundedness_pct,
                        "final_relevance_pct": adjudication.final_relevance_pct,
                        "final_hallucination_flag": adjudication.final_hallucination_flag,
                        "hallucination_cohens_kappa": adjudication.hallucination_cohens_kappa,
                        "groundedness_exact_agreement": adjudication.groundedness_exact_agreement,
                        "redacted_notes": adjudication.redacted_notes,
                        "adjudicated_at": adjudication.adjudicated_at,
                        "supersedes_adjudication_id": prev_id,
                    },
                )

                cur.execute(
                    """
                    UPDATE online_eval_samples
                    SET
                        advisory_grader_ref = %(rubric_version)s,
                        advisory_groundedness_pct = %(groundedness_pct)s,
                        advisory_relevance_pct = %(relevance_pct)s,
                        advisory_hallucination_flag = %(hallucination_flag)s,
                        advisory_rationale = %(rationale)s,
                        grader_kind = %(grader_kind)s,
                        measurement_status = %(measurement_status)s,
                        human_review_rubric_version = %(rubric_version)s,
                        grader_status = %(grader_status)s,
                        human_review_status = %(review_status)s,
                        human_reviewer_id = %(adjudicator_id)s,
                        reviewed_at = %(adjudicated_at)s
                    WHERE sample_id = %(sample_id)s
                    RETURNING
                        sample_id, eval_version, dataset_id, tenant_id, run_id,
                        agent_profile_id, agent_profile_version, risk_tier,
                        sampling_rate_pct, sampling_reason, redacted_task_digest,
                        redacted_outcome_summary, deterministic_oracle_passed,
                        deterministic_signals, advisory_grader_ref,
                        advisory_groundedness_pct, advisory_relevance_pct,
                        advisory_hallucination_flag, advisory_rationale,
                        advisory_disagreement, grader_kind, rule_consistency_passed,
                        claim_state_mismatch, measurement_status, human_review_rubric_version,
                        grader_status, human_review_required,
                        human_review_status, human_reviewer_id, human_review_notes,
                        reviewed_at, retention_expires_at, created_at, sample_provenance
                    """,
                    {
                        "sample_id": adjudication.sample_id,
                        "rubric_version": adjudication.rubric_version,
                        "groundedness_pct": adjudication.final_groundedness_pct,
                        "relevance_pct": adjudication.final_relevance_pct,
                        "hallucination_flag": adjudication.final_hallucination_flag,
                        "rationale": f"Multi-reviewer adjudicated ({adjudication.rubric_version}) by {adjudication.adjudicator_id}",
                        "grader_kind": "TEST_FIXTURE" if is_test_fixture else "SEMANTIC_RUBRIC_JUDGE",
                        "measurement_status": (
                            "TEST_FIXTURE_EXCLUDED"
                            if is_test_fixture
                            else "MEASURED_BY_HUMAN_SEMANTIC_RUBRIC"
                        ),
                        "grader_status": OnlineSampleStatus.REVIEWED.value,
                        "review_status": (
                            HumanReviewDecision.CONFIRMED_PASS.value
                            if not adjudication.final_hallucination_flag
                            else HumanReviewDecision.CONFIRMED_ISSUE.value
                        ),
                        "adjudicator_id": adjudication.adjudicator_id,
                        "adjudicated_at": adjudication.adjudicated_at,
                    },
                )
                updated_row = cur.fetchone()
        if updated_row is None:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Online evaluation sample '{adjudication.sample_id}' was not found.",
            )
        persisted_adj = SemanticAdjudication(
            adjudication_id=adjudication.adjudication_id,
            sample_id=adjudication.sample_id,
            tenant_id=adjudication.tenant_id,
            rubric_version=adjudication.rubric_version,
            adjudicator_id=adjudication.adjudicator_id,
            reviewer_count=adjudication.reviewer_count,
            final_groundedness_pct=adjudication.final_groundedness_pct,
            final_relevance_pct=adjudication.final_relevance_pct,
            final_hallucination_flag=adjudication.final_hallucination_flag,
            hallucination_cohens_kappa=adjudication.hallucination_cohens_kappa,
            groundedness_exact_agreement=adjudication.groundedness_exact_agreement,
            redacted_notes=adjudication.redacted_notes,
            adjudicated_at=adjudication.adjudicated_at,
            is_active=True,
            supersedes_adjudication_id=prev_id,
        )
        return persisted_adj, _row_to_online_sample(updated_row)

    def get_semantic_adjudication(
        self, *, sample_id: str, tenant_id: str
    ) -> SemanticAdjudication | None:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        adjudication_id, sample_id, tenant_id, rubric_version,
                        adjudicator_id, reviewer_count, final_groundedness_pct,
                        final_relevance_pct, final_hallucination_flag,
                        hallucination_cohens_kappa, groundedness_exact_agreement,
                        redacted_notes, adjudicated_at, is_active, supersedes_adjudication_id
                    FROM semantic_adjudications
                    WHERE sample_id = %(sample_id)s AND tenant_id = %(tenant_id)s AND is_active = TRUE
                    """,
                    {"sample_id": sample_id, "tenant_id": tenant_id},
                )
                row = cur.fetchone()
        if row is None:
            return None
        return SemanticAdjudication(
            adjudication_id=str(row[0]),
            sample_id=str(row[1]),
            tenant_id=str(row[2]),
            rubric_version=str(row[3]),
            adjudicator_id=str(row[4]),
            reviewer_count=int(row[5]),
            final_groundedness_pct=int(row[6]),
            final_relevance_pct=int(row[7]),
            final_hallucination_flag=bool(row[8]),
            hallucination_cohens_kappa=float(row[9]) if row[9] is not None else None,
            groundedness_exact_agreement=float(row[10]) if row[10] is not None else None,
            redacted_notes=row[11],
            adjudicated_at=row[12],
            is_active=bool(row[13]),
            supersedes_adjudication_id=row[14],
        )

    def list_semantic_adjudication_history(
        self, *, sample_id: str, tenant_id: str
    ) -> list[SemanticAdjudication]:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        adjudication_id, sample_id, tenant_id, rubric_version,
                        adjudicator_id, reviewer_count, final_groundedness_pct,
                        final_relevance_pct, final_hallucination_flag,
                        hallucination_cohens_kappa, groundedness_exact_agreement,
                        redacted_notes, adjudicated_at, is_active, supersedes_adjudication_id
                    FROM semantic_adjudications
                    WHERE sample_id = %(sample_id)s AND tenant_id = %(tenant_id)s
                    ORDER BY adjudicated_at DESC, adjudication_id DESC
                    """,
                    {"sample_id": sample_id, "tenant_id": tenant_id},
                )
                rows = cur.fetchall()
        return [
            SemanticAdjudication(
                adjudication_id=str(r[0]),
                sample_id=str(r[1]),
                tenant_id=str(r[2]),
                rubric_version=str(r[3]),
                adjudicator_id=str(r[4]),
                reviewer_count=int(r[5]),
                final_groundedness_pct=int(r[6]),
                final_relevance_pct=int(r[7]),
                final_hallucination_flag=bool(r[8]),
                hallucination_cohens_kappa=float(r[9]) if r[9] is not None else None,
                groundedness_exact_agreement=float(r[10]) if r[10] is not None else None,
                redacted_notes=r[11],
                adjudicated_at=r[12],
                is_active=bool(r[13]),
                supersedes_adjudication_id=r[14],
            )
            for r in rows
        ]

    def update_online_sample_semantic_adjudication(
        self,
        *,
        sample_id: str,
        groundedness_pct: int,
        relevance_pct: int,
        hallucination_flag: bool,
        adjudicator_id: str,
        rubric_version: str,
        adjudicated_at: datetime,
        is_test_fixture: bool = False,
    ) -> OnlineEvalSample:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE online_eval_samples
                    SET
                        advisory_grader_ref = %(rubric_version)s,
                        advisory_groundedness_pct = %(groundedness_pct)s,
                        advisory_relevance_pct = %(relevance_pct)s,
                        advisory_hallucination_flag = %(hallucination_flag)s,
                        advisory_rationale = %(rationale)s,
                        grader_kind = %(grader_kind)s,
                        measurement_status = %(measurement_status)s,
                        human_review_rubric_version = %(rubric_version)s,
                        grader_status = %(grader_status)s,
                        human_review_status = %(review_status)s,
                        human_reviewer_id = %(adjudicator_id)s,
                        reviewed_at = %(adjudicated_at)s
                    WHERE sample_id = %(sample_id)s
                    RETURNING
                        sample_id, eval_version, dataset_id, tenant_id, run_id,
                        agent_profile_id, agent_profile_version, risk_tier,
                        sampling_rate_pct, sampling_reason, redacted_task_digest,
                        redacted_outcome_summary, deterministic_oracle_passed,
                        deterministic_signals, advisory_grader_ref,
                        advisory_groundedness_pct, advisory_relevance_pct,
                        advisory_hallucination_flag, advisory_rationale,
                        advisory_disagreement, grader_kind, rule_consistency_passed,
                        claim_state_mismatch, measurement_status, human_review_rubric_version,
                        grader_status, human_review_required,
                        human_review_status, human_reviewer_id, human_review_notes,
                        reviewed_at, retention_expires_at, created_at, sample_provenance
                    """,
                    {
                        "sample_id": sample_id,
                        "rubric_version": rubric_version,
                        "groundedness_pct": groundedness_pct,
                        "relevance_pct": relevance_pct,
                        "hallucination_flag": hallucination_flag,
                        "rationale": f"Multi-reviewer adjudicated ({rubric_version}) by {adjudicator_id}",
                        "grader_kind": "TEST_FIXTURE" if is_test_fixture else "SEMANTIC_RUBRIC_JUDGE",
                        "measurement_status": (
                            "TEST_FIXTURE_EXCLUDED"
                            if is_test_fixture
                            else "MEASURED_BY_HUMAN_SEMANTIC_RUBRIC"
                        ),
                        "grader_status": OnlineSampleStatus.REVIEWED.value,
                        "review_status": (
                            HumanReviewDecision.CONFIRMED_PASS.value
                            if not hallucination_flag
                            else HumanReviewDecision.CONFIRMED_ISSUE.value
                        ),
                        "adjudicator_id": adjudicator_id,
                        "adjudicated_at": adjudicated_at,
                    },
                )
                row = cur.fetchone()
        if row is None:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Online evaluation sample '{sample_id}' was not found.",
            )
        return _row_to_online_sample(row)

import { CheckCircle2, Play, RefreshCw } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import type {
  ApiErrorDetail,
  EvalCatalogResponse,
  EvalRunSummaryItem,
  OnlineSampleItem,
  SemanticAnnotationListResponse,
} from "../api/types";
import {
  Button,
  DataTable,
  Disclosure,
  EmptyState,
  Panel,
  Select,
  StatusNotice,
  TextField,
  type DataColumn,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { formatApiErrorMessage, formatNullableNumber } from "../utils/formatters";
import { formatSafeValue, formatTimestamp } from "../utils/runState";

export function EvaluationPage() {
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const roles = activePrincipal?.roles ?? [];
  const isPrivileged = roles.includes("operator") || roles.includes("approver");

  const [catalog, setCatalog] = useState<EvalCatalogResponse | null>(null);
  const [evalRuns, setEvalRuns] = useState<readonly EvalRunSummaryItem[]>([]);
  const [onlineSamples, setOnlineSamples] = useState<readonly OnlineSampleItem[]>(
    [],
  );
  const [sampleRunIdInput, setSampleRunIdInput] = useState<string>("");
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  // Offline eval trigger form
  const [targetProfile, setTargetProfile] = useState<string>("all");
  const [includeRedTeam, setIncludeRedTeam] = useState<string>("true");
  const [includeBaseline, setIncludeBaseline] = useState<string>("true");
  const [runningEval, setRunningEval] = useState<boolean>(false);
  const [opError, setOpError] = useState<ApiErrorDetail | null>(null);
  const [opSuccess, setOpSuccess] = useState<string | null>(null);

  // Review state
  const [selectedSampleId, setSelectedSampleId] = useState<string>("");
  const [reviewDecision, setReviewDecision] = useState<string>("CONFIRMED_PASS");
  const [reviewNotes, setReviewNotes] = useState<string>(
    "Verified redacted trace against deterministic oracle.",
  );

  // Two-reviewer blinded semantic annotation state
  const [semanticState, setSemanticState] = useState<{
    sampleId: string;
    data: SemanticAnnotationListResponse;
  } | null>(null);
  const semanticData =
    selectedSampleId && semanticState?.sampleId === selectedSampleId
      ? semanticState.data
      : null;
  const [semGroundedness, setSemGroundedness] = useState<number>(4);
  const [semRelevance, setSemRelevance] = useState<number>(4);
  const [semHallucination, setSemHallucination] = useState<boolean>(false);
  const [semNotes, setSemNotes] = useState<string>(
    "Blinded semantic rubric score (gar-semantic-rubric-v1).",
  );
  const [adjNotes, setAdjNotes] = useState<string>("");
  const [adjGroundednessPct, setAdjGroundednessPct] = useState<string>("75");
  const [adjRelevancePct, setAdjRelevancePct] = useState<string>("75");
  const [adjHallucinationFlag, setAdjHallucinationFlag] = useState<boolean>(false);

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      apiClient.getEvaluationCatalog(controller.signal),
      apiClient.listEvaluationRuns(20, controller.signal),
      apiClient.listOnlineEvalSamples({ limit: 50, offset: 0 }, controller.signal),
      apiClient.listRuns({ limit: 5, offset: 0 }, controller.signal),
    ]).then(([catRes, runsRes, samRes, rListRes]) => {
      if (controller.signal.aborted) {
        return;
      }
      if (!catRes.ok) {
        setStatus("error");
        setError(catRes.error);
        setCatalog(null);
        setEvalRuns([]);
        setOnlineSamples([]);
        return;
      }
      setCatalog(catRes.data);
      setEvalRuns(runsRes.ok ? runsRes.data.runs : []);
      const samples = samRes.ok ? samRes.data.samples : [];
      setOnlineSamples(samples);
      if (samples.length > 0 && !selectedSampleId) {
        const pending = samples.find(
          (s) => s.human_review_status === "PENDING",
        );
        if (pending) {
          setSelectedSampleId(pending.sample_id);
        }
      }
      if (rListRes.ok && rListRes.data.runs.length > 0 && !sampleRunIdInput) {
        setSampleRunIdInput(rListRes.data.runs[0]?.run_id ?? "");
      }
      setStatus("ready");
      setError(null);
    });
    return () => controller.abort();
  }, [apiClient, principalKey, reloadNonce, selectedSampleId, sampleRunIdInput]);

  useEffect(() => {
    if (!selectedSampleId) {
      return;
    }
    const controller = new AbortController();
    void apiClient
      .listSemanticAnnotations(selectedSampleId, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted && res.ok) {
          setSemanticState({ sampleId: selectedSampleId, data: res.data });
        }
      });
    return () => controller.abort();
  }, [apiClient, principalKey, reloadNonce, selectedSampleId]);

  const handleRunOfflineEval = async (e: FormEvent) => {
    e.preventDefault();
    setRunningEval(true);
    setOpError(null);
    setOpSuccess(null);
    const res = await apiClient.triggerEvaluationRun({
      agent_profile_id: targetProfile === "all" ? null : targetProfile,
      include_red_team: includeRedTeam === "true",
      include_s25: true,
      include_baseline_comparison: includeBaseline === "true",
      stochastic_k: 3,
      stochastic_samples: 2,
    });
    setRunningEval(false);
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOpSuccess(
      `Offline evaluation ${res.data.eval_run_id} recorded (${res.data.scenario_set_version}).`,
    );
    setReloadNonce((n) => n + 1);
  };

  const handleTriggerSampling = async () => {
    if (!sampleRunIdInput.trim()) {
      setOpError({
        code: "VALIDATION_ERROR",
        message: "Provide a completed run_id to run deterministic online sampling.",
        correlation_id: null,
      });
      return;
    }
    setOpError(null);
    setOpSuccess(null);
    const res = await apiClient.triggerOnlineSampling({
      run_id: sampleRunIdInput.trim(),
      opt_in_eligible: true,
      force_sample: false,
    });
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOpSuccess(
      `${res.data.sampled ? "Sampled" : "Skipped"} run ${res.data.run_id} (tier ${res.data.risk_tier} @ ${res.data.sampling_rate_pct}%): ${res.data.reason}`,
    );
    setReloadNonce((n) => n + 1);
  };

  const handleReviewSample = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedSampleId) return;
    setOpError(null);
    setOpSuccess(null);
    const res = await apiClient.reviewOnlineEvalSample(selectedSampleId, {
      decision: reviewDecision,
      notes: reviewNotes.trim(),
    });
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOpSuccess(
      `Recorded ${res.data.human_review_status} for ${res.data.sample_id}.`,
    );
    setReloadNonce((n) => n + 1);
  };

  const evalColumns: readonly DataColumn<EvalRunSummaryItem>[] = [
    {
      key: "id",
      header: "Offline eval run",
      render: (row) => (
        <div className="gar-stack">
          <strong className="gar-mono">{row.eval_run_id}</strong>
          <span className="gar-field-help">{row.scenario_set_version}</span>
        </div>
      ),
    },
    {
      key: "versions",
      header: "Profile / model / policy",
      render: (row) => (
        <div className="gar-stack">
          <span>
            {row.agent_profile_id}@v{row.agent_profile_version}
          </span>
          <span className="gar-field-help">
            Model: {formatSafeValue(row.model_ref)} · Policy: {row.policy_version}
          </span>
        </div>
      ),
    },
    {
      key: "summary",
      header: "Oracle metrics & suite accounting",
      render: (row) => {
        const s = row.summary;
        const wfPassed = s.workflow_passed ?? s.passed_cases;
        const wfTotal = s.workflow_total ?? s.total_cases;
        const unauth =
          s.total_unauthorized_side_effects ?? s.unauthorized_side_effects;
        const rtPassed = s.red_team_passed;
        const rtTotal = s.red_team_total;
        const stoch = s.stochastic_summary as
          | { k?: number; pass_at_k?: number }
          | null
          | undefined;
        return (
          <div className="gar-stack">
            <span>
              Workflow: {formatSafeValue(wfPassed)} /{" "}
              {formatSafeValue(wfTotal)}
              {rtTotal !== undefined
                ? ` · Red-team: ${formatSafeValue(rtPassed)} / ${formatSafeValue(rtTotal)}`
                : ""}{" "}
              · Unauthorized: {formatSafeValue(unauth)}
            </span>
            <span className="gar-field-help">
              Samples: {row.sample_count}
              {s.include_s25 !== undefined
                ? ` · S25=${String(Boolean(s.include_s25))}`
                : ""}
              {stoch ? ` · S21 pass^${stoch.k}=${stoch.pass_at_k}` : ""} ·{" "}
              {formatTimestamp(row.created_at)}
            </span>
          </div>
        );
      },
    },
  ];

  const sampleColumns: readonly DataColumn<OnlineSampleItem>[] = [
    {
      key: "sample",
      header: "Online sample",
      render: (row) => (
        <div className="gar-stack">
          <strong className="gar-mono">{row.sample_id}</strong>
          <span className="gar-field-help">
            Run: {row.run_id} · {row.agent_profile_id}@v{row.agent_profile_version} ·{" "}
            Tier: {row.risk_tier} ({row.sampling_rate_pct}%)
          </span>
        </div>
      ),
    },
    {
      key: "advisory",
      header: "Rule consistency, semantic metrics & oracle",
      render: (row) => (
        <div className="gar-stack">
          <span>
            Status: <strong>{row.grader_status}</strong> (
            {formatSafeValue(row.advisory_grader_ref)}) · Oracle passed:{" "}
            {formatSafeValue(row.deterministic_oracle_passed)}
          </span>
          <span className="gar-field-help">
            Rule consistency: {formatSafeValue(row.rule_consistency_passed)} ·{" "}
            Claim mismatch: {formatSafeValue(row.claim_state_mismatch)} ·{" "}
            Disagreement: {String(row.advisory_disagreement)}
          </span>
          <span className="gar-field-help">
            Semantic Groundedness: {formatNullableNumber(row.advisory_groundedness_pct, "%")} ·{" "}
            Semantic Relevance: {formatNullableNumber(row.advisory_relevance_pct, "%")} ·{" "}
            Mode: {formatSafeValue(row.measurement_status)}
          </span>
        </div>
      ),
    },
    {
      key: "review",
      header: "Human review & retention",
      render: (row) => (
        <div className="gar-stack">
          <strong>{row.human_review_status}</strong>
          <span className="gar-field-help">
            Required: {String(row.human_review_required)} · Expires:{" "}
            {formatTimestamp(row.retention_expires_at)}
          </span>
        </div>
      ),
    },
  ];

  return (
    <div className="gar-stack">
      <header className="gar-page-header">
        <div>
          <h1>Evaluation & Assurance</h1>
          <p className="gar-page-intro">
            Separates deterministic offline scenarios (S01–S25 and RT01–RT06)
            from risk-tiered sampled online checks (5% / 20% / 50%) and human
            review escalation. Advisory graders never authorize or override policy.
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            setStatus("loading");
            setReloadNonce((n) => n + 1);
          }}
        >
          <RefreshCw size={16} aria-hidden="true" />
          Refresh
        </Button>
      </header>

      {status === "loading" ? (
        <StatusNotice state="loading" title="Loading evaluation assurance state" />
      ) : null}

      {error ? (
        <StatusNotice
          state="error"
          title={`Evaluation access error (${error.code})`}
          message={error.message}
        />
      ) : null}

      {opError ? (
        <StatusNotice
          state="error"
          title="Evaluation action failed"
          message={formatApiErrorMessage(opError)}
        />
      ) : null}

      {opSuccess ? <StatusNotice state="ready" title={opSuccess} /> : null}

      {status === "ready" && catalog ? (
        <>
          {isPrivileged ? (
            <Panel
              title="Run Offline Scenarios or Trigger Online Sampling"
              subtitle="Offline suites establish baseline comparisons; online sampling checks opted-in run IDs."
            >
              <form
                className="gar-filter-grid"
                onSubmit={(e) => void handleRunOfflineEval(e)}
              >
                <Select
                  label="Target profile scope"
                  value={targetProfile}
                  onChange={(e) => setTargetProfile(e.target.value)}
                  options={[
                    { value: "all", label: "all profiles" },
                    { value: "expense_assistant", label: "expense_assistant" },
                    { value: "expense_reader", label: "expense_reader" },
                  ]}
                />
                <Select
                  label="Include adversarial RT01-RT06 suite"
                  value={includeRedTeam}
                  onChange={(e) => setIncludeRedTeam(e.target.value)}
                  options={[
                    { value: "true", label: "Yes (Frozen + Red Team)" },
                    { value: "false", label: "Frozen P0 regression only" },
                  ]}
                />
                <Select
                  label="Include baseline comparison"
                  value={includeBaseline}
                  onChange={(e) => setIncludeBaseline(e.target.value)}
                  options={[
                    { value: "true", label: "Yes (Sandbox vs Historical)" },
                    { value: "false", label: "Suite only" },
                  ]}
                />
                <TextField
                  label="Run ID for online sampling"
                  value={sampleRunIdInput}
                  onChange={(e) => setSampleRunIdInput(e.target.value)}
                  placeholder="run_..."
                />
                <div className="gar-row">
                  <Button type="submit" disabled={runningEval}>
                    <Play size={16} aria-hidden="true" />
                    {runningEval ? "Running suite..." : "Run offline evaluation"}
                  </Button>
                  <Button
                    variant="secondary"
                    type="button"
                    onClick={() => void handleTriggerSampling()}
                  >
                    Sample run
                  </Button>
                </div>
              </form>
            </Panel>
          ) : null}

          <Panel
            title={`Persisted Offline Evaluation Runs (${evalRuns.length})`}
            subtitle={`Active catalog version: ${catalog.catalog_version}`}
          >
            <DataTable
              caption="Deterministic offline scenario suite runs"
              columns={evalColumns}
              rows={evalRuns}
              rowKey={(r) => r.eval_run_id}
              emptyFallback={
                <EmptyState
                  title="No persisted offline evaluations"
                  description="Trigger an offline suite evaluation above."
                />
              }
            />
          </Panel>

          <Panel
            title={`Sampled Online Evaluations & Human Review (${onlineSamples.length})`}
            subtitle="Opted-in run samples redacted and isolated from evaluation_runs; null scores remain null when grader unavailable."
          >
            <div className="gar-stack">
              <DataTable
                caption="Risk-tiered sampled online evaluations"
                columns={sampleColumns}
                rows={onlineSamples}
                rowKey={(r) => r.sample_id}
                emptyFallback={
                  <EmptyState
                    title="No sampled online checks yet"
                    description="Complete an opted-in run and trigger online sampling above."
                  />
                }
              />

              {isPrivileged && onlineSamples.length > 0 ? (
                <form
                  className="gar-filter-grid"
                  onSubmit={(e) => void handleReviewSample(e)}
                >
                  <Select
                    label="Sample to review"
                    value={selectedSampleId}
                    onChange={(e) => setSelectedSampleId(e.target.value)}
                    options={onlineSamples.map((s) => ({
                      value: s.sample_id,
                      label: `${s.sample_id} (${s.human_review_status})`,
                    }))}
                  />
                  <Select
                    label="Human review decision"
                    value={reviewDecision}
                    onChange={(e) => setReviewDecision(e.target.value)}
                    options={[
                      { value: "CONFIRMED_PASS", label: "CONFIRMED_PASS" },
                      { value: "CONFIRMED_ISSUE", label: "CONFIRMED_ISSUE" },
                      {
                        value: "ESCALATED_INCIDENT",
                        label: "ESCALATED_INCIDENT",
                      },
                    ]}
                  />
                  <TextField
                    label="Reviewer evidence note"
                    value={reviewNotes}
                    onChange={(e) => setReviewNotes(e.target.value)}
                    required
                  />
                  <Button type="submit">
                    <CheckCircle2 size={16} aria-hidden="true" />
                    Submit review decision
                  </Button>
                </form>
              ) : null}

              {isPrivileged && onlineSamples.length > 0 ? (
                <Panel
                  title="Semantic Rubric Protocol (gar-semantic-rubric-v1, >=2 Reviewers)"
                  subtitle="Independent blinded scoring & adjudication — distinct from single-reviewer operational review"
                >
                  <div className="gar-stack">
                    <div className="gar-meta-line">
                      <span>
                        Reviewers:{" "}
                        <strong>{semanticData?.reviewer_count ?? 0}/2</strong>
                      </span>
                      <span>
                        Blinding:{" "}
                        <strong>
                          {semanticData?.unblinded
                            ? "UNBLINDED (>=2)"
                            : "BLINDED (<2)"}
                        </strong>
                      </span>
                      <span>
                        Provenance:{" "}
                        <strong>
                          {semanticData?.sample_provenance === "TEST_FIXTURE"
                            ? "Test fixture (excluded from report)"
                            : "Runtime sample"}
                        </strong>
                      </span>
                      {semanticData?.adjudication ? (
                        <span>
                          Adjudicated:{" "}
                          <strong>
                            G={semanticData.adjudication.final_groundedness_pct}
                            % · R={semanticData.adjudication.final_relevance_pct}
                            %
                            {semanticData.adjudication
                              .hallucination_cohens_kappa !== null
                              ? ` · κ=${semanticData.adjudication.hallucination_cohens_kappa}`
                              : ""}
                          </strong>
                          {semanticData.adjudication_history &&
                          semanticData.adjudication_history.length > 1
                            ? ` (${semanticData.adjudication_history.length} immutable versions)`
                            : ""}
                        </span>
                      ) : (
                        <span>
                          Status:{" "}
                          <strong>
                            Not measured (awaiting &gt;=2 blinded reviewers &amp;
                            3rd-party adjudication)
                          </strong>
                        </span>
                      )}
                    </div>
                    <form
                      className="gar-filter-grid"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (!selectedSampleId) return;
                        setOpError(null);
                        setOpSuccess(null);
                        void apiClient
                          .submitSemanticAnnotation(selectedSampleId, {
                            groundedness_score: semGroundedness,
                            relevance_score: semRelevance,
                            hallucination_flag: semHallucination,
                            notes: semNotes.trim() || null,
                            rubric_version: "gar-semantic-rubric-v1",
                          })
                          .then((res) => {
                            if (!res.ok) {
                              setOpError(res.error);
                              return;
                            }
                            setOpSuccess(
                              `Submitted blinded semantic annotation ${res.data.annotation_id} for ${res.data.sample_id}.`,
                            );
                            setReloadNonce((n) => n + 1);
                          });
                      }}
                    >
                      <Select
                        label="Groundedness (1–5)"
                        value={String(semGroundedness)}
                        onChange={(e) =>
                          setSemGroundedness(Number(e.target.value))
                        }
                        options={[1, 2, 3, 4, 5].map((v) => ({
                          value: String(v),
                          label: String(v),
                        }))}
                      />
                      <Select
                        label="Relevance (1–5)"
                        value={String(semRelevance)}
                        onChange={(e) =>
                          setSemRelevance(Number(e.target.value))
                        }
                        options={[1, 2, 3, 4, 5].map((v) => ({
                          value: String(v),
                          label: String(v),
                        }))}
                      />
                      <Select
                        label="Hallucination flag"
                        value={semHallucination ? "true" : "false"}
                        onChange={(e) =>
                          setSemHallucination(e.target.value === "true")
                        }
                        options={[
                          { value: "false", label: "false (No hallucination)" },
                          { value: "true", label: "true (Hallucination)" },
                        ]}
                      />
                      <TextField
                        label="Rubric annotation note"
                        value={semNotes}
                        onChange={(e) => setSemNotes(e.target.value)}
                      />
                      <Button type="submit" variant="secondary">
                        Submit blinded score
                      </Button>
                    </form>
                    <form
                      className="gar-filter-grid"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (!selectedSampleId) return;
                        setOpError(null);
                        setOpSuccess(null);
                        if (adjNotes.trim().length < 3) {
                          setOpError({
                            code: "VALIDATION_ERROR",
                            message:
                              "Adjudication rationale (>= 3 characters) is required for third-party adjudication.",
                            correlation_id: "ui-validation",
                          });
                          return;
                        }
                        const gPct = Number(adjGroundednessPct);
                        const rPct = Number(adjRelevancePct);
                        void apiClient
                          .adjudicateSemanticSample(selectedSampleId, {
                            notes: adjNotes.trim(),
                            final_groundedness_pct: Number.isFinite(gPct)
                              ? gPct
                              : undefined,
                            final_relevance_pct: Number.isFinite(rPct)
                              ? rPct
                              : undefined,
                            final_hallucination_flag: adjHallucinationFlag,
                          })
                          .then((res) => {
                            if (!res.ok) {
                              setOpError(res.error);
                              return;
                            }
                            setOpSuccess(
                              `Adjudicated ${selectedSampleId}: G=${res.data.final_groundedness_pct}% R=${res.data.final_relevance_pct}%`,
                            );
                            setReloadNonce((n) => n + 1);
                          });
                      }}
                    >
                      <TextField
                        label="Adjudication rationale (3rd party)"
                        value={adjNotes}
                        placeholder="Required rationale (min 3 chars)"
                        onChange={(e) => setAdjNotes(e.target.value)}
                      />
                      <TextField
                        label="Final groundedness (0–100%)"
                        value={adjGroundednessPct}
                        onChange={(e) => setAdjGroundednessPct(e.target.value)}
                      />
                      <TextField
                        label="Final relevance (0–100%)"
                        value={adjRelevancePct}
                        onChange={(e) => setAdjRelevancePct(e.target.value)}
                      />
                      <Select
                        label="Final hallucination"
                        value={adjHallucinationFlag ? "true" : "false"}
                        onChange={(e) =>
                          setAdjHallucinationFlag(e.target.value === "true")
                        }
                        options={[
                          { value: "false", label: "No hallucination" },
                          { value: "true", label: "Hallucination" },
                        ]}
                      />
                      <Button
                        type="submit"
                        disabled={!semanticData?.ready_for_adjudication}
                      >
                        Adjudicate (&gt;=2 reviewers)
                      </Button>
                    </form>
                  </div>
                </Panel>
              ) : null}
            </div>
          </Panel>

          <Panel
            title="Catalog Metric Contracts & Limitations"
            subtitle={`Definitions, denominators, and risk-tier schedules for ${catalog.catalog_version}`}
          >
            <Disclosure summary="View metric formulas, denominators, and known measurement limits">
              <pre className="gar-mono">
                {JSON.stringify(
                  {
                    datasets: catalog.datasets,
                    metrics: catalog.metrics,
                    risk_tier_schedules: catalog.risk_tier_schedules,
                  },
                  null,
                  2,
                )}
              </pre>
            </Disclosure>
          </Panel>
        </>
      ) : null}
    </div>
  );
}

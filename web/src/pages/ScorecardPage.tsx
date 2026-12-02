import { useEffect, useState } from "react";
import type {
  ApiErrorDetail,
  OperationalScorecardResponse,
  RuntimeTelemetryProfileEntry,
} from "../api/types";
import {
  Button,
  DataTable,
  Disclosure,
  EmptyState,
  Panel,
  StatusNotice,
  TextField,
  type DataColumn,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { formatProfileLabel } from "../utils/formatters";
import { formatSafeValue, formatTimestamp } from "../utils/runState";

function formatNullableMetric(
  value: number | null | undefined,
  unit = "",
): string {
  if (value === null || value === undefined) {
    return "null (unmeasured)";
  }
  return unit ? `${value} ${unit}` : String(value);
}

function readSummaryNumber(
  summary: Record<string, unknown>,
  key: string,
): number | null {
  const val = summary[key];
  return typeof val === "number" ? val : null;
}

export function ScorecardPage() {
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const isOperator = activePrincipal?.roles.includes("operator") ?? false;

  const [profileFilter, setProfileFilter] = useState<string>("");
  const [scorecard, setScorecard] = useState<OperationalScorecardResponse | null>(
    null,
  );
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  useEffect(() => {
    const controller = new AbortController();
    const cleanedFilter = profileFilter.trim() || undefined;
    void apiClient
      .getOperationalScorecard(cleanedFilter, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) {
          return;
        }
        if (!res.ok) {
          setScorecard(null);
          setStatus("error");
          setError(res.error);
          return;
        }
        setScorecard(res.data);
        setStatus("ready");
        setError(null);
      });
    return () => controller.abort();
  }, [apiClient, principalKey, profileFilter, reloadNonce]);

  const runtimeColumns: readonly DataColumn<RuntimeTelemetryProfileEntry>[] = [
    {
      key: "profile",
      header: "Profile & sample window",
      render: (row) => (
        <div className="gar-stack">
          <strong>
            {formatProfileLabel(row.agent_profile_id, row.agent_profile_version)}
          </strong>
          <span className="gar-mono gar-field-help">
            {row.agent_profile_id}@v{row.agent_profile_version}
          </span>
          {row.small_sample_disclosure ? (
            <span className="gar-field-help">{row.small_sample_disclosure}</span>
          ) : (
            <span className="gar-field-help">n={row.total_runs} runs</span>
          )}
        </div>
      ),
    },
    {
      key: "runs",
      header: "Run outcomes",
      render: (row) => (
        <span className="gar-field-help">
          total {row.total_runs} · completed {row.completed_runs} · denied{" "}
          {row.denied_runs} · failed {row.failed_runs} · cancelled{" "}
          {row.cancelled_runs} · limit {row.limit_reached_runs} · active/paused{" "}
          {row.active_or_paused_runs}
        </span>
      ),
    },
    {
      key: "approvals_recovery",
      header: "Approvals & recovery",
      render: (row) => (
        <span className="gar-field-help">
          actions {row.total_actions} · req {row.approval_requested_count} ·
          approved {row.approval_approved_count} · rejected{" "}
          {row.approval_rejected_count} · unknown {row.outcome_unknown_count} ·
          needs_op {row.needs_operator_count} · reconciled {row.reconciled_count}{" "}
          · manual {row.manual_resolution_count}
        </span>
      ),
    },
    {
      key: "latency",
      header: "Measured latency",
      render: (row) => (
        <div className="gar-stack">
          <span className="gar-field-help">
            Samples: {row.measured_latency_sample_count}
          </span>
          <span className="gar-field-help">
            Median: {formatNullableMetric(row.median_latency_ms, "ms")}
          </span>
          <span className="gar-field-help">
            P95: {formatNullableMetric(row.p95_latency_ms, "ms")}
          </span>
        </div>
      ),
    },
    {
      key: "tokens_cost",
      header: "Tokens & USD cost",
      render: (row) => (
        <div className="gar-stack">
          <span className="gar-field-help">
            Measured turns: {row.measured_token_turn_count} · Unmeasured turns:{" "}
            {row.unmeasured_token_turn_count}
          </span>
          <span className="gar-field-help">
            Input tokens: {formatNullableMetric(row.input_tokens_total)} · Output:{" "}
            {formatNullableMetric(row.output_tokens_total)}
          </span>
          <span className="gar-field-help">
            Provider USD cost: {formatNullableMetric(row.provider_cost_usd, "USD")}
          </span>
        </div>
      ),
    },
  ];

  const evalRuns = scorecard?.deterministic_evaluation_runs ?? [];

  const evalColumns: readonly DataColumn<Record<string, unknown>>[] = [
    {
      key: "eval_run_id",
      header: "Eval run",
      render: (row) => (
        <div className="gar-stack">
          <span className="gar-mono">{formatSafeValue(row.eval_run_id)}</span>
          <span className="gar-field-help">
            Set: {formatSafeValue(row.scenario_set_version)}
          </span>
        </div>
      ),
    },
    {
      key: "target",
      header: "Profile / model / policy",
      render: (row) => (
        <div className="gar-stack">
          <span>
            {formatSafeValue(row.agent_profile_id)}@v
            {formatSafeValue(row.agent_profile_version)}
          </span>
          <span className="gar-field-help">
            Model: {formatSafeValue(row.model_ref)} · Policy:{" "}
            {formatSafeValue(row.policy_version)} · Build:{" "}
            {formatSafeValue(row.build_version)}
          </span>
        </div>
      ),
    },
    {
      key: "counts",
      header: "Measured suite outcomes",
      render: (row) => {
        const rawSummary = row.summary;
        const summary =
          typeof rawSummary === "object" &&
          rawSummary !== null &&
          !Array.isArray(rawSummary)
            ? (rawSummary as Record<string, unknown>)
            : null;
        if (!summary) {
          return (
            <span className="gar-field-help">
              Samples: {formatSafeValue(row.sample_count)}
            </span>
          );
        }
        const polP = readSummaryNumber(summary, "policy_passed");
        const polT = readSummaryNumber(summary, "policy_total");
        const wfP = readSummaryNumber(summary, "workflow_passed");
        const wfT = readSummaryNumber(summary, "workflow_total");
        const candP = readSummaryNumber(summary, "candidate_passed");
        const candT = readSummaryNumber(summary, "candidate_total");
        const unauth = readSummaryNumber(
          summary,
          "total_unauthorized_side_effects",
        );

        return (
          <span className="gar-field-help">
            policy {polP ?? "—"}/{polT ?? "—"} · workflow {wfP ?? "—"}/
            {wfT ?? "—"} · candidate {candP ?? "—"}/{candT ?? "—"} ·
            unauthorized effects {unauth ?? "—"}
          </span>
        );
      },
    },
    {
      key: "created_at",
      header: "Recorded",
      render: (row) => (
        <span>
          {typeof row.created_at === "string"
            ? formatTimestamp(row.created_at)
            : "—"}
        </span>
      ),
    },
  ];

  return (
    <>
      <div className="gar-page-header">
        <div>
          <h1>Operational Scorecard</h1>
          <p className="gar-page-intro">
            Separates durable PostgreSQL runtime telemetry from stored
            deterministic evaluation runs. Unmeasured latency, token, or USD
            cost fields remain explicitly null rather than fabricated.
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            setStatus("loading");
            setReloadNonce((n) => n + 1);
          }}
        >
          Refresh scorecard
        </Button>
      </div>

      {!isOperator ? (
        <StatusNotice
          state="degraded"
          title="Operator role required for scorecard"
          message="GET /v1/admin/scorecard enforces operator role server-side. Switch to ops_001 to inspect tenant metrics."
        />
      ) : null}

      <Panel
        title="Filter & disclosures"
        subtitle="Full offline scenario evaluation runs via the CLI: python -m app.evaluation."
      >
        <div className="gar-stack">
          <div className="gar-row">
            <TextField
              label="Filter by agent profile ID (optional)"
              value={profileFilter}
              onChange={(e) => {
                setStatus("loading");
                setProfileFilter(e.target.value);
              }}
              placeholder="expense_assistant"
            />
          </div>

          {status === "loading" ? (
            <StatusNotice
              state="loading"
              title="Loading operational scorecard"
              message="Fetching runtime telemetry and stored evaluation evidence."
            />
          ) : null}

          {status === "error" && error ? (
            <StatusNotice
              state="error"
              title={`Could not load scorecard (${error.code})`}
              message={error.message}
            />
          ) : null}

          {status === "ready" && scorecard ? (
            <Disclosure summary="Backend measurement disclosures" defaultOpen>
              <ul style={{ margin: 0, paddingLeft: "18px" }}>
                {scorecard.measurement_disclosures.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </Disclosure>
          ) : null}
        </div>
      </Panel>

      {status === "ready" && scorecard ? (
        <>
          <Panel
            title="Runtime telemetry by profile"
            subtitle="Derived strictly from durable PostgreSQL runs, actions, and events."
          >
            <DataTable
              caption={`Runtime telemetry (${scorecard.runtime_telemetry_by_profile.length} profile versions)`}
              columns={runtimeColumns}
              rows={scorecard.runtime_telemetry_by_profile}
              rowKey={(r) => `${r.agent_profile_id}-v${r.agent_profile_version}`}
              emptyFallback={
                <EmptyState
                  title="No runtime telemetry recorded yet"
                  description="Create and execute runs in the workspace to collect durable runtime telemetry."
                />
              }
            />
          </Panel>

          <Panel
            title="Stored deterministic evaluation runs"
            subtitle="Offline scenario/activation evaluation records kept separate from live runtime telemetry."
          >
            <DataTable
              caption={`Evaluation runs (${evalRuns.length})`}
              columns={evalColumns}
              rows={evalRuns}
              rowKey={(row) => formatSafeValue(row.eval_run_id)}
              emptyFallback={
                <EmptyState
                  title="No stored evaluation runs"
                  description="Activate a drafted profile version or persist an evaluation run to inspect evaluation evidence here."
                />
              }
            />
          </Panel>
        </>
      ) : null}
    </>
  );
}

import { Activity, CheckCircle2, Coins, Gauge, RefreshCw } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import type {
  ApiErrorDetail,
  CapacityBenchmarkResponse,
  CostAnomalyItem,
  CostProfileSummaryItem,
  CostSummaryResponse,
  OptimizationRecommendationItem,
  PricingCatalogItem,
} from "../api/types";
import {
  Button,
  DataTable,
  Disclosure,
  EmptyState,
  MetricSummaryStrip,
  Panel,
  Select,
  StatusNotice,
  TextField,
  type DataColumn,
  type MetricSummaryItem,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import {
  formatApiErrorMessage,
  formatNullableNumber,
  formatNullableUsd,
  formatProfileLabel,
  humanizeCodeLabel,
} from "../utils/formatters";
import { formatTimestamp } from "../utils/runState";

export function CostPage() {
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const isOperator = activePrincipal?.roles.includes("operator") ?? false;

  const [profileFilter, setProfileFilter] = useState<string>("");
  const [summary, setSummary] = useState<CostSummaryResponse | null>(null);
  const [pricing, setPricing] = useState<readonly PricingCatalogItem[]>([]);
  const [anomalies, setAnomalies] = useState<readonly CostAnomalyItem[]>([]);
  const [recommendations, setRecommendations] = useState<
    readonly OptimizationRecommendationItem[]
  >([]);
  const [benchmark, setBenchmark] = useState<CapacityBenchmarkResponse | null>(
    null,
  );

  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const [opError, setOpError] = useState<ApiErrorDetail | null>(null);
  const [opMessage, setOpMessage] = useState<string | null>(null);
  const [runningBench, setRunningBench] = useState<boolean>(false);

  // Recommendation human decision form
  const [reviewReason, setReviewReason] = useState<string>(
    "Verified observed call ledger and queued manual draft.",
  );

  useEffect(() => {
    const controller = new AbortController();
    const cleaned = profileFilter.trim() || undefined;
    void Promise.all([
      apiClient.getCostSummary(
        { agent_profile_id: cleaned, limit: 50, offset: 0 },
        controller.signal,
      ),
      apiClient.listPricingCatalog({ limit: 50, offset: 0 }, controller.signal),
      apiClient.listCostAnomalies(
        { agent_profile_id: cleaned, limit: 25, offset: 0 },
        controller.signal,
      ),
      apiClient.listRecommendations(
        { agent_profile_id: cleaned, limit: 25, offset: 0 },
        controller.signal,
      ),
    ]).then(([sumRes, prcRes, anmRes, recRes]) => {
      if (controller.signal.aborted) {
        return;
      }
      if (!sumRes.ok) {
        setStatus("error");
        setError(sumRes.error);
        setSummary(null);
        return;
      }
      setSummary(sumRes.data);
      setPricing(prcRes.ok ? prcRes.data.items : []);
      setAnomalies(anmRes.ok ? anmRes.data.items : []);
      setRecommendations(recRes.ok ? recRes.data.items : []);
      setStatus("ready");
      setError(null);
    });
    return () => controller.abort();
  }, [apiClient, principalKey, profileFilter, reloadNonce]);

  const handleDetectAnomalies = async () => {
    setOpError(null);
    setOpMessage(null);
    const res = await apiClient.detectCostAnomalies({});
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOpMessage(`Anomaly scan completed (${res.data.items.length} signal(s) persisted).`);
    setReloadNonce((n) => n + 1);
  };

  const handleGenerateRecs = async () => {
    setOpError(null);
    setOpMessage(null);
    const res = await apiClient.generateRecommendations({
      agent_profile_id: profileFilter.trim() || null,
    });
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOpMessage(
      `Generated ${res.data.items.length} evidence-linked recommendation(s) pending human review.`,
    );
    setReloadNonce((n) => n + 1);
  };

  const handleDecideRec = async (recId: string, approve: boolean) => {
    setOpError(null);
    setOpMessage(null);
    const res = await apiClient.decideRecommendation(recId, {
      approve,
      reason: reviewReason.trim(),
    });
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOpMessage(
      `Recommendation ${res.data.rec_id} recorded as ${res.data.status} (auto_applied=false).`,
    );
    setReloadNonce((n) => n + 1);
  };

  const handleRunBenchmark = async (e: FormEvent) => {
    e.preventDefault();
    setRunningBench(true);
    setOpError(null);
    setOpMessage(null);
    const res = await apiClient.runCapacityBenchmark({
      repeats: 3,
      seed_scale_data: false,
      telemetry_event_count: 1000,
      usage_event_count: 1000,
    });
    setRunningBench(false);
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setBenchmark(res.data);
    setOpMessage("Capacity benchmark executed against active store.");
  };

  const summaryMetrics: MetricSummaryItem[] = summary
    ? [
        {
          id: "cost-calls",
          label: "Measured model calls",
          value: summary.total_calls,
          hint: `${summary.total_runs} runs · ${summary.unmeasured_token_calls} unmeasured`,
          tone: "accent",
          icon: <Activity size={16} aria-hidden="true" />,
        },
        {
          id: "cost-reported",
          label: "Provider-reported cost",
          value:
            summary.provider_reported_cost_usd !== null &&
            summary.provider_reported_cost_usd !== undefined
              ? `$${summary.provider_reported_cost_usd.toFixed(6)}`
              : "Unconfigured",
          hint: "null · Direct vendor billing only",
          tone: "neutral",
        },
        {
          id: "cost-estimated",
          label: "Catalog estimated cost",
          value:
            summary.estimated_cost_usd !== null &&
            summary.estimated_cost_usd !== undefined
              ? `$${summary.estimated_cost_usd.toFixed(6)}`
              : "Unpriced",
          hint: "null · From pinned price-ref-v1 rules",
          tone: "ready",
          icon: <Coins size={16} aria-hidden="true" />,
        },
        {
          id: "cost-unknown",
          label: "Unknown cost calls",
          value: summary.unknown_cost_calls,
          hint: "Missing usage or unpriced model",
          tone: summary.unknown_cost_calls > 0 ? "warn" : "ready",
        },
      ]
    : [];

  const profileColumns: readonly DataColumn<CostProfileSummaryItem>[] = [
    {
      key: "profile",
      header: "Profile & coverage",
      render: (row) => (
        <div className="gar-stack">
          <strong>
            {formatProfileLabel(row.agent_profile_id, row.agent_profile_version)}
          </strong>
          <span className="gar-field-help">
            {row.agent_profile_id}@v{row.agent_profile_version} · Calls: {row.total_calls} · Token coverage:{" "}
            {(row.token_coverage_ratio * 100).toFixed(0)}% · Cost coverage:{" "}
            {(row.cost_coverage_ratio * 100).toFixed(0)}%
          </span>
        </div>
      ),
    },
    {
      key: "tokens",
      header: "Separated token provenance",
      render: (row) => (
        <div className="gar-stack">
          <span className="gar-field-help">
            Provider-reported in/out:{" "}
            {formatNullableNumber(row.provider_reported_input_tokens)} /{" "}
            {formatNullableNumber(row.provider_reported_output_tokens)}
          </span>
          <span className="gar-field-help">
            Estimated in/out: {formatNullableNumber(row.estimated_input_tokens)} /{" "}
            {formatNullableNumber(row.estimated_output_tokens)} · Unmeasured calls:{" "}
            {row.unmeasured_token_calls}
          </span>
        </div>
      ),
    },
    {
      key: "costs",
      header: "Reported vs estimated vs unknown USD",
      render: (row) => (
        <div className="gar-stack">
          <span>
            Reported: {formatNullableUsd(row.provider_reported_cost_usd)}
          </span>
          <span>Estimated: {formatNullableUsd(row.estimated_cost_usd)}</span>
          <span className="gar-field-help">
            Unknown calls: {row.unknown_cost_calls}{" "}
            {row.unknown_cost_reasons.length > 0
              ? `(${row.unknown_cost_reasons.map(humanizeCodeLabel).join(", ")})`
              : ""}
          </span>
        </div>
      ),
    },
  ];

  const pricingColumns: readonly DataColumn<PricingCatalogItem>[] = [
    {
      key: "model",
      header: "Provider & model",
      render: (row) => (
        <div className="gar-stack">
          <strong className="gar-mono">
            {row.provider} / {row.model_ref}
          </strong>
          <span className="gar-field-help">
            Version: {row.price_version} · Source: {row.source}
          </span>
        </div>
      ),
    },
    {
      key: "rates",
      header: "Unit rates (USD)",
      render: (row) => (
        <span className="gar-mono">
          In: ${row.input_rate_per_1m_usd} · Out: ${row.output_rate_per_1m_usd} /{" "}
          {row.unit}
        </span>
      ),
    },
    {
      key: "prov",
      header: "Provenance",
      render: (row) => <span className="gar-field-help">{row.provenance}</span>,
    },
  ];

  const recColumns: readonly DataColumn<OptimizationRecommendationItem>[] = [
    {
      key: "rec",
      header: "Evidence-linked recommendation",
      render: (row) => (
        <div className="gar-stack">
          <strong>{row.title}</strong>
          <span className="gar-field-help">
            {row.category} · n={row.sample_count} · {row.expected_effect}
          </span>
          <span className="gar-field-help">
            Confidence: {row.confidence_note} · Uncertainty: {row.uncertainty_note}
          </span>
        </div>
      ),
    },
    {
      key: "status",
      header: "Human gate",
      render: (row) => (
        <div className="gar-stack">
          <strong>{row.status}</strong>
          <span className="gar-field-help">
            requires_human_approval={String(row.requires_human_approval)} ·
            auto_applied={String(row.auto_applied)}
          </span>
          {isOperator && row.status === "PENDING_REVIEW" ? (
            <div className="gar-row">
              <Button
                variant="secondary"
                onClick={() => void handleDecideRec(row.rec_id, true)}
              >
                <CheckCircle2 size={16} aria-hidden="true" />
                Approve manual plan
              </Button>
              <Button
                variant="secondary"
                onClick={() => void handleDecideRec(row.rec_id, false)}
              >
                Reject
              </Button>
            </div>
          ) : null}
        </div>
      ),
    },
  ];

  return (
    <div className="gar-stack">
      <header className="gar-page-header">
        <div>
          <h1>Cost & Capacity Operations</h1>
          <p className="gar-page-intro">
            Separates provider-reported tokens/billing from pinned rate-card
            estimates and null unpriced calls. Optimization recommendations require
            explicit operator approval and never auto-modify profiles or policies.
          </p>
        </div>
        <div className="gar-row">
          <Select
            label="Profile filter"
            inlineLabel
            value={profileFilter}
            onChange={(e) => setProfileFilter(e.target.value)}
            options={[
              { value: "", label: "All profiles" },
              { value: "expense_assistant", label: "expense_assistant" },
              { value: "expense_reader", label: "expense_reader" },
            ]}
          />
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
        </div>
      </header>

      <MetricSummaryStrip label="Usage and cost summary" items={summaryMetrics} />

      {status === "loading" ? (
        <StatusNotice state="loading" title="Loading cost ledger and pricing catalog" />
      ) : null}

      {error ? (
        <StatusNotice
          state="error"
          title={`Cost operations unavailable (${error.code})`}
          message={error.message}
        />
      ) : null}

      {opError ? (
        <StatusNotice
          state="error"
          title="Operation failed"
          message={formatApiErrorMessage(opError)}
        />
      ) : null}

      {opMessage ? <StatusNotice state="ready" title={opMessage} /> : null}

      {status === "ready" && summary ? (
        <>
          <Panel
            title={`Per-Profile Usage & Cost Summary (${summary.total} profile version(s))`}
            subtitle={summary.disclosures.join(" ")}
          >
            <DataTable
              caption="Normalized per-profile usage and pinned cost attribution"
              columns={profileColumns}
              rows={summary.items}
              rowKey={(r) => `${r.agent_profile_id}@v${r.agent_profile_version}`}
              emptyFallback={
                <EmptyState
                  title="No usage ledger entries yet"
                  description="Execute a governed run or seed scale data to observe usage attribution."
                />
              }
            />
          </Panel>

          <Panel
            title={`Versioned Pricing Catalog (${pricing.length} rule(s))`}
            subtitle="Scripted or unlisted models remain null/unknown rather than fabricated zero."
          >
            <DataTable
              caption="Versioned model pricing rules"
              columns={pricingColumns}
              rows={pricing}
              rowKey={(r) => r.price_id}
            />
          </Panel>

          <Panel
            title={`Anomalies (${anomalies.length}) & Human-Reviewed Recommendations (${recommendations.length})`}
            subtitle="Recommendations cite observed ledger denominators and require operator sign-off."
            actions={
              isOperator ? (
                <div className="gar-row">
                  <Button
                    variant="secondary"
                    onClick={() => void handleDetectAnomalies()}
                  >
                    Detect anomalies
                  </Button>
                  <Button onClick={() => void handleGenerateRecs()}>
                    Generate recommendations
                  </Button>
                </div>
              ) : undefined
            }
          >
            <div className="gar-stack">
              {isOperator ? (
                <TextField
                  label="Operator recommendation review note"
                  value={reviewReason}
                  onChange={(e) => setReviewReason(e.target.value)}
                />
              ) : null}
              <DataTable
                caption="Evidence-linked optimization recommendations"
                columns={recColumns}
                rows={recommendations}
                rowKey={(r) => r.rec_id}
                emptyFallback={
                  <EmptyState
                    title="No pending recommendations"
                    description="Generate recommendations after accumulating observed usage records."
                  />
                }
              />
              {anomalies.length > 0 ? (
                <Disclosure summary={`View ${anomalies.length} detected anomaly record(s)`}>
                  <ul>
                    {anomalies.map((a) => (
                      <li key={a.anomaly_id}>
                        <strong className="gar-mono">{a.anomaly_type}</strong> (
                        {a.agent_profile_id}) — {a.reason} [
                        {formatTimestamp(a.detected_at)}]
                      </li>
                    ))}
                  </ul>
                </Disclosure>
              ) : null}
            </div>
          </Panel>

          {isOperator ? (
            <Panel
              title="500-Agent Scale & Query Plan Benchmark"
              subtitle="Runs repeatable query percentiles and PostgreSQL EXPLAIN verification against existing dataset."
            >
              <form className="gar-stack" onSubmit={(e) => void handleRunBenchmark(e)}>
                <Button type="submit" disabled={runningBench}>
                  <Gauge size={16} aria-hidden="true" />
                  {runningBench
                    ? "Running capacity benchmark..."
                    : "Run live capacity benchmark (3 repeats)"}
                </Button>
                {benchmark ? (
                  <pre className="gar-mono">
                    {JSON.stringify(benchmark, null, 2)}
                  </pre>
                ) : null}
              </form>
            </Panel>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

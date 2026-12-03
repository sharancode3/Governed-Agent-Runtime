import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Coins,
  Layers,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type {
  ApiErrorDetail,
  CostSummaryResponse,
  EvalRunListResponse,
  IncidentListResponse,
  InventorySummaryResponse,
  ReadinessResponse,
  RunListResponse,
  TelemetrySummaryResponse,
  BreakersResponse,
} from "../api/types";
import {
  Button,
  Disclosure,
  MetricSummaryStrip,
  Panel,
  Select,
  StatusNotice,
  type MetricSummaryItem,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import {
  formatNullableUsd,
  formatProfileLabel,
  humanizeCodeLabel,
  incidentStateTone,
} from "../utils/formatters";
import { formatSafeValue, formatTimestamp } from "../utils/runState";

type AudienceLens = "executive" | "risk" | "platform" | "developer";

const LENS_OPTIONS: readonly { value: AudienceLens; label: string }[] = [
  { value: "executive", label: "Executive Overview" },
  { value: "risk", label: "Risk & Compliance" },
  { value: "platform", label: "Platform Owner & SRE" },
  { value: "developer", label: "Developer & Requester" },
];

export function CommandCenterOverviewPage() {
  const { activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  return <CommandCenterOverviewContent key={principalKey} />;
}

function CommandCenterOverviewContent() {
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const roles = activePrincipal?.roles ?? [];
  const isOperator = roles.includes("operator");
  const isPrivilegedReader = roles.includes("operator") || roles.includes("approver");

  const defaultLens: AudienceLens = isOperator
    ? "platform"
    : roles.includes("approver")
      ? "risk"
      : "developer";

  const [lens, setLens] = useState<AudienceLens>(defaultLens);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [runsResp, setRunsResp] = useState<RunListResponse | null>(null);
  const [inventorySummary, setInventorySummary] =
    useState<InventorySummaryResponse | null>(null);
  const [telemetrySummary, setTelemetrySummary] =
    useState<TelemetrySummaryResponse | null>(null);
  const [evalRuns, setEvalRuns] = useState<EvalRunListResponse | null>(null);
  const [incidents, setIncidents] = useState<IncidentListResponse | null>(null);
  const [breakers, setBreakers] = useState<BreakersResponse | null>(null);
  const [costSummary, setCostSummary] = useState<CostSummaryResponse | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [topError, setTopError] = useState<ApiErrorDetail | null>(null);
  const [scopeWarnings, setScopeWarnings] = useState<string[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      apiClient.getHealthReady(controller.signal),
      apiClient.listRuns({ limit: 5, offset: 0 }, controller.signal),
      isPrivilegedReader
        ? apiClient.getInventorySummary(controller.signal)
        : Promise.resolve(null),
      isPrivilegedReader
        ? apiClient.getTelemetrySummary(undefined, controller.signal)
        : Promise.resolve(null),
      isPrivilegedReader
        ? apiClient.listEvaluationRuns(5, controller.signal)
        : Promise.resolve(null),
      isPrivilegedReader
        ? apiClient.listIncidents({ limit: 10, offset: 0 }, controller.signal)
        : Promise.resolve(null),
      isPrivilegedReader
        ? apiClient.listBreakers(controller.signal)
        : Promise.resolve(null),
      isPrivilegedReader
        ? apiClient.getCostSummary({ limit: 20, offset: 0 }, controller.signal)
        : Promise.resolve(null),
    ]).then(
      ([
        readyRes,
        runsRes,
        invRes,
        telRes,
        evalRes,
        incRes,
        brkRes,
        costRes,
      ]) => {
        if (controller.signal.aborted) {
          return;
        }
        if (readyRes.ok) {
          setReadiness(readyRes.data);
        } else {
          setReadiness(null);
        }

        if (runsRes.ok) {
          setRunsResp(runsRes.data);
          setTopError(null);
        } else {
          setRunsResp(null);
          setTopError(runsRes.error);
        }

        const warnings: string[] = [];
        if (invRes) {
          if (invRes.ok) setInventorySummary(invRes.data);
          else warnings.push(`Inventory summary (${invRes.error.code})`);
        } else {
          setInventorySummary(null);
        }

        if (telRes) {
          if (telRes.ok) setTelemetrySummary(telRes.data);
          else warnings.push(`Telemetry summary (${telRes.error.code})`);
        } else {
          setTelemetrySummary(null);
        }

        if (evalRes) {
          if (evalRes.ok) setEvalRuns(evalRes.data);
          else warnings.push(`Evaluation runs (${evalRes.error.code})`);
        } else {
          setEvalRuns(null);
        }

        if (incRes) {
          if (incRes.ok) setIncidents(incRes.data);
          else warnings.push(`Incidents (${incRes.error.code})`);
        } else {
          setIncidents(null);
        }

        if (brkRes) {
          if (brkRes.ok) setBreakers(brkRes.data);
          else warnings.push(`Breakers (${brkRes.error.code})`);
        } else {
          setBreakers(null);
        }

        if (costRes) {
          if (costRes.ok) setCostSummary(costRes.data);
          else warnings.push(`Cost summary (${costRes.error.code})`);
        } else {
          setCostSummary(null);
        }

        setScopeWarnings(warnings);
        setLoading(false);
      },
    );

    return () => controller.abort();
  }, [apiClient, principalKey, isPrivilegedReader, reloadNonce]);

  const openIncidents =
    incidents?.incidents.filter((i) => i.state !== "RESOLVED").length ?? 0;
  const openBreakers =
    breakers?.breakers.filter((b) => b.state !== "CLOSED").length ?? 0;

  const summaryItems: MetricSummaryItem[] = [];
  if (readiness) {
    summaryItems.push({
      id: "readiness",
      label: "Control plane readiness",
      value: readiness.status.toUpperCase(),
      hint: `Postgres: ${readiness.dependencies.postgres} · OPA: ${readiness.dependencies.opa}`,
      tone: readiness.status === "ready" ? "ready" : "error",
      icon: <ShieldCheck size={16} aria-hidden="true" />,
    });
  }
  if (runsResp) {
    summaryItems.push({
      id: "runs-total",
      label: "Scoped runs",
      value: runsResp.total,
      hint: `Tenant ${activePrincipal?.tenantId ?? "demo"}`,
      tone: "accent",
      icon: <Activity size={16} aria-hidden="true" />,
    });
  }
  if (inventorySummary) {
    summaryItems.push({
      id: "fleet-total",
      label: "Synthetic fleet catalog",
      value: inventorySummary.total_assets,
      hint: `${inventorySummary.onboarded_executable_count} onboarded · ${inventorySummary.missing_evidence_count} unverified`,
      tone: "neutral",
      icon: <Layers size={16} aria-hidden="true" />,
    });
  }
  if (incidents) {
    summaryItems.push({
      id: "incidents-open",
      label: "Open incidents",
      value: openIncidents,
      hint: `${incidents.total} total · ${openBreakers} non-CLOSED breaker(s)`,
      tone: openIncidents > 0 || openBreakers > 0 ? "error" : "ready",
      icon: <ShieldAlert size={16} aria-hidden="true" />,
    });
  }
  if (costSummary) {
    summaryItems.push({
      id: "cost-status",
      label: "Measured cost (est.)",
      value:
        costSummary.estimated_cost_usd !== null &&
        costSummary.estimated_cost_usd !== undefined
          ? `$${costSummary.estimated_cost_usd.toFixed(5)}`
          : "null (unpriced)",
      hint: `${costSummary.total_calls} calls · ${costSummary.unknown_cost_calls} UNKNOWN`,
      tone: costSummary.unknown_cost_calls > 0 ? "warn" : "ready",
      icon: <Coins size={16} aria-hidden="true" />,
    });
  }

  return (
    <div className="gar-stack">
      <header className="gar-page-header">
        <div>
          <h1>Command-Center Overview</h1>
          <p className="gar-page-intro">
            Server-backed governance posture across inventory, evaluations,
            incidents, circuit breakers, and cost controls. Audience lenses filter
            presentation only; server RBAC enforces every query.
          </p>
        </div>
        <div className="gar-row">
          <Select
            label="Audience lens"
            inlineLabel
            value={lens}
            onChange={(e) => setLens(e.target.value as AudienceLens)}
            options={LENS_OPTIONS}
          />
          <Button
            variant="secondary"
            onClick={() => {
              setLoading(true);
              setReloadNonce((n) => n + 1);
            }}
          >
            <RefreshCw size={16} aria-hidden="true" />
            Refresh
          </Button>
        </div>
      </header>

      {loading ? (
        <StatusNotice
          state="loading"
          title="Loading command-center posture"
          message="Querying FastAPI health, runs, inventory, telemetry, evaluation, resilience, and cost summaries."
        />
      ) : null}

      {topError ? (
        <StatusNotice
          state="error"
          title={`Backend error (${topError.code})`}
          message={topError.message}
        />
      ) : null}

      {!isPrivilegedReader ? (
        <StatusNotice
          state="empty"
          title="Requester scope active (server-enforced RBAC)"
          message="Fleet-wide inventory, telemetry summaries, incident controls, and cost ledgers require approver or operator authorization on the backend. Showing requester-scoped runs and health only."
        />
      ) : null}

      {scopeWarnings.length > 0 ? (
        <StatusNotice
          state="degraded"
          title="Partial command-center visibility"
          message={`Some panels did not return data: ${scopeWarnings.join("; ")}.`}
        />
      ) : null}

      {telemetrySummary && telemetrySummary.exporter_health.status !== "healthy" ? (
        <StatusNotice
          state="degraded"
          title="Telemetry exporter degraded (bounded buffering active)"
          message={`Buffered records: ${telemetrySummary.exporter_health.buffered_count}, dropped: ${telemetrySummary.exporter_health.dropped_count}. Policy enforcement remains fail-closed.`}
        />
      ) : null}

      <MetricSummaryStrip label="Command-center key counters" items={summaryItems} />

      <div className="gar-grid">
        {lens === "executive" || lens === "risk" ? (
          <Panel
            title="Synthetic Fleet & Risk Distribution"
            subtitle="Deterministic 3-tier classification separating OBSERVED_ONLY records from ONBOARDED runtime profiles."
            actions={
              <Link className="gar-btn gar-btn-secondary" to="/inventory">
                <Layers size={16} aria-hidden="true" />
                Open fleet catalog
              </Link>
            }
          >
            {inventorySummary ? (
              <div className="gar-stack">
                <dl className="gar-kv-list">
                  <div className="gar-kv-row">
                    <dt>Total synthetic assets</dt>
                    <dd>{inventorySummary.total_assets}</dd>
                  </div>
                  <div className="gar-kv-row">
                    <dt>Onboarded GAR profiles</dt>
                    <dd>{inventorySummary.onboarded_executable_count}</dd>
                  </div>
                  <div className="gar-kv-row">
                    <dt>Missing evidence (conservative tier)</dt>
                    <dd>{inventorySummary.missing_evidence_count}</dd>
                  </div>
                  <div className="gar-kv-row">
                    <dt>Manual review required</dt>
                    <dd>{inventorySummary.requires_manual_review_count}</dd>
                  </div>
                  <div className="gar-kv-row">
                    <dt>Risk tier counts</dt>
                    <dd className="gar-mono">
                      {JSON.stringify(inventorySummary.by_risk_tier)}
                    </dd>
                  </div>
                </dl>
              </div>
            ) : (
              <StatusNotice
                state="empty"
                title="Fleet inventory restricted"
                message="Sign in as approver or operator to inspect the 500-agent synthetic inventory summary."
              />
            )}
          </Panel>
        ) : null}

        {lens === "risk" || lens === "platform" || lens === "executive" ? (
          <Panel
            title="Offline Evaluations & Assessment Assurance"
            subtitle="Deterministic scenario regression runs separated from sampled online checks."
            actions={
              <Link className="gar-btn gar-btn-secondary" to="/evaluation">
                <CheckCircle2 size={16} aria-hidden="true" />
                Open evaluation hub
              </Link>
            }
          >
            {evalRuns && evalRuns.runs.length > 0 ? (
              <div className="gar-stack">
                {evalRuns.runs.slice(0, 3).map((run) => (
                  <div key={run.eval_run_id} className="gar-subcard">
                    <div className="gar-row">
                      <strong className="gar-mono">{run.eval_run_id}</strong>
                      <span className="gar-field-help">
                        {run.agent_profile_id}@v{run.agent_profile_version} ·{" "}
                        {run.scenario_set_version}
                      </span>
                    </div>
                    <span className="gar-field-help">
                      Model: {formatSafeValue(run.model_ref)} · Policy:{" "}
                      {formatSafeValue(run.policy_version)} · Recorded:{" "}
                      {formatTimestamp(run.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <StatusNotice
                state="empty"
                title="No persisted offline evaluation runs in scope"
                message="Run offline scenarios from /evaluation to populate baseline comparisons."
              />
            )}
          </Panel>
        ) : null}

        {lens === "platform" || lens === "executive" || lens === "risk" ? (
          <Panel
            title="Incidents & Dependency Breakers"
            subtitle="Active incidents and named dependency circuit breakers (Closed, Open, Half-open)."
            actions={
              <Link className="gar-btn gar-btn-secondary" to="/incidents">
                <AlertTriangle size={16} aria-hidden="true" />
                Manage incidents
              </Link>
            }
          >
            {incidents ? (
              <div className="gar-stack">
                {incidents.incidents.length === 0 ? (
                  <StatusNotice
                    state="ready"
                    title="Zero active incidents recorded"
                    message="Run a detection sweep on /incidents to evaluate current telemetry and OUTCOME_UNKNOWN actions."
                  />
                ) : (
                  incidents.incidents.slice(0, 4).map((inc) => (
                    <div key={inc.incident_id} className="gar-subcard">
                      <div className="gar-row">
                        <Link
                          className="gar-mono"
                          to={`/incidents/${inc.incident_id}`}
                        >
                          {inc.incident_id}
                        </Link>
                        <StatusNotice
                          state={incidentStateTone(inc.state)}
                          title={`${inc.state} (${inc.severity})`}
                          message={`${inc.title} · signals=${inc.signal_count}`}
                        />
                      </div>
                    </div>
                  ))
                )}
              </div>
            ) : (
              <StatusNotice
                state="empty"
                title="Incidents restricted"
                message="Sign in as approver or operator to inspect operational incidents."
              />
            )}
          </Panel>
        ) : null}

        {lens === "platform" || lens === "executive" ? (
          <Panel
            title="Usage & Cost Disclosure"
            subtitle="Provider-reported usage separated from versioned catalog estimates and unpriced calls."
            actions={
              <Link className="gar-btn gar-btn-secondary" to="/operations/cost">
                <Coins size={16} aria-hidden="true" />
                Open cost operations
              </Link>
            }
          >
            {costSummary ? (
              <div className="gar-stack">
                <dl className="gar-kv-list">
                  <div className="gar-kv-row">
                    <dt>Total observed calls / runs</dt>
                    <dd>
                      {costSummary.total_calls} calls / {costSummary.total_runs} runs
                    </dd>
                  </div>
                  <div className="gar-kv-row">
                    <dt>Provider-reported USD cost</dt>
                    <dd>{formatNullableUsd(costSummary.provider_reported_cost_usd)}</dd>
                  </div>
                  <div className="gar-kv-row">
                    <dt>Estimated USD cost (rate card)</dt>
                    <dd>{formatNullableUsd(costSummary.estimated_cost_usd)}</dd>
                  </div>
                  <div className="gar-kv-row">
                    <dt>Unpriced / unknown calls</dt>
                    <dd>{costSummary.unknown_cost_calls}</dd>
                  </div>
                </dl>
              </div>
            ) : (
              <StatusNotice
                state="empty"
                title="Cost summary restricted"
                message="Sign in as approver or operator to inspect normalized token and cost aggregates."
              />
            )}
          </Panel>
        ) : null}

        {lens === "developer" || lens === "platform" ? (
          <Panel
            title="Recent Governed Runs & Onboarding"
            subtitle="Recent run executions pinned to immutable agent registry versions."
            actions={
              <Link className="gar-btn gar-btn-secondary" to="/runs">
                <Bot size={16} aria-hidden="true" />
                Open runs workspace
              </Link>
            }
          >
            {runsResp && runsResp.runs.length > 0 ? (
              <div className="gar-stack">
                {runsResp.runs.map((r) => (
                  <div key={r.run_id} className="gar-subcard">
                    <div className="gar-row">
                      <Link className="gar-mono" to={`/runs/${r.run_id}`}>
                        {r.run_id}
                      </Link>
                      <span>
                        <strong>{humanizeCodeLabel(r.state)}</strong> ·{" "}
                        {formatProfileLabel(
                          r.agent_profile_id,
                          r.agent_profile_version,
                        )}
                      </span>
                    </div>
                    <span className="gar-field-help">{r.task_summary}</span>
                  </div>
                ))}
              </div>
            ) : (
              <StatusNotice
                state="empty"
                title="No recent runs"
                message="Submit a governed task from /runs to observe live policy, approval, and trace events."
              />
            )}
          </Panel>
        ) : null}
      </div>

      <Disclosure summary="Command-center provenance and prototype limits">
        <p>
          All metrics on this overview reflect live FastAPI responses only. The
          500-agent catalog is a synthetic seeded inventory distinguishing
          non-executable observed-only assets from onboarded GAR profiles. Unknown
          pricing and unmeasured telemetry remain null and never fabricate zeroes
          or SLA percentages.
        </p>
      </Disclosure>
    </div>
  );
}

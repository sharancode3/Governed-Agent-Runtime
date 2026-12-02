import { AlertTriangle, RefreshCw, Zap } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type {
  ApiErrorDetail,
  DependencyBreakerItem,
  IncidentSummaryItem,
  RegionalOutageResponse,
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
import {
  breakerStateTone,
  formatApiErrorMessage,
  humanizeCodeLabel,
  incidentStateTone,
} from "../utils/formatters";
import { formatTimestamp } from "../utils/runState";

export function IncidentsPage() {
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const isOperator = activePrincipal?.roles.includes("operator") ?? false;

  const [stateFilter, setStateFilter] = useState<string>("");
  const [incidents, setIncidents] = useState<readonly IncidentSummaryItem[]>([]);
  const [breakers, setBreakers] = useState<readonly DependencyBreakerItem[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const [opMessage, setOpMessage] = useState<string | null>(null);
  const [opError, setOpError] = useState<ApiErrorDetail | null>(null);

  // Synthetic regional outage verifier state
  const [outageTier, setOutageTier] = useState<string>("HIGH_CRITICAL");
  const [outageModel, setOutageModel] = useState<string>("gemini-2.5-pro");
  const [outageResult, setOutageResult] =
    useState<RegionalOutageResponse | null>(null);

  // Manual incident report state
  const [newTitle, setNewTitle] = useState<string>("");
  const [newRationale, setNewRationale] = useState<string>("");

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      apiClient.listIncidents(
        { state: stateFilter || undefined, limit: 50, offset: 0 },
        controller.signal,
      ),
      apiClient.listBreakers(controller.signal),
    ]).then(([incRes, brkRes]) => {
      if (controller.signal.aborted) {
        return;
      }
      if (!incRes.ok) {
        setStatus("error");
        setError(incRes.error);
        setIncidents([]);
        setBreakers([]);
        return;
      }
      setIncidents(incRes.data.incidents);
      setBreakers(brkRes.ok ? brkRes.data.breakers : []);
      setStatus("ready");
      setError(null);
    });
    return () => controller.abort();
  }, [apiClient, principalKey, stateFilter, reloadNonce]);

  const handleDetectionSweep = async () => {
    setOpMessage(null);
    setOpError(null);
    const res = await apiClient.detectIncidents({ window_minutes: 60 });
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOpMessage(
      `Detection sweep complete (${res.data.rule_version}): created ${res.data.created_count}, deduplicated ${res.data.deduplicated_count}.`,
    );
    setReloadNonce((n) => n + 1);
  };

  const handleBreakerControl = async (depName: string, action: string) => {
    setOpMessage(null);
    setOpError(null);
    const res = await apiClient.controlBreaker(depName, {
      action,
      reason: `Operator ${action} via Incidents & Resilience workspace.`,
    });
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOpMessage(
      `Breaker '${res.data.dependency_name}' is now ${res.data.state}.`,
    );
    setReloadNonce((n) => n + 1);
  };

  const handleSimulateOutage = async (active: boolean) => {
    setOpMessage(null);
    setOpError(null);
    const res = await apiClient.simulateRegionalOutage({
      outage_active: active,
      primary_model_ref: outageModel,
      risk_tier: outageTier,
      approved_downgrade: false,
      reason: active
        ? "Operator verified synthetic region_primary outage behavior."
        : "Operator cleared synthetic region_primary outage.",
    });
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOutageResult(res.data);
    setReloadNonce((n) => n + 1);
  };

  const handleCreateManualIncident = async (e: FormEvent) => {
    e.preventDefault();
    setOpMessage(null);
    setOpError(null);
    const res = await apiClient.createIncident({
      trigger_type: "MANUAL_OPERATOR",
      title: newTitle.trim(),
      severity: "HIGH",
      severity_rationale: newRationale.trim(),
      dedup_key: `manual:${newTitle.trim().toLowerCase().slice(0, 32)}`,
      evidence_refs: ["ui:operator_report"],
    });
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setNewTitle("");
    setNewRationale("");
    setOpMessage(
      `${res.data.created ? "Opened" : "Correlated"} incident ${res.data.incident.incident_id}.`,
    );
    setReloadNonce((n) => n + 1);
  };

  const incidentColumns: readonly DataColumn<IncidentSummaryItem>[] = [
    {
      key: "incident",
      header: "Incident",
      render: (row) => (
        <div className="gar-stack">
          <Link className="gar-mono" to={`/incidents/${row.incident_id}`}>
            {row.incident_id}
          </Link>
          <strong>{row.title}</strong>
          <span className="gar-field-help">
            Trigger: {row.trigger_type} · Signals: {row.signal_count}
          </span>
        </div>
      ),
    },
    {
      key: "status",
      header: "Lifecycle & severity",
      render: (row) => (
        <StatusNotice
          state={incidentStateTone(row.state)}
          title={`${humanizeCodeLabel(row.state)} (${humanizeCodeLabel(row.severity)})`}
          message={row.severity_rationale}
        />
      ),
    },
    {
      key: "scope",
      header: "Affected scope & last seen",
      render: (row) => (
        <div className="gar-stack">
          <span className="gar-field-help">
            Profiles: {row.affected_profile_ids.join(", ") || "none"} · Actions:{" "}
            {row.affected_action_ids.length}
          </span>
          <span className="gar-field-help">
            Last seen: {formatTimestamp(row.last_seen_at)}
          </span>
        </div>
      ),
    },
  ];

  const breakerColumns: readonly DataColumn<DependencyBreakerItem>[] = [
    {
      key: "dep",
      header: "Named dependency",
      render: (row) => (
        <div className="gar-stack">
          <strong className="gar-mono">{row.dependency_name}</strong>
          <span className="gar-field-help">
            Failures: {row.failure_count} / {row.failure_threshold} · Cooldown:{" "}
            {row.cooldown_seconds}s
          </span>
        </div>
      ),
    },
    {
      key: "state",
      header: "Breaker state",
      render: (row) => (
        <StatusNotice
          state={breakerStateTone(row.state)}
          title={humanizeCodeLabel(row.state)}
          message={
            row.paused_by_operator
              ? `Paused: ${row.paused_reason ?? "operator hold"}`
              : `Last failure: ${row.last_failure_code ? humanizeCodeLabel(row.last_failure_code) : "none"}`
          }
        />
      ),
    },
    {
      key: "controls",
      header: "Operator control",
      render: (row) =>
        isOperator ? (
          <div className="gar-row">
            <Button
              variant="secondary"
              onClick={() => void handleBreakerControl(row.dependency_name, "TRIP")}
            >
              Trip
            </Button>
            <Button
              variant="secondary"
              onClick={() => void handleBreakerControl(row.dependency_name, "RESET")}
            >
              Reset
            </Button>
          </div>
        ) : (
          <span className="gar-field-help">Operator role required</span>
        ),
    },
  ];

  return (
    <div className="gar-stack">
      <header className="gar-page-header">
        <div>
          <h1>Incidents & Resilience Operations</h1>
          <p className="gar-page-intro">
            Audited incident lifecycle (Detected → Triaged → Contained →
            Resolved), dependency circuit breakers, and risk-tier-aware synthetic
            regional fallback. Breakers fail closed and never skip OPA checks.
          </p>
        </div>
        <div className="gar-row">
          <Select
            label="Incident state"
            inlineLabel
            value={stateFilter}
            onChange={(e) => setStateFilter(e.target.value)}
            options={[
              { value: "", label: "All states" },
              { value: "DETECTED", label: "DETECTED" },
              { value: "TRIAGED", label: "TRIAGED" },
              { value: "CONTAINED", label: "CONTAINED" },
              { value: "RESOLVED", label: "RESOLVED" },
            ]}
          />
          {isOperator ? (
            <Button onClick={() => void handleDetectionSweep()}>
              <Zap size={16} aria-hidden="true" />
              Run detection sweep
            </Button>
          ) : null}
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

      {status === "loading" ? (
        <StatusNotice state="loading" title="Loading incidents and breakers" />
      ) : null}

      {error ? (
        <StatusNotice
          state="error"
          title={`Unable to load resilience view (${error.code})`}
          message={error.message}
        />
      ) : null}

      {opError ? (
        <StatusNotice
          state="error"
          title="Operation rejected"
          message={formatApiErrorMessage(opError)}
        />
      ) : null}

      {opMessage ? <StatusNotice state="ready" title={opMessage} /> : null}

      {status === "ready" ? (
        <>
          <Panel
            title={`Operational Incident Queue (${incidents.length})`}
            subtitle="Open an incident ID for timeline evidence, dry-run containment preview, and resolution."
          >
            <DataTable
              caption="Correlated operational incidents"
              columns={incidentColumns}
              rows={incidents}
              rowKey={(r) => r.incident_id}
              emptyFallback={
                <EmptyState
                  title="No incidents in selected state"
                  description="Run a detection sweep or adjust filters."
                />
              }
            />
          </Panel>

          <Panel
            title={`Named Dependency Circuit Breakers (${breakers.length})`}
            subtitle="Circuit breakers isolate failing dependencies without waiving capability or OPA policy gates."
          >
            <DataTable
              caption="Dependency circuit breaker statuses"
              columns={breakerColumns}
              rows={breakers}
              rowKey={(r) => r.dependency_name}
            />
          </Panel>

          {isOperator ? (
            <div className="gar-grid">
              <Panel
                title="Synthetic Regional Outage & Tier Fallback Check"
                subtitle="Verifies HIGH_CRITICAL safe stop vs MEDIUM secondary-region fallback."
              >
                <div className="gar-stack">
                  <div className="gar-filter-grid">
                    <Select
                      label="Simulated risk tier"
                      value={outageTier}
                      onChange={(e) => setOutageTier(e.target.value)}
                      options={[
                        { value: "HIGH_CRITICAL", label: "HIGH_CRITICAL" },
                        { value: "MEDIUM", label: "MEDIUM" },
                        { value: "LOW", label: "LOW" },
                      ]}
                    />
                    <Select
                      label="Primary model ref"
                      value={outageModel}
                      onChange={(e) => setOutageModel(e.target.value)}
                      options={[
                        { value: "gemini-2.5-pro", label: "gemini-2.5-pro" },
                        { value: "gemini-2.5-flash", label: "gemini-2.5-flash" },
                      ]}
                    />
                  </div>
                  <div className="gar-row">
                    <Button
                      variant="danger"
                      onClick={() => void handleSimulateOutage(true)}
                    >
                      <AlertTriangle size={16} aria-hidden="true" />
                      Simulate region_primary outage
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => void handleSimulateOutage(false)}
                    >
                      Restore region_primary
                    </Button>
                  </div>
                  {outageResult ? (
                    <StatusNotice
                      state={outageResult.requires_human_takeover ? "error" : "stale"}
                      title={`Route: ${outageResult.selected_route} (${outageResult.degrade_mode})`}
                      message={`${outageResult.reason} Fallback model: ${outageResult.selected_model_ref ?? "none (safe stop)"}.`}
                    />
                  ) : null}
                </div>
              </Panel>

              <Panel title="Report Manual Operator Incident">
                <Disclosure summary="Open manual incident submission form">
                  <form
                    className="gar-stack"
                    onSubmit={(e) => void handleCreateManualIncident(e)}
                  >
                    <TextField
                      label="Incident title"
                      value={newTitle}
                      onChange={(e) => setNewTitle(e.target.value)}
                      required
                    />
                    <TextField
                      label="Severity rationale"
                      value={newRationale}
                      onChange={(e) => setNewRationale(e.target.value)}
                      required
                    />
                    <Button type="submit">Submit incident</Button>
                  </form>
                </Disclosure>
              </Panel>
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

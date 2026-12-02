import { ArrowLeft, CheckCircle2, Eye, ShieldAlert } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import type { ApiErrorDetail, IncidentDetailResponse } from "../api/types";
import {
  Button,
  Panel,
  Select,
  StatusNotice,
  TextField,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { formatApiErrorMessage, incidentStateTone } from "../utils/formatters";
import { formatTimestamp } from "../utils/runState";

export function IncidentDetailPage() {
  const { incidentId = "" } = useParams();
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const isOperator = activePrincipal?.roles.includes("operator") ?? false;

  const [detail, setDetail] = useState<IncidentDetailResponse | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const [opError, setOpError] = useState<ApiErrorDetail | null>(null);
  const [opMessage, setOpMessage] = useState<string | null>(null);

  // Containment form
  const [containAction, setContainAction] = useState<string>("SUSPEND_PROFILE");
  const [containTarget, setContainTarget] = useState<string>("expense_assistant");
  const [containReason, setContainReason] = useState<string>(
    "Contain suspected anomaly pending operator review.",
  );
  const [dryRunPreview, setDryRunPreview] = useState<Record<string, unknown> | null>(
    null,
  );

  // Resolution form
  const [resolutionSummary, setResolutionSummary] = useState<string>(
    "Verified dependencies healthy and actions reconciled.",
  );
  const [closureReason, setClosureReason] = useState<string>(
    "Confirmed state convergence with recorded audit evidence.",
  );

  useEffect(() => {
    const controller = new AbortController();
    void apiClient.getIncidentDetail(incidentId, controller.signal).then((res) => {
      if (controller.signal.aborted) {
        return;
      }
      if (!res.ok) {
        setDetail(null);
        setStatus("error");
        setError(res.error);
        return;
      }
      setDetail(res.data);
      const firstProfile = res.data.incident.affected_profile_ids[0];
      if (firstProfile) {
        setContainTarget(firstProfile);
      }
      setStatus("ready");
      setError(null);
    });
    return () => controller.abort();
  }, [apiClient, incidentId, principalKey, reloadNonce]);

  const handleTriage = async () => {
    setOpError(null);
    setOpMessage(null);
    const res = await apiClient.triageIncident(incidentId, {
      owner_id: activePrincipal?.principalId ?? "ops_001",
      reason: "Operator acknowledged and triaged incident.",
    });
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOpMessage(`Incident transitioned to ${res.data.state}.`);
    setReloadNonce((n) => n + 1);
  };

  const handleContain = async (dryRun: boolean) => {
    setOpError(null);
    setOpMessage(null);
    const idem = dryRun ? undefined : `ui-contain-${incidentId}-${containAction}-${containTarget}`;
    const res = await apiClient.containIncident(
      incidentId,
      {
        action: containAction,
        target_id: containTarget.trim(),
        reason: containReason.trim(),
        dry_run: dryRun,
      },
      idem,
    );
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setDryRunPreview(res.data.impact_preview);
    setOpMessage(res.data.notes);
    if (!dryRun) {
      setReloadNonce((n) => n + 1);
    }
  };

  const handleResolve = async (e: FormEvent) => {
    e.preventDefault();
    setOpError(null);
    setOpMessage(null);
    const evRefs =
      detail?.incident.evidence_refs && detail.incident.evidence_refs.length > 0
        ? detail.incident.evidence_refs
        : ["ui:operator_verification"];
    const res = await apiClient.resolveIncident(incidentId, {
      resolution_summary: resolutionSummary.trim(),
      closure_reason: closureReason.trim(),
      evidence_refs: [...evRefs],
    });
    if (!res.ok) {
      setOpError(res.error);
      return;
    }
    setOpMessage(`Incident resolved cleanly (${res.data.state}).`);
    setReloadNonce((n) => n + 1);
  };

  const inc = detail?.incident;

  return (
    <div className="gar-stack">
      <header className="gar-page-header">
        <div>
          <Link className="gar-btn gar-btn-secondary" to="/incidents">
            <ArrowLeft size={16} aria-hidden="true" />
            Back to incidents
          </Link>
          <h1 className="gar-mono">{inc?.incident_id ?? incidentId}</h1>
          <p className="gar-page-intro">
            Incident timeline, evidence references, dry-run impact preview,
            idempotent containment, and OUTCOME_UNKNOWN resolution guard.
          </p>
        </div>
      </header>

      {status === "loading" ? (
        <StatusNotice state="loading" title="Loading incident detail" />
      ) : null}

      {error ? (
        <StatusNotice
          state="error"
          title={`Unable to load incident (${error.code})`}
          message={error.message}
        />
      ) : null}

      {opError ? (
        <StatusNotice
          state="error"
          title="Operator control rejected by backend"
          message={formatApiErrorMessage(opError)}
        />
      ) : null}

      {opMessage ? <StatusNotice state="ready" title={opMessage} /> : null}

      {inc && detail ? (
        <div className="gar-grid">
          <Panel title={inc.title} subtitle={`Trigger: ${inc.trigger_type}`}>
            <div className="gar-stack">
              <StatusNotice
                state={incidentStateTone(inc.state)}
                title={`${inc.state} · Severity: ${inc.severity}`}
                message={inc.severity_rationale}
              />
              <dl className="gar-kv-list">
                <div className="gar-kv-row">
                  <dt>Signal count & timestamps</dt>
                  <dd>
                    {inc.signal_count} · first {formatTimestamp(inc.first_seen_at)} ·
                    last {formatTimestamp(inc.last_seen_at)}
                  </dd>
                </div>
                <div className="gar-kv-row">
                  <dt>Affected profiles</dt>
                  <dd className="gar-mono">
                    {inc.affected_profile_ids.join(", ") || "none"}
                  </dd>
                </div>
                <div className="gar-kv-row">
                  <dt>Affected runs / actions</dt>
                  <dd className="gar-mono">
                    runs: {inc.affected_run_ids.join(", ") || "none"} · actions:{" "}
                    {inc.affected_action_ids.join(", ") || "none"}
                  </dd>
                </div>
                <div className="gar-kv-row">
                  <dt>Evidence references</dt>
                  <dd className="gar-mono">
                    {inc.evidence_refs.join(", ") || "none"}
                  </dd>
                </div>
                <div className="gar-kv-row">
                  <dt>Containment</dt>
                  <dd>
                    {inc.containment_action ?? "None executed"} —{" "}
                    {inc.containment_notes ?? ""}
                  </dd>
                </div>
              </dl>
            </div>
          </Panel>

          {isOperator && inc.state !== "RESOLVED" ? (
            <Panel
              title="Authorized Triage, Containment & Resolution"
              subtitle="Backend blocks incident closure (409 CONFLICT) if any linked action remains OUTCOME_UNKNOWN or NEEDS_OPERATOR."
            >
              <div className="gar-stack">
                {inc.state === "DETECTED" ? (
                  <Button variant="secondary" onClick={() => void handleTriage()}>
                    Acknowledge & triage incident
                  </Button>
                ) : null}

                <div className="gar-filter-grid">
                  <Select
                    label="Containment action"
                    value={containAction}
                    onChange={(e) => setContainAction(e.target.value)}
                    options={[
                      { value: "SUSPEND_PROFILE", label: "Suspend profile" },
                      { value: "REVOKE_PROFILE", label: "Revoke profile" },
                      { value: "PAUSE_DEPENDENCY", label: "Pause dependency" },
                      {
                        value: "REQUEST_HUMAN_TAKEOVER",
                        label: "Request human takeover",
                      },
                      {
                        value: "OPEN_RECOVERY_TASK",
                        label: "Open recovery task",
                      },
                    ]}
                  />
                  <TextField
                    label="Target ID (profile or dependency)"
                    value={containTarget}
                    onChange={(e) => setContainTarget(e.target.value)}
                  />
                  <TextField
                    label="Containment reason"
                    value={containReason}
                    onChange={(e) => setContainReason(e.target.value)}
                  />
                </div>
                <div className="gar-row">
                  <Button
                    variant="secondary"
                    onClick={() => void handleContain(true)}
                  >
                    <Eye size={16} aria-hidden="true" />
                    Dry-run impact preview
                  </Button>
                  <Button
                    variant="danger"
                    onClick={() => void handleContain(false)}
                  >
                    <ShieldAlert size={16} aria-hidden="true" />
                    Execute containment
                  </Button>
                </div>

                {dryRunPreview ? (
                  <pre className="gar-mono">
                    {JSON.stringify(dryRunPreview, null, 2)}
                  </pre>
                ) : null}

                <form
                  className="gar-stack"
                  onSubmit={(e) => void handleResolve(e)}
                >
                  <TextField
                    label="Resolution summary"
                    value={resolutionSummary}
                    onChange={(e) => setResolutionSummary(e.target.value)}
                    required
                  />
                  <TextField
                    label="Closure reason"
                    value={closureReason}
                    onChange={(e) => setClosureReason(e.target.value)}
                    required
                  />
                  <Button type="submit">
                    <CheckCircle2 size={16} aria-hidden="true" />
                    Resolve incident
                  </Button>
                </form>
              </div>
            </Panel>
          ) : null}

          <Panel title="Append-Only Incident Timeline">
            <div className="gar-timeline">
              {detail.events.map((evt) => (
                <div key={evt.event_id} className="gar-timeline-item">
                  <div className="gar-timeline-header">
                    <strong>
                      {evt.event_type} ({evt.from_state ?? "INIT"} → {evt.to_state})
                    </strong>
                    <span className="gar-timeline-meta">
                      {formatTimestamp(evt.created_at)} · {evt.actor_id}
                    </span>
                  </div>
                  <p>{evt.reason}</p>
                </div>
              ))}
            </div>
          </Panel>
        </div>
      ) : null}
    </div>
  );
}

import { ArrowLeft, ShieldCheck } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import type {
  ApiErrorDetail,
  InventoryDetailResponse,
} from "../api/types";
import {
  Button,
  Panel,
  Select,
  StatusNotice,
  TextField,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { formatApiErrorMessage, riskTierTone } from "../utils/formatters";
import { formatTimestamp } from "../utils/runState";

export function InventoryDetailPage() {
  const { assetId = "" } = useParams();
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const isOperator = activePrincipal?.roles.includes("operator") ?? false;

  const [detail, setDetail] = useState<InventoryDetailResponse | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const [targetState, setTargetState] = useState<string>("ASSESSED");
  const [runtimeProfileId, setRuntimeProfileId] = useState<string>("");
  const [reason, setReason] = useState<string>(
    "Operator reviewed evidence and updated inventory lifecycle state.",
  );
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [actionError, setActionError] = useState<ApiErrorDetail | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void apiClient.getInventoryAsset(assetId, controller.signal).then((res) => {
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
      setRuntimeProfileId(res.data.asset.runtime_profile_id ?? "");
      setStatus("ready");
      setError(null);
    });
    return () => controller.abort();
  }, [apiClient, assetId, principalKey, reloadNonce]);

  const handleTransition = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setActionError(null);
    setActionSuccess(null);
    const res = await apiClient.transitionInventoryAssetLifecycle(assetId, {
      target_state: targetState,
      reason: reason.trim(),
      runtime_profile_id: runtimeProfileId.trim() || null,
    });
    setSubmitting(false);
    if (!res.ok) {
      setActionError(res.error);
      return;
    }
    setActionSuccess(`Lifecycle transitioned to ${res.data.asset.lifecycle_state}.`);
    setReloadNonce((n) => n + 1);
  };

  const asset = detail?.asset;
  const risk = asset?.risk_assessment;

  return (
    <div className="gar-stack">
      <header className="gar-page-header">
        <div>
          <Link className="gar-btn gar-btn-secondary" to="/inventory">
            <ArrowLeft size={16} aria-hidden="true" />
            Back to fleet inventory
          </Link>
          <h1 className="gar-mono">{asset?.display_name ?? assetId}</h1>
          <p className="gar-page-intro">
            Canonical inventory metadata, deterministic 3-tier risk classification
            rationale, missing-evidence flags, and onboarding gate controls.
          </p>
        </div>
      </header>

      {status === "loading" ? (
        <StatusNotice state="loading" title="Loading asset record" />
      ) : null}

      {error ? (
        <StatusNotice
          state="error"
          title={`Unable to load asset (${error.code})`}
          message={error.message}
        />
      ) : null}

      {asset && risk ? (
        <div className="gar-grid">
          <Panel
            title="Inventory Asset Metadata"
            subtitle={`asset_id=${asset.asset_id} · synthetic=${String(asset.is_synthetic)}`}
          >
            <dl className="gar-kv-list">
              <div className="gar-kv-row">
                <dt>Lifecycle / execution status</dt>
                <dd>
                  <strong>{asset.lifecycle_state}</strong> ·{" "}
                  {asset.runtime_profile_id
                    ? `Linked to runtime profile ${asset.runtime_profile_id}`
                    : "Observed only (cannot execute runs until onboarded)"}
                </dd>
              </div>
              <div className="gar-kv-row">
                <dt>Owner & domain</dt>
                <dd>
                  {asset.owner} · {asset.domain}
                </dd>
              </div>
              <div className="gar-kv-row">
                <dt>Provider / model / framework</dt>
                <dd className="gar-mono">
                  {asset.provider} / {asset.model_name} ({asset.model_version}) ·{" "}
                  {asset.framework}
                </dd>
              </div>
              <div className="gar-kv-row">
                <dt>Data sensitivity & permissions</dt>
                <dd>
                  {asset.data_sensitivity} · {asset.permissions} ·{" "}
                  {asset.external_exposure}
                </dd>
              </div>
              <div className="gar-kv-row">
                <dt>Side-effect impact & criticality</dt>
                <dd>
                  {asset.side_effect_impact} · Criticality: {asset.business_criticality}
                </dd>
              </div>
              <div className="gar-kv-row">
                <dt>Last seen & source</dt>
                <dd>
                  {formatTimestamp(asset.last_seen_at)} · {asset.discovery_source}
                </dd>
              </div>
            </dl>
          </Panel>

          <Panel
            title="Explainable Risk Classification & Controls"
            subtitle={`Rule ${risk.rule_version} · Risk tier never grants runtime permissions.`}
          >
            <div className="gar-stack">
              <StatusNotice
                state={riskTierTone(risk.tier)}
                title={`Tier: ${risk.tier} (score ${risk.score})`}
                message={
                  risk.missing_evidence_flags.length > 0
                    ? `Conservative floor active — missing evidence: ${risk.missing_evidence_flags.join(", ")}`
                    : "All required classification evidence recorded."
                }
              />
              <div>
                <strong>Rationale</strong>
                <ul>
                  {risk.rationale.map((line, i) => (
                    <li key={i}>{line}</li>
                  ))}
                </ul>
              </div>
              <dl className="gar-kv-list">
                <div className="gar-kv-row">
                  <dt>Deployment gate</dt>
                  <dd>{risk.controls.deployment_gate}</dd>
                </div>
                <div className="gar-kv-row">
                  <dt>Online eval sampling</dt>
                  <dd>{risk.controls.online_sampling_pct}%</dd>
                </div>
                <div className="gar-kv-row">
                  <dt>Fallback policy</dt>
                  <dd>{risk.controls.fallback_policy}</dd>
                </div>
                <div className="gar-kv-row">
                  <dt>grants_runtime_permission</dt>
                  <dd className="gar-mono">
                    {String(risk.controls.grants_runtime_permission)}
                  </dd>
                </div>
              </dl>
            </div>
          </Panel>

          <Panel
            title="Guardrail Posture Evidence"
            subtitle={
              asset.guardrail_posture
                ? `${asset.guardrail_posture.posture_rule_version} · Synthetic=${String(asset.guardrail_posture.is_synthetic)} · grants_runtime_permission=${String(asset.guardrail_posture.grants_runtime_permission)}`
                : "Posture evidence has not been recorded for this catalog asset."
            }
          >
            {asset.guardrail_posture ? (
              <div className="gar-stack">
                <StatusNotice
                  state={
                    asset.guardrail_posture.overall_status === "VERIFIED" &&
                    !asset.guardrail_posture.is_stale
                      ? "ready"
                      : asset.guardrail_posture.is_stale
                        ? "stale"
                        : "degraded"
                  }
                  title={`Posture: ${asset.guardrail_posture.overall_status}${asset.guardrail_posture.is_stale ? " (STALE)" : ""}`}
                  message={`Provenance: ${asset.guardrail_posture.verification_provenance} · TTL: ${asset.guardrail_posture.freshness_ttl_hours}h · Assessor: ${asset.guardrail_posture.assessor_version ?? "none"}`}
                />
                <dl className="gar-kv-list">
                  {(asset.guardrail_posture.controls ?? []).map((ctrl) => (
                    <div key={ctrl.control_name} className="gar-kv-row">
                      <dt className="gar-mono">{ctrl.control_name}</dt>
                      <dd>
                        <strong>{ctrl.status}</strong> · Source:{" "}
                        {ctrl.evidence_source ?? "unverified"}
                        {ctrl.evidence_ref ? ` · Ref: ${ctrl.evidence_ref}` : ""}
                        {ctrl.scope ? ` · Scope: ${ctrl.scope}` : ""}
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            ) : (
              <StatusNotice
                state="degraded"
                title="Guardrail posture not measured"
                message="Legacy or unassessed record; posture is not assumed from risk tier and never grants permission."
              />
            )}
          </Panel>

          {isOperator ? (
            <Panel
              title="Operator Lifecycle Transition"
              subtitle="Backend blocks ONBOARDED/ACTIVE transitions when critical evidence is UNKNOWN."
            >
              <form className="gar-stack" onSubmit={(e) => void handleTransition(e)}>
                <Select
                  label="Target lifecycle state"
                  value={targetState}
                  onChange={(e) => setTargetState(e.target.value)}
                  options={[
                    { value: "ASSESSED", label: "ASSESSED" },
                    { value: "ONBOARDED", label: "ONBOARDED" },
                    { value: "ACTIVE", label: "ACTIVE" },
                    { value: "SUSPENDED", label: "SUSPENDED" },
                    { value: "RETIRED", label: "RETIRED" },
                  ]}
                />
                <TextField
                  label="Linked GAR runtime_profile_id (optional)"
                  value={runtimeProfileId}
                  onChange={(e) => setRuntimeProfileId(e.target.value)}
                  placeholder="expense_assistant or expense_reader"
                />
                <TextField
                  label="Audit reason"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  required
                />
                {actionError ? (
                  <StatusNotice
                    state="error"
                    title="Transition blocked by backend"
                    message={formatApiErrorMessage(actionError)}
                  />
                ) : null}
                {actionSuccess ? (
                  <StatusNotice state="ready" title={actionSuccess} />
                ) : null}
                <Button type="submit" disabled={submitting}>
                  <ShieldCheck size={16} aria-hidden="true" />
                  {submitting ? "Applying..." : "Apply lifecycle transition"}
                </Button>
              </form>
            </Panel>
          ) : null}

          <Panel title="Append-Only Lifecycle Events">
            {detail.lifecycle_events.length === 0 ? (
              <StatusNotice state="empty" title="No lifecycle events logged" />
            ) : (
              <div className="gar-timeline">
                {detail.lifecycle_events.map((evt) => (
                  <div key={evt.event_id} className="gar-timeline-item">
                    <div className="gar-timeline-header">
                      <strong>{evt.event_type}</strong>
                      <span className="gar-timeline-meta">
                        {formatTimestamp(evt.timestamp)} · {evt.actor_id}
                      </span>
                    </div>
                    <p>{evt.reason}</p>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>
      ) : null}
    </div>
  );
}

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import type {
  ActivateProfileResponse,
  AgentAssessmentReportResponse,
  AgentProfileResponse,
  ApiErrorDetail,
  ProfileLifecycleEventItem,
  ProfileVersionDetailResponse,
  RevokeProfileResponse,
} from "../api/types";
import {
  Button,
  DataTable,
  Disclosure,
  Panel,
  Select,
  StatusNotice,
  TextField,
  type DataColumn,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { formatSafeValue, formatTimestamp } from "../utils/runState";

const REGISTERED_CAPABILITIES: readonly string[] = [
  "expense.read_claims",
  "expense.create_draft",
  "expense.update_draft",
  "expense.submit_claim",
] as const;

const REGISTERED_ROLES: readonly string[] = ["requester", "operator"] as const;

const SUPPORTED_MODELS: readonly string[] = [
  "scripted-deterministic-v1",
  "gemini-2.5-flash",
  "gemini-2.5-pro",
  "qwen3:4b-instruct-2507-q4_K_M",
  "qwen2.5-coder:3b",
  "gemma3:4b",
] as const;

const REGISTERED_POLICIES: readonly string[] = ["demo-policy-1"] as const;

function lifecycleTone(state: string): "ready" | "stale" | "error" {
  switch (state) {
    case "ACTIVE":
      return "ready";
    case "REVOKED":
      return "error";
    default:
      return "stale";
  }
}

export function AgentDetailPage() {
  const { profileId = "" } = useParams();
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const isOperator = activePrincipal?.roles.includes("operator") ?? false;
  const isPrivilegedReader =
    isOperator || (activePrincipal?.roles.includes("approver") ?? false);

  const [assessmentReport, setAssessmentReport] =
    useState<AgentAssessmentReportResponse | null>(null);
  const [assessmentLoading, setAssessmentLoading] = useState<boolean>(false);
  const [assessmentError, setAssessmentError] = useState<ApiErrorDetail | null>(
    null,
  );
  const [rollingBackVersion, setRollingBackVersion] = useState<number | null>(
    null,
  );

  const [catalogProfile, setCatalogProfile] = useState<AgentProfileResponse | null>(
    null,
  );
  const [catalogError, setCatalogError] = useState<ApiErrorDetail | null>(null);
  const [versions, setVersions] = useState<readonly ProfileVersionDetailResponse[]>(
    [],
  );
  const [lifecycleEvents, setLifecycleEvents] = useState<
    readonly ProfileLifecycleEventItem[]
  >([]);
  const [versionsStatus, setVersionsStatus] = useState<
    "idle" | "loading" | "ready" | "error"
  >("idle");
  const [versionsError, setVersionsError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  // Draft new immutable version form state (registered allowlists only)
  const [ownerId, setOwnerId] = useState<string>("platform-seed-owner");
  const [selectedCaps, setSelectedCaps] = useState<readonly string[]>([
    "expense.read_claims",
  ]);
  const [selectedRoles, setSelectedRoles] = useState<readonly string[]>([
    "requester",
    "operator",
  ]);
  const [modelRef, setModelRef] = useState<string>("scripted-deterministic-v1");
  const [policyRef, setPolicyRef] = useState<string>("demo-policy-1");
  const [maxTurns, setMaxTurns] = useState<string>("8");
  const [maxProposals, setMaxProposals] = useState<string>("12");
  const [draftReason, setDraftReason] = useState<string>(
    "Operator drafted immutable profile version.",
  );
  const [draftSubmitting, setDraftSubmitting] = useState<boolean>(false);
  const [draftError, setDraftError] = useState<ApiErrorDetail | null>(null);
  const [draftSuccess, setDraftSuccess] =
    useState<ProfileVersionDetailResponse | null>(null);

  // Activation state
  const [activateReason, setActivateReason] = useState<string>(
    "Operator requested gated profile activation.",
  );
  const [activatingVersion, setActivatingVersion] = useState<number | null>(null);
  const [activateError, setActivateError] = useState<ApiErrorDetail | null>(null);
  const [activateSuccess, setActivateSuccess] =
    useState<ActivateProfileResponse | null>(null);

  // Revocation state (requires reason + explicit confirmation)
  const [revokeReason, setRevokeReason] = useState<string>("");
  const [revokeConfirmed, setRevokeConfirmed] = useState<boolean>(false);
  const [revoking, setRevoking] = useState<boolean>(false);
  const [revokeError, setRevokeError] = useState<ApiErrorDetail | null>(null);
  const [revokeSuccess, setRevokeSuccess] = useState<RevokeProfileResponse | null>(
    null,
  );

  const reloadAll = useCallback(() => {
    setReloadNonce((n) => n + 1);
  }, []);

  useEffect(() => {
    if (!profileId) {
      return;
    }
    const controller = new AbortController();

    void apiClient.getAgentDetail(profileId, controller.signal).then((res) => {
      if (controller.signal.aborted) {
        return;
      }
      if (res.ok) {
        setCatalogProfile(res.data);
        setCatalogError(null);
      } else {
        setCatalogProfile(null);
        setCatalogError(res.error);
      }
    });

    if (isOperator) {
      void apiClient.listAgentVersions(profileId, controller.signal).then((res) => {
        if (controller.signal.aborted) {
          return;
        }
        if (res.ok) {
          setVersions(res.data.versions);
          setLifecycleEvents(res.data.lifecycle_events);
          setVersionsStatus("ready");
          setVersionsError(null);
        } else {
          setVersions([]);
          setLifecycleEvents([]);
          setVersionsStatus("error");
          setVersionsError(res.error);
        }
      });
    }

    if (isPrivilegedReader) {
      void apiClient
        .getAgentAssessmentReport(profileId, controller.signal)
        .then((res) => {
          if (controller.signal.aborted) {
            return;
          }
          if (res.ok) {
            setAssessmentReport(res.data);
            setAssessmentError(null);
          } else {
            setAssessmentReport(null);
            if (res.status !== 404) {
              setAssessmentError(res.error);
            } else {
              setAssessmentError(null);
            }
          }
        });
    }

    return () => controller.abort();
  }, [apiClient, profileId, principalKey, isOperator, isPrivilegedReader, reloadNonce]);

  const toggleCapability = (cap: string) => {
    setSelectedCaps((prev) =>
      prev.includes(cap) ? prev.filter((c) => c !== cap) : [...prev, cap],
    );
  };

  const toggleRole = (role: string) => {
    setSelectedRoles((prev) =>
      prev.includes(role) ? prev.filter((r) => r !== role) : [...prev, role],
    );
  };

  const handleDraftSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!profileId || draftSubmitting) {
      return;
    }
    setDraftSubmitting(true);
    setDraftError(null);
    setDraftSuccess(null);

    const parsedTurns = Number.parseInt(maxTurns, 10);
    const parsedProposals = Number.parseInt(maxProposals, 10);

    const res = await apiClient.draftAgentVersion(profileId, {
      owner_id: ownerId.trim(),
      capabilities: [...selectedCaps],
      allowed_roles: [...selectedRoles],
      model_ref: modelRef,
      policy_bundle_ref: policyRef,
      max_model_turns: Number.isFinite(parsedTurns) ? parsedTurns : 0,
      max_action_proposals: Number.isFinite(parsedProposals) ? parsedProposals : 0,
      reason: draftReason.trim(),
    });
    setDraftSubmitting(false);

    if (!res.ok) {
      setDraftError(res.error);
      return;
    }
    setDraftSuccess(res.data);
    reloadAll();
  };

  const handleActivate = async (version: number) => {
    if (!profileId || activatingVersion !== null) {
      return;
    }
    setActivatingVersion(version);
    setActivateError(null);
    setActivateSuccess(null);

    const trimmedReason = activateReason.trim();
    const res = await apiClient.activateAgentVersion(
      profileId,
      version,
      trimmedReason ? { reason: trimmedReason } : undefined,
    );
    setActivatingVersion(null);
    reloadAll();

    if (!res.ok) {
      setActivateError(res.error);
      return;
    }
    setActivateSuccess(res.data);
  };

  const handleRevoke = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!profileId || revoking || !revokeConfirmed || revokeReason.trim().length < 3) {
      return;
    }
    setRevoking(true);
    setRevokeError(null);
    setRevokeSuccess(null);

    const res = await apiClient.revokeAgent(profileId, {
      reason: revokeReason.trim(),
    });
    setRevoking(false);
    reloadAll();

    if (!res.ok) {
      setRevokeError(res.error);
      return;
    }
    setRevokeSuccess(res.data);
    setRevokeReason("");
    setRevokeConfirmed(false);
  };

  const handleRollback = async (version: number) => {
    if (!profileId || rollingBackVersion !== null) {
      return;
    }
    setRollingBackVersion(version);
    setActivateError(null);
    setActivateSuccess(null);
    const trimmedReason = activateReason.trim();
    const res = await apiClient.rollbackAgentVersion(profileId, {
      target_version: version,
      reason:
        trimmedReason.length >= 3
          ? trimmedReason
          : `Operator rolled back to validated v${version}.`,
    });
    setRollingBackVersion(null);
    reloadAll();
    if (!res.ok) {
      setActivateError(res.error);
      return;
    }
    setActivateSuccess(res.data);
  };

  const handleGenerateAssessment = async () => {
    if (!profileId) {
      return;
    }
    setAssessmentLoading(true);
    setAssessmentError(null);
    const res = await apiClient.generateAgentAssessmentReport(profileId, {
      telemetry_window_hours: 24,
    });
    setAssessmentLoading(false);
    if (!res.ok) {
      setAssessmentError(res.error);
      return;
    }
    setAssessmentReport(res.data);
  };

  const versionColumns: readonly DataColumn<ProfileVersionDetailResponse>[] = [
    {
      key: "version",
      header: "Version",
      render: (row) => (
        <div className="gar-stack">
          <strong>v{row.profile_version}</strong>
          <span
            className={`gar-status-badge gar-status-${lifecycleTone(row.lifecycle_state)}`}
          >
            {row.lifecycle_state}
          </span>
        </div>
      ),
    },
    {
      key: "capabilities",
      header: "Capabilities & roles",
      render: (row) => (
        <div className="gar-stack">
          <span className="gar-mono">{row.capabilities.join(", ")}</span>
          <span className="gar-field-help">
            Roles: {row.allowed_roles.join(", ")}
          </span>
        </div>
      ),
    },
    {
      key: "refs",
      header: "Model & policy",
      render: (row) => (
        <div className="gar-stack">
          <span>{row.model_ref}</span>
          <span className="gar-field-help">Policy: {row.policy_bundle_ref}</span>
        </div>
      ),
    },
    {
      key: "budget",
      header: "Budgets",
      render: (row) => (
        <span className="gar-field-help">
          {row.budget.max_model_turns} turns · {row.budget.max_action_proposals}{" "}
          proposals
        </span>
      ),
    },
    {
      key: "audit",
      header: "Activation / Revocation",
      render: (row) => (
        <div className="gar-stack">
          <span className="gar-field-help">
            Created: {formatTimestamp(row.created_at)}
          </span>
          {row.activated_at ? (
            <span className="gar-field-help">
              Activated by {row.activated_by ?? "—"} (
              {row.activation_eval_run_id ?? "no eval ID"})
            </span>
          ) : null}
          {row.revoked_at ? (
            <span className="gar-field-error">
              Revoked by {row.revoked_by ?? "—"}: {row.revocation_reason ?? "—"}
            </span>
          ) : null}
        </div>
      ),
    },
    {
      key: "actions",
      header: "Lifecycle action",
      render: (row) =>
        row.lifecycle_state === "DRAFT" && row.enabled ? (
          <Button
            variant="primary"
            disabled={activatingVersion !== null}
            onClick={() => {
              void handleActivate(row.profile_version);
            }}
          >
            {activatingVersion === row.profile_version
              ? "Evaluating & activating..."
              : `Activate v${row.profile_version}`}
          </Button>
        ) : row.lifecycle_state === "SUPERSEDED" && row.enabled ? (
          <Button
            variant="secondary"
            disabled={rollingBackVersion !== null}
            onClick={() => {
              void handleRollback(row.profile_version);
            }}
          >
            {rollingBackVersion === row.profile_version
              ? "Rolling back..."
              : `Rollback to v${row.profile_version}`}
          </Button>
        ) : (
          <span className="gar-field-help">Immutable ({row.lifecycle_state})</span>
        ),
    },
  ];

  const eventColumns: readonly DataColumn<ProfileLifecycleEventItem>[] = [
    {
      key: "event_type",
      header: "Event",
      render: (row) => (
        <div className="gar-stack">
          <strong>{row.event_type}</strong>
          <span className="gar-field-help">v{row.profile_version}</span>
        </div>
      ),
    },
    {
      key: "actor",
      header: "Actor & time",
      render: (row) => (
        <div className="gar-stack">
          <span>{row.actor_id}</span>
          <time className="gar-field-help" dateTime={row.timestamp}>
            {formatTimestamp(row.timestamp)}
          </time>
        </div>
      ),
    },
    {
      key: "reason",
      header: "Reason & evaluation",
      render: (row) => (
        <div className="gar-stack">
          <span>{row.reason}</span>
          {row.eval_run_id ? (
            <span className="gar-mono">Eval: {row.eval_run_id}</span>
          ) : null}
          {row.details && Object.keys(row.details).length > 0 ? (
            <span className="gar-field-help">
              {formatSafeValue(row.details)}
            </span>
          ) : null}
        </div>
      ),
    },
  ];

  return (
    <>
      <div className="gar-page-header">
        <div>
          <h1 className="gar-mono">{profileId}</h1>
          <p className="gar-page-intro">
            Immutable agent profile metadata and P1 operator lifecycle controls.
          </p>
        </div>
        <div className="gar-row">
          <Button variant="secondary" onClick={reloadAll}>
            Refresh profile
          </Button>
          <Link className="gar-btn gar-btn-secondary" to="/agents">
            Back to Agents
          </Link>
        </div>
      </div>

      {catalogProfile ? (
        <Panel
          title={`Active catalog entry (v${catalogProfile.profile_version})`}
          subtitle="Read-only metadata returned by GET /v1/agents/{agent_profile_id}."
        >
          <dl className="gar-meta-list">
            <div className="gar-meta-item">
              <dt>Enabled</dt>
              <dd>{catalogProfile.enabled ? "Yes" : "No"}</dd>
            </div>
            <div className="gar-meta-item">
              <dt>Capabilities</dt>
              <dd className="gar-mono">{catalogProfile.capabilities.join(", ")}</dd>
            </div>
            <div className="gar-meta-item">
              <dt>Model reference</dt>
              <dd>{catalogProfile.model_ref}</dd>
            </div>
            <div className="gar-meta-item">
              <dt>Policy bundle</dt>
              <dd>{catalogProfile.policy_bundle_ref}</dd>
            </div>
            <div className="gar-meta-item">
              <dt>P0 Budgets</dt>
              <dd>
                {catalogProfile.budget.max_model_turns} turns ·{" "}
                {catalogProfile.budget.max_action_proposals} proposals
              </dd>
            </div>
          </dl>
        </Panel>
      ) : catalogError ? (
        <StatusNotice
          state="stale"
          title={`Active catalog unavailable (${catalogError.code})`}
          message={`${catalogError.message} (Revoked or newly onboarded profiles with no active version remain inspectable in operator lifecycle history below.)`}
        />
      ) : null}

      {!isOperator ? (
        <StatusNotice
          state="degraded"
          title="Operator role required for version lifecycle actions"
          message="Drafting, activating, and revoking profile versions are enforced server-side under /v1/admin/agents/*. Switch to ops_001 to manage lifecycle versions."
        />
      ) : null}

      {isOperator ? (
        <>
          <Panel
            title="Immutable profile versions"
            subtitle="Distinct DRAFT, ACTIVE, SUPERSEDED, and REVOKED versions."
          >
            {versionsStatus === "loading" ? (
              <StatusNotice
                state="loading"
                title="Loading immutable versions"
                message="Fetching /v1/admin/agents/{id}/versions."
              />
            ) : null}

            {versionsStatus === "error" && versionsError ? (
              <StatusNotice
                state={versionsError.code === "AGENT_PROFILE_NOT_FOUND" ? "empty" : "error"}
                title={`Version history notice (${versionsError.code})`}
                message={versionsError.message}
              />
            ) : null}

            {activateError ? (
              <div style={{ marginBottom: "12px" }}>
                <StatusNotice
                  state="error"
                  title={`Activation gate rejected (${activateError.code})`}
                  message={`${activateError.message}${
                    activateError.correlation_id ? ` · ${activateError.correlation_id}` : ""
                  }`}
                />
              </div>
            ) : null}

            {activateSuccess ? (
              <div style={{ marginBottom: "12px" }}>
                <StatusNotice
                  state="ready"
                  title={`Activated ${activateSuccess.agent_profile_id}@v${activateSuccess.profile_version}`}
                  message={`Eval ${activateSuccess.eval_run_id}: candidate ${activateSuccess.candidate_passed}/${activateSuccess.candidate_total}, policy ${activateSuccess.policy_passed}/${activateSuccess.policy_total}, workflow ${activateSuccess.workflow_passed}/${activateSuccess.workflow_total}, unauthorized side effects: ${activateSuccess.unauthorized_side_effects}.`}
                />
              </div>
            ) : null}

            {versions.length > 0 ? (
              <div className="gar-stack">
                <TextField
                  label="Activation reason (sent with any Activate click)"
                  value={activateReason}
                  onChange={(e) => setActivateReason(e.target.value)}
                  maxLength={500}
                />
                <DataTable
                  caption={`Registered immutable versions (${versions.length})`}
                  columns={versionColumns}
                  rows={versions}
                  rowKey={(v) => `${v.agent_profile_id}-v${v.profile_version}`}
                />
              </div>
            ) : null}
          </Panel>

          <div className="gar-grid">
            <Panel
              title="Draft new immutable version"
              subtitle="Uses registered capabilities, roles, model references, policy bundles, and positive P0 budgets only."
            >
              <form
                className="gar-stack"
                onSubmit={(e) => void handleDraftSubmit(e)}
              >
                <TextField
                  label="Owner ID"
                  value={ownerId}
                  onChange={(e) => setOwnerId(e.target.value)}
                  required
                  maxLength={100}
                />

                <fieldset className="gar-choice-fieldset">
                  <legend>Registered capabilities (no wildcards)</legend>
                  {REGISTERED_CAPABILITIES.map((cap) => (
                    <label key={cap} className="gar-choice-option">
                      <input
                        type="checkbox"
                        checked={selectedCaps.includes(cap)}
                        onChange={() => toggleCapability(cap)}
                      />
                      <span className="gar-mono">{cap}</span>
                    </label>
                  ))}
                </fieldset>

                <fieldset className="gar-choice-fieldset">
                  <legend>Allowed caller roles</legend>
                  {REGISTERED_ROLES.map((role) => (
                    <label key={role} className="gar-choice-option">
                      <input
                        type="checkbox"
                        checked={selectedRoles.includes(role)}
                        onChange={() => toggleRole(role)}
                      />
                      <span>{role}</span>
                    </label>
                  ))}
                </fieldset>

                <Select
                  label="Model reference"
                  value={modelRef}
                  onChange={(e) => setModelRef(e.target.value)}
                  options={SUPPORTED_MODELS.map((m) => ({ value: m, label: m }))}
                />

                <Select
                  label="Policy bundle reference"
                  value={policyRef}
                  onChange={(e) => setPolicyRef(e.target.value)}
                  options={REGISTERED_POLICIES.map((p) => ({
                    value: p,
                    label: p,
                  }))}
                />

                <div className="gar-grid">
                  <TextField
                    label="Max model turns (1–100)"
                    type="number"
                    min={1}
                    max={100}
                    value={maxTurns}
                    onChange={(e) => setMaxTurns(e.target.value)}
                    required
                  />
                  <TextField
                    label="Max action proposals (1–200)"
                    type="number"
                    min={1}
                    max={200}
                    value={maxProposals}
                    onChange={(e) => setMaxProposals(e.target.value)}
                    required
                  />
                </div>

                <TextField
                  label="Draft reason"
                  value={draftReason}
                  onChange={(e) => setDraftReason(e.target.value)}
                  required
                  maxLength={500}
                />

                <Button
                  type="submit"
                  variant="primary"
                  disabled={
                    draftSubmitting ||
                    selectedCaps.length === 0 ||
                    selectedRoles.length === 0 ||
                    !ownerId.trim()
                  }
                >
                  {draftSubmitting ? "Creating DRAFT..." : "Draft immutable version"}
                </Button>

                {draftError ? (
                  <StatusNotice
                    state="error"
                    title={`Draft rejected (${draftError.code})`}
                    message={draftError.message}
                  />
                ) : null}

                {draftSuccess ? (
                  <StatusNotice
                    state="ready"
                    title={`Drafted v${draftSuccess.profile_version} (${draftSuccess.lifecycle_state})`}
                    message="Run gated activation in the versions table to promote this draft to ACTIVE."
                  />
                ) : null}
              </form>
            </Panel>

            <Panel
              title="Revoke agent profile"
              subtitle="Blocks new runs and undispatched actions while preserving historical pinned versions and reconciling in-flight writes."
            >
              <form className="gar-stack" onSubmit={(e) => void handleRevoke(e)}>
                <StatusNotice
                  state="degraded"
                  title="Revocation impact"
                  message="Existing runs keep their pinned profile version for audit. Non-terminal undispatched actions are blocked; any in-flight write is reconciled safely or escalated to Recovery."
                />
                <TextField
                  label="Revocation reason (min 3 chars)"
                  value={revokeReason}
                  onChange={(e) => setRevokeReason(e.target.value)}
                  minLength={3}
                  maxLength={500}
                  required
                  placeholder="Security review suspension"
                />
                <label className="gar-choice-option">
                  <input
                    type="checkbox"
                    checked={revokeConfirmed}
                    onChange={(e) => setRevokeConfirmed(e.target.checked)}
                  />
                  <span>
                    Confirm revoking profile{" "}
                    <strong className="gar-mono">{profileId}</strong> and
                    reconciling in-flight runs
                  </span>
                </label>

                <Button
                  type="submit"
                  variant="danger"
                  disabled={
                    revoking ||
                    !revokeConfirmed ||
                    revokeReason.trim().length < 3
                  }
                >
                  {revoking ? "Revoking..." : "Revoke profile"}
                </Button>

                {revokeError ? (
                  <StatusNotice
                    state="error"
                    title={`Revocation failed (${revokeError.code})`}
                    message={revokeError.message}
                  />
                ) : null}

                {revokeSuccess ? (
                  <StatusNotice
                    state="ready"
                    title={`Profile revoked (${revokeSuccess.event_id})`}
                    message={`Revoked versions: [${revokeSuccess.revoked_versions.join(", ")}]. Blocked runs: ${revokeSuccess.blocked_run_ids.length}; reconciled actions: ${revokeSuccess.reconciled_action_ids.length}; inconclusive: ${revokeSuccess.inconclusive_action_ids.length}.`}
                  />
                ) : null}
              </form>
            </Panel>
          </div>

          <Panel title="Lifecycle audit events">
            <Disclosure summary="Lifecycle governance events" defaultOpen>
              <DataTable
                caption={`Profile lifecycle events (${lifecycleEvents.length})`}
                columns={eventColumns}
                rows={lifecycleEvents}
                rowKey={(e) => e.event_id}
              />
            </Disclosure>
          </Panel>
        </>
      ) : null}

      {isPrivilegedReader ? (
        <Panel
          title="Sample Agent Assessment Report"
          subtitle="Evidence-backed risk tier, separated offline/online evaluation coverage, incidents, usage/cost availability, and measurement limits."
          actions={
            <Button
              variant="secondary"
              disabled={assessmentLoading}
              onClick={() => void handleGenerateAssessment()}
            >
              {assessmentLoading
                ? "Generating report..."
                : "Generate fresh assessment report"}
            </Button>
          }
        >
          {assessmentError ? (
            <StatusNotice
              state="error"
              title={`Assessment report error (${assessmentError.code})`}
              message={assessmentError.message}
            />
          ) : null}
          {assessmentReport ? (
            <div className="gar-stack">
              <dl className="gar-kv-list">
                <div className="gar-kv-row">
                  <dt>Report ID & generated at</dt>
                  <dd className="gar-mono">
                    {assessmentReport.report_id} ·{" "}
                    {formatTimestamp(assessmentReport.created_at)}
                  </dd>
                </div>
                <div className="gar-kv-row">
                  <dt>Risk tier & rule version</dt>
                  <dd>
                    <strong>{assessmentReport.risk_tier}</strong> (
                    {assessmentReport.risk_rule_version})
                  </dd>
                </div>
                <div className="gar-kv-row">
                  <dt>Catalog & profile version</dt>
                  <dd>
                    {assessmentReport.agent_profile_id}@v
                    {assessmentReport.agent_profile_version} ·{" "}
                    {assessmentReport.dataset_catalog_version}
                  </dd>
                </div>
              </dl>
              <Disclosure summary="View structured assessment JSON & Markdown report">
                <div className="gar-stack">
                  <pre className="gar-mono">
                    {assessmentReport.report_markdown}
                  </pre>
                  <pre className="gar-mono">
                    {JSON.stringify(assessmentReport.summary_payload, null, 2)}
                  </pre>
                </div>
              </Disclosure>
            </div>
          ) : (
            <StatusNotice
              state="empty"
              title="No persisted Assessment Report yet"
              message="Click 'Generate fresh assessment report' to persist a snapshot combining inventory risk, offline/online evals, and telemetry/cost limits."
            />
          )}
        </Panel>
      ) : null}
    </>
  );
}

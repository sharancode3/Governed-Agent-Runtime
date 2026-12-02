import { Bot, CheckCircle2, Wrench } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import type { AgentProfileResponse, ApiErrorDetail } from "../api/types";
import {
  Button,
  DataTable,
  EmptyState,
  MetricSummaryStrip,
  Panel,
  StatusNotice,
  TextField,
  type DataColumn,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { formatProfileLabel } from "../utils/formatters";

export function AgentsPage() {
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const isOperator = activePrincipal?.roles.includes("operator") ?? false;
  const navigate = useNavigate();

  const [agents, setAgents] = useState<readonly AgentProfileResponse[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  // Operator lookup input for revoked/unactivated profiles by exact profile_id
  const [lookupId, setLookupId] = useState<string>("");

  useEffect(() => {
    const controller = new AbortController();
    void apiClient.listAgents(controller.signal).then((res) => {
      if (controller.signal.aborted) {
        return;
      }
      if (!res.ok) {
        setAgents([]);
        setStatus("error");
        setError(res.error);
        return;
      }
      setAgents(res.data.agents);
      setStatus("ready");
      setError(null);
    });
    return () => controller.abort();
  }, [apiClient, principalKey, reloadNonce]);

  const handleOperatorLookup = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleaned = lookupId.trim();
    if (!cleaned) {
      return;
    }
    void navigate(`/agents/${encodeURIComponent(cleaned)}`);
  };

  const columns: readonly DataColumn<AgentProfileResponse>[] = [
    {
      key: "agent_profile_id",
      header: "Profile",
      render: (row) => (
        <div className="gar-stack">
          <Link to={`/agents/${encodeURIComponent(row.agent_profile_id)}`}>
            <strong>{formatProfileLabel(row.agent_profile_id)}</strong>
          </Link>
          <span className="gar-field-help">
            <span className="gar-mono">{row.agent_profile_id}</span> · Active version: v{row.profile_version}
          </span>
        </div>
      ),
    },
    {
      key: "enabled",
      header: "Status",
      render: (row) => (
        <span
          className={`gar-status-badge ${
            row.enabled ? "gar-status-ready" : "gar-status-error"
          }`}
        >
          {row.enabled ? "ENABLED" : "DISABLED"}
        </span>
      ),
    },
    {
      key: "capabilities",
      header: "Registered capabilities",
      render: (row) => (
        <span className="gar-mono">{row.capabilities.join(", ")}</span>
      ),
    },
    {
      key: "refs",
      header: "Model & policy",
      render: (row) => (
        <div className="gar-stack">
          <span>Model: {row.model_ref}</span>
          <span className="gar-field-help">Policy: {row.policy_bundle_ref}</span>
        </div>
      ),
    },
    {
      key: "budget",
      header: "P0 Budgets",
      render: (row) => (
        <span className="gar-field-help">
          {row.budget.max_model_turns} turns · {row.budget.max_action_proposals}{" "}
          proposals
        </span>
      ),
    },
    {
      key: "inspect",
      header: "Inspect",
      render: (row) => (
        <Link to={`/agents/${encodeURIComponent(row.agent_profile_id)}`}>
          {isOperator ? "Manage lifecycle" : "Inspect metadata"}
        </Link>
      ),
    },
  ];

  return (
    <>
      <div className="gar-page-header">
        <div>
          <h1>Agents</h1>
          <p className="gar-page-intro">
            Registered agent profile catalog scoped to the active caller.
            Operators may inspect immutable versions, draft new versions, run
            gated activation, or revoke profiles.
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            setStatus("loading");
            setReloadNonce((n) => n + 1);
          }}
        >
          Refresh catalog
        </Button>
      </div>

      <MetricSummaryStrip
        label="Agent catalog summary from active backend response"
        items={[
          {
            id: "visible-profiles",
            label: "Visible profiles",
            value: status === "ready" ? agents.length : "—",
            hint: "Returned by GET /v1/agents",
            tone: "accent",
            icon: <Bot size={16} />,
          },
          {
            id: "enabled-profiles",
            label: "Enabled",
            value:
              status === "ready" ? agents.filter((a) => a.enabled).length : "—",
            hint: "Available for new runs",
            tone: "ready",
            icon: <CheckCircle2 size={16} />,
          },
          {
            id: "capability-grants",
            label: "Total capabilities",
            value:
              status === "ready"
                ? agents.reduce((acc, a) => acc + a.capabilities.length, 0)
                : "—",
            hint: "Across visible profiles",
            tone: "neutral",
            icon: <Wrench size={16} />,
          },
        ]}
      />

      <Panel
        title="Active agent profile catalog"
        subtitle="Metadata returned by GET /v1/agents. Policy editor and broad discovery remain deferred."
      >
        {status === "loading" ? (
          <StatusNotice
            state="loading"
            title="Loading agent catalog"
            message="Fetching active enabled profiles for caller role."
          />
        ) : null}

        {status === "error" && error ? (
          <StatusNotice
            state="error"
            title={`Could not load agents (${error.code})`}
            message={`${error.message}${
              error.correlation_id ? ` · ${error.correlation_id}` : ""
            }`}
          />
        ) : null}

        {status === "ready" ? (
          <DataTable
            caption={`Active authorized agent profiles (${agents.length})`}
            columns={columns}
            rows={agents}
            rowKey={(a) => `${a.agent_profile_id}-v${a.profile_version}`}
            emptyFallback={
              <EmptyState
                title="No active profiles visible for active role"
                description="Approver-only personas cannot invoke requester profiles. Switch to a requester or operator persona, or look up a profile ID below as an operator."
              />
            }
          />
        ) : null}
      </Panel>

      {isOperator ? (
        <Panel
          title="Operator profile lookup & onboarding"
          subtitle="Open an existing, revoked, or new profile ID to inspect immutable versions or draft v1."
        >
          <form className="gar-row" onSubmit={handleOperatorLookup}>
            <TextField
              label="Profile ID"
              value={lookupId}
              onChange={(e) => setLookupId(e.target.value)}
              placeholder="expense_auditor"
              helpText="Lowercase letters, digits, underscores (3–64 chars)."
            />
            <Button type="submit" variant="secondary" disabled={!lookupId.trim()}>
              Open lifecycle view
            </Button>
          </form>
        </Panel>
      ) : null}
    </>
  );
}

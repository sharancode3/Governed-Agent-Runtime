import { Layers, RefreshCw, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type {
  ApiErrorDetail,
  InventoryAssetItem,
  InventoryListResponse,
  InventorySummaryResponse,
} from "../api/types";
import {
  Button,
  DataTable,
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
import { humanizeCodeLabel, riskTierTone } from "../utils/formatters";
import { formatTimestamp } from "../utils/runState";

const LIFECYCLE_OPTIONS = [
  { value: "", label: "All lifecycle states" },
  { value: "DISCOVERED", label: "Discovered" },
  { value: "ASSESSED", label: "Assessed" },
  { value: "ONBOARDED", label: "Onboarded" },
  { value: "ACTIVE", label: "ACTIVE" },
  { value: "SUSPENDED", label: "SUSPENDED" },
  { value: "RETIRED", label: "RETIRED" },
] as const;

const RISK_OPTIONS = [
  { value: "", label: "All risk tiers" },
  { value: "LOW", label: "LOW" },
  { value: "MEDIUM", label: "MEDIUM" },
  { value: "HIGH_CRITICAL", label: "HIGH_CRITICAL" },
] as const;

const DOMAIN_OPTIONS = [
  { value: "", label: "All domains" },
  { value: "finance", label: "finance" },
  { value: "procurement", label: "procurement" },
  { value: "hr", label: "hr" },
  { value: "customer_service", label: "customer_service" },
  { value: "software_engineering", label: "software_engineering" },
  { value: "knowledge_management", label: "knowledge_management" },
] as const;

export function InventoryPage() {
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";

  const [lifecycleState, setLifecycleState] = useState<string>("");
  const [riskTier, setRiskTier] = useState<string>("");
  const [domain, setDomain] = useState<string>("");
  const [search, setSearch] = useState<string>("");
  const [offset, setOffset] = useState<number>(0);
  const limit = 25;

  const [summary, setSummary] = useState<InventorySummaryResponse | null>(null);
  const [listResp, setListResp] = useState<InventoryListResponse | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      apiClient.getInventorySummary(controller.signal),
      apiClient.listInventoryAssets(
        {
          lifecycle_state: lifecycleState || undefined,
          risk_tier: riskTier || undefined,
          domain: domain || undefined,
          search: search.trim() || undefined,
          limit,
          offset,
        },
        controller.signal,
      ),
    ]).then(([sumRes, listRes]) => {
      if (controller.signal.aborted) {
        return;
      }
      if (sumRes.ok) {
        setSummary(sumRes.data);
      } else {
        setSummary(null);
      }
      if (!listRes.ok) {
        setListResp(null);
        setStatus("error");
        setError(listRes.error);
        return;
      }
      setListResp(listRes.data);
      setStatus("ready");
      setError(null);
    });
    return () => controller.abort();
  }, [apiClient, principalKey, lifecycleState, riskTier, domain, search, offset, reloadNonce]);

  const metrics: MetricSummaryItem[] = summary
    ? [
        {
          id: "inv-total",
          label: "Synthetic catalog total",
          value: summary.total_assets,
          hint: "Synthetic catalog · local seed",
          tone: "accent",
          icon: <Layers size={16} aria-hidden="true" />,
        },
        {
          id: "inv-onboarded",
          label: "Onboarded executable",
          value: summary.onboarded_executable_count,
          hint: "Pinned in agent registry",
          tone: "ready",
        },
        {
          id: "inv-missing",
          label: "Missing critical evidence",
          value: summary.missing_evidence_count,
          hint: "Conservative tier floor applied",
          tone: summary.missing_evidence_count > 0 ? "warn" : "ready",
          icon: <ShieldAlert size={16} aria-hidden="true" />,
        },
        {
          id: "inv-review",
          label: "Needs manual review",
          value: summary.requires_manual_review_count,
          hint: "Blocked from ACTIVE onboarding",
          tone: "neutral",
        },
      ]
    : [];

  const columns: readonly DataColumn<InventoryAssetItem>[] = [
    {
      key: "asset",
      header: "Asset & runtime boundary",
      render: (row) => (
        <div className="gar-stack">
          <Link className="gar-mono" to={`/inventory/${row.asset_id}`}>
            {row.display_name}
          </Link>
          <span className="gar-field-help">
            {row.asset_id} · Owner: {row.owner} · Env: {row.environment}
          </span>
          <span className="gar-field-help">
            {row.runtime_profile_id
              ? `ONBOARDED_RUNTIME (${row.runtime_profile_id})`
              : "OBSERVED_ONLY (non-executable catalog record)"}
          </span>
        </div>
      ),
    },
    {
      key: "provider",
      header: "Provider / model / domain",
      render: (row) => (
        <div className="gar-stack">
          <span>
            {row.provider} / <span className="gar-mono">{row.model_name}</span>
          </span>
          <span className="gar-field-help">
            Domain: {row.domain} · Criticality: {row.business_criticality} ·{" "}
            {row.permissions}
          </span>
        </div>
      ),
    },
    {
      key: "lifecycle",
      header: "Lifecycle & provenance",
      render: (row) => (
        <div className="gar-stack">
          <strong>{humanizeCodeLabel(row.lifecycle_state)}</strong>
          <span className="gar-field-help">
            Seen: {formatTimestamp(row.last_seen_at)} · Source:{" "}
            {humanizeCodeLabel(row.discovery_source)}
          </span>
          <span className="gar-field-help">
            Posture:{" "}
            <strong>
              {humanizeCodeLabel(
                row.guardrail_posture?.overall_status ?? "UNASSESSED",
              )}
            </strong>
            {row.guardrail_posture?.is_stale ? " (Stale)" : ""}
          </span>
        </div>
      ),
    },
    {
      key: "risk",
      header: "Explainable risk tier",
      render: (row) => {
        const tier = row.risk_assessment?.tier ?? "UNASSESSED";
        const flags = row.risk_assessment?.missing_evidence_flags ?? [];
        return (
          <div className="gar-stack">
            <StatusNotice
              state={riskTierTone(row.risk_assessment?.tier)}
              title={humanizeCodeLabel(tier)}
              message={
                flags.length > 0
                  ? `Missing evidence: ${flags.map(humanizeCodeLabel).join(", ")}`
                  : `Rule: ${row.risk_assessment?.rule_version ?? "none"}`
              }
            />
          </div>
        );
      },
    },
  ];

  const items = listResp?.assets ?? [];
  const total = listResp?.total ?? 0;

  return (
    <div className="gar-stack">
      <header className="gar-page-header">
        <div>
          <h1>Synthetic Fleet Inventory (~500 Assets)</h1>
          <p className="gar-page-intro">
            Deterministic synthetic heterogeneous catalog across six enterprise
            domains. Un-onboarded observed-only assets cannot execute governed runs;
            unknown owner, model, or permission metadata remains explicitly flagged as unknown.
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

      <MetricSummaryStrip label="Synthetic inventory summary" items={metrics} />

      <Panel
        title="Catalog filters"
        subtitle="Server-side PostgreSQL filtering and bounded pagination."
      >
        <div className="gar-filter-grid">
          <Select
            label="Lifecycle state"
            value={lifecycleState}
            onChange={(e) => {
              setLifecycleState(e.target.value);
              setOffset(0);
            }}
            options={[...LIFECYCLE_OPTIONS]}
          />
          <Select
            label="Risk tier"
            value={riskTier}
            onChange={(e) => {
              setRiskTier(e.target.value);
              setOffset(0);
            }}
            options={[...RISK_OPTIONS]}
          />
          <Select
            label="Enterprise domain"
            value={domain}
            onChange={(e) => {
              setDomain(e.target.value);
              setOffset(0);
            }}
            options={[...DOMAIN_OPTIONS]}
          />
          <TextField
            label="Search name, ID, owner, or model"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
            placeholder="e.g. finance, UNKNOWN, expense"
          />
        </div>
      </Panel>

      {status === "loading" ? (
        <StatusNotice
          state="loading"
          title="Loading inventory catalog"
          message="Querying /v1/inventory/agents with server-side filters."
        />
      ) : null}

      {error ? (
        <StatusNotice
          state="error"
          title={`Inventory access failed (${error.code})`}
          message={error.message}
        />
      ) : null}

      {status === "ready" ? (
        <Panel
          title={`Catalog records (${total} total matching)`}
          subtitle="Select any asset ID to inspect explainable risk rationale, controls, and onboarding gates."
          actions={
            <div className="gar-row">
              <Button
                variant="secondary"
                disabled={offset <= 0}
                onClick={() => setOffset(Math.max(0, offset - limit))}
              >
                Previous
              </Button>
              <Button
                variant="secondary"
                disabled={offset + limit >= total}
                onClick={() => setOffset(offset + limit)}
              >
                Next
              </Button>
            </div>
          }
        >
          <DataTable
            caption="Synthetic heterogeneous AI agent catalog"
            columns={columns}
            rows={items}
            rowKey={(r) => r.asset_id}
            emptyFallback={
              <EmptyState
                title="No matching catalog assets"
                description="Clear filters or seed the 500-agent synthetic catalog."
              />
            }
          />
        </Panel>
      ) : null}
    </div>
  );
}

import { AlertTriangle, CheckSquare, Clock } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type {
  ApiErrorDetail,
  ApprovalState,
  ApprovalSummaryItem,
} from "../api/types";
import {
  Button,
  DataTable,
  EmptyState,
  MetricSummaryStrip,
  Panel,
  Select,
  StatusNotice,
  type DataColumn,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import {
  ALL_APPROVAL_STATES,
  formatMinorCurrencyHint,
  getApprovalStateDescription,
  isApprovalPastExpiry,
} from "../utils/approvalState";
import { formatProfileLabel } from "../utils/formatters";
import { formatTimestamp } from "../utils/runState";

export function ApprovalsPage() {
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const hasApproverRole = activePrincipal?.roles.includes("approver") ?? true;

  const [statusFilter, setStatusFilter] = useState<ApprovalState>("PENDING");
  const [limit, setLimit] = useState<number>(20);
  const [offset, setOffset] = useState<number>(0);

  const [approvals, setApprovals] = useState<readonly ApprovalSummaryItem[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [loadStatus, setLoadStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  useEffect(() => {
    const controller = new AbortController();
    void apiClient
      .listApprovals({ status: statusFilter, limit, offset }, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) {
          return;
        }
        if (!res.ok) {
          setApprovals([]);
          setTotal(0);
          setLoadStatus("error");
          setError(res.error);
          return;
        }
        setApprovals(res.data.approvals);
        setTotal(res.data.total);
        setLoadStatus("ready");
        setError(null);
      });
    return () => controller.abort();
  }, [apiClient, principalKey, statusFilter, limit, offset, reloadNonce]);

  const columns: readonly DataColumn<ApprovalSummaryItem>[] = [
    {
      key: "approval_id",
      header: "Approval",
      render: (row) => (
        <div className="gar-stack">
          <Link
            to={`/approvals/${encodeURIComponent(row.approval_id)}`}
            className="gar-mono"
          >
            {row.approval_id}
          </Link>
          <span className="gar-field-help">Run: {row.run_id}</span>
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => {
        const meta = getApprovalStateDescription(row.status);
        const past = row.status === "PENDING" && isApprovalPastExpiry(row.expires_at);
        return (
          <div className="gar-stack">
            <span className={`gar-status-badge gar-status-${meta.tone}`}>
              {meta.label}
            </span>
            {past ? (
              <span className="gar-field-error">Expiry window elapsed</span>
            ) : null}
          </div>
        );
      },
    },
    {
      key: "action",
      header: "Proposed action",
      render: (row) => {
        const hint = formatMinorCurrencyHint(row.arguments);
        return (
          <div className="gar-stack">
            <span className="gar-mono">{row.tool}</span>
            {hint ? <span className="gar-field-help">{hint}</span> : null}
          </div>
        );
      },
    },
    {
      key: "requester",
      header: "Requester & profile",
      render: (row) => (
        <div className="gar-stack">
          <span>{row.requester_principal_id}</span>
          <span className="gar-field-help">
            {formatProfileLabel(row.agent_profile_id, row.agent_profile_version)} ·{" "}
            {row.reason_code ?? "—"}
          </span>
        </div>
      ),
    },
    {
      key: "expires_at",
      header: "Expires",
      render: (row) => (
        <time dateTime={row.expires_at}>{formatTimestamp(row.expires_at)}</time>
      ),
    },
    {
      key: "review",
      header: "Review",
      render: (row) => (
        <Link to={`/approvals/${encodeURIComponent(row.approval_id)}`}>
          Inspect exact action
        </Link>
      ),
    },
  ];

  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + approvals.length, total);

  return (
    <>
      <div className="gar-page-header">
        <div>
          <h1>Approvals</h1>
          <p className="gar-page-intro">
            Review human-approval requests within your authorized tenant scope.
            Pending requests have not executed; backend revalidation runs on
            every approval decision.
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            setLoadStatus("loading");
            setReloadNonce((n) => n + 1);
          }}
        >
          Refresh queue
        </Button>
      </div>

      {!hasApproverRole ? (
        <StatusNotice
          state="degraded"
          title="Active persona lacks approver role"
          message="The backend restricts approval queue inspection and decisions to principals with the approver role (for example mgr_901 or ops_001). Server authorization remains authoritative."
        />
      ) : null}

      {hasApproverRole ? (
        <MetricSummaryStrip
          label="Approval queue summary from active backend response"
          items={[
            {
              id: "queue-total",
              label: `Matching (${statusFilter})`,
              value: loadStatus === "ready" ? total : "—",
              hint: "Server-filtered tenant queue",
              tone: "accent",
              icon: <CheckSquare size={16} />,
            },
            {
              id: "page-count",
              label: "Shown on page",
              value: loadStatus === "ready" ? approvals.length : "—",
              hint: "Ready for inspection",
              tone: "neutral",
              icon: <Clock size={16} />,
            },
            {
              id: "past-expiry",
              label: "Past expiry (page)",
              value:
                loadStatus === "ready"
                  ? approvals.filter(
                      (a) =>
                        a.status === "PENDING" && isApprovalPastExpiry(a.expires_at),
                    ).length
                  : "—",
              hint: "Revalidation blocks expired approvals",
              tone: approvals.some(
                (a) => a.status === "PENDING" && isApprovalPastExpiry(a.expires_at),
              )
                ? "warn"
                : "neutral",
              icon: <AlertTriangle size={16} />,
            },
          ]}
        />
      ) : null}

      <Panel
        title="Approval queue"
        subtitle="Filtered and paginated server-side via GET /v1/approvals."
      >
        <div className="gar-stack">
          <div className="gar-filter-grid">
            <Select
              label="Approval status"
              value={statusFilter}
              onChange={(e) => {
                setLoadStatus("loading");
                setStatusFilter(e.target.value as ApprovalState);
                setOffset(0);
              }}
              options={ALL_APPROVAL_STATES.map((st) => ({
                value: st,
                label: st,
              }))}
            />
            <Select
              label="Page size"
              value={String(limit)}
              onChange={(e) => {
                setLoadStatus("loading");
                setLimit(Number(e.target.value));
                setOffset(0);
              }}
              options={[
                { value: "10", label: "10 per page" },
                { value: "20", label: "20 per page" },
                { value: "50", label: "50 per page" },
              ]}
            />
          </div>

          {loadStatus === "loading" ? (
            <StatusNotice
              state="loading"
              title="Loading approvals queue"
              message="Fetching approvals from FastAPI."
            />
          ) : null}

          {loadStatus === "error" && error ? (
            <StatusNotice
              state="error"
              title={`Could not load approvals (${error.code})`}
              message={`${error.message}${
                error.correlation_id ? ` · Correlation ID: ${error.correlation_id}` : ""
              }`}
            />
          ) : null}

          {loadStatus === "ready" ? (
            <>
              <DataTable
                caption={`Approvals (${pageStart}–${pageEnd} of ${total})`}
                columns={columns}
                rows={approvals}
                rowKey={(a) => a.approval_id}
                emptyFallback={
                  <EmptyState
                    title={`No ${statusFilter.toLowerCase()} approvals`}
                    description="No approvals in your tenant scope currently match this status filter."
                    action={
                      <Link className="gar-btn gar-btn-secondary" to="/runs">
                        View Runs
                      </Link>
                    }
                  />
                }
              />

              <div className="gar-row">
                <span className="gar-field-help">
                  Showing {pageStart}–{pageEnd} of {total} approvals
                </span>
                <Button
                  variant="secondary"
                  disabled={offset === 0}
                  onClick={() => {
                    setLoadStatus("loading");
                    setOffset((o) => Math.max(0, o - limit));
                  }}
                >
                  Previous page
                </Button>
                <Button
                  variant="secondary"
                  disabled={offset + limit >= total}
                  onClick={() => {
                    setLoadStatus("loading");
                    setOffset((o) => o + limit);
                  }}
                >
                  Next page
                </Button>
              </div>
            </>
          ) : null}
        </div>
      </Panel>
    </>
  );
}

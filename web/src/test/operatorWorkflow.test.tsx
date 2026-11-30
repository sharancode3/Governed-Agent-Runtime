import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { GarApiClient } from "../api/client";
import { AgentDetailPage } from "../pages/AgentDetailPage";
import { AgentsPage } from "../pages/AgentsPage";
import { RecoveryPage } from "../pages/RecoveryPage";
import { ScorecardPage } from "../pages/ScorecardPage";
import { TestProviders } from "./TestProviders";
import {
  SEED_AGENT_ASSISTANT,
  SEED_AGENT_READER,
  createJsonResponse,
  makeActionDetail,
  makeProfileVersion,
  makeScorecard,
  requestUrl,
} from "./fixtures";

describe("Operator workspace (Agents, Recovery, Scorecard)", () => {
  it("hides operator lifecycle controls for non-operators and renders draft/activate/revoke gates for operators", async () => {
    const user = userEvent.setup();
    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input, init) => {
      const url = requestUrl(input);
      if (url.endsWith("/v1/agents")) {
        return Promise.resolve(
          createJsonResponse({ agents: [SEED_AGENT_READER, SEED_AGENT_ASSISTANT] }),
        );
      }
      if (url.endsWith("/v1/agents/expense_assistant")) {
        return Promise.resolve(createJsonResponse(SEED_AGENT_ASSISTANT));
      }
      if (url.endsWith("/v1/admin/agents/expense_assistant/versions") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(
          createJsonResponse({
            agent_profile_id: "expense_assistant",
            versions: [
              makeProfileVersion({ profile_version: 1, lifecycle_state: "SUPERSEDED", is_active: false }),
              makeProfileVersion({ profile_version: 2, lifecycle_state: "ACTIVE", is_active: true }),
              makeProfileVersion({
                profile_version: 3,
                lifecycle_state: "DRAFT",
                is_active: false,
                enabled: true,
              }),
            ],
            lifecycle_events: [],
          }),
        );
      }
      if (url.endsWith("/v1/admin/agents/expense_assistant/versions/3/activate")) {
        return Promise.resolve(
          createJsonResponse(
            {
              error: {
                code: "CONFLICT",
                message: "Activation gate rejected at CAND-03-expense.read_claims",
                correlation_id: "corr_act_rej",
              },
            },
            409,
          ),
        );
      }
      return Promise.resolve(createJsonResponse({}, 404));
    });

    const client = new GarApiClient({ baseUrl: "", fetchImpl: fetchMock });

    // Non-operator sees catalog + role notice without lifecycle forms
    const nonOp = render(
      <TestProviders
        apiClient={client}
        principalId="emp_101"
        initialEntries={["/agents/expense_assistant"]}
        routePath="/agents/:profileId"
        element={<AgentDetailPage />}
      />,
    );
    expect(
      await screen.findByText("Operator role required for version lifecycle actions"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Draft immutable version" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Revoke profile" })).not.toBeInTheDocument();
    nonOp.unmount();

    // Operator sees version table, activation rejection feedback, and confirmation-gated revocation
    render(
      <TestProviders
        apiClient={client}
        principalId="ops_001"
        initialEntries={["/agents/expense_assistant"]}
        routePath="/agents/:profileId"
        element={<AgentDetailPage />}
      />,
    );

    expect(await screen.findByText("SUPERSEDED")).toBeInTheDocument();
    expect(screen.getByText("ACTIVE")).toBeInTheDocument();
    expect(screen.getByText("DRAFT")).toBeInTheDocument();

    // Wildcard capabilities are never offered in draft controls
    expect(screen.queryByText(/\*/)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Activate v3" }));
    expect(await screen.findByText("Activation gate rejected (CONFLICT)")).toBeInTheDocument();

    // Revocation button remains disabled without >=3-char reason and explicit confirmation checkbox
    const revokeBtn = screen.getByRole("button", { name: "Revoke profile" });
    expect(revokeBtn).toBeDisabled();
    await user.type(screen.getByLabelText("Revocation reason (min 3 chars)"), "Audit hold");
    expect(revokeBtn).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /Confirm revoking profile/ }));
    expect(revokeBtn).toBeEnabled();

    // Agents list renders authorized profile metadata
    const listView = render(
      <TestProviders
        apiClient={client}
        principalId="ops_001"
        initialEntries={["/agents"]}
        routePath="/agents"
        element={<AgentsPage />}
      />,
    );
    expect(await listView.findByText("expense_reader")).toBeInTheDocument();
  });

  it("enforces read-only reconciliation (no blind retry) and evidence/reason validation in RecoveryPage", async () => {
    const user = userEvent.setup();
    let actionState: "OUTCOME_UNKNOWN" | "NEEDS_OPERATOR" | "FAILED" = "OUTCOME_UNKNOWN";
    let resolvePostedBody: string | null = null;

    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input, init) => {
      const url = requestUrl(input);
      if (url.includes("/v1/admin/actions")) {
        return Promise.resolve(createJsonResponse({ actions: [] }));
      }
      if (url.endsWith("/v1/actions/act_rec_001") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(createJsonResponse(makeActionDetail({ state: actionState })));
      }
      if (url.endsWith("/v1/actions/act_rec_001/reconcile")) {
        actionState = "NEEDS_OPERATOR";
        return Promise.resolve(
          createJsonResponse({
            action_id: "act_rec_001",
            run_id: "run_rec_001",
            action_state: "NEEDS_OPERATOR",
            run_state: "NEEDS_OPERATOR",
            reconciliation_outcome: "INCONCLUSIVE_ESCALATED",
            executions: [],
          }),
        );
      }
      if (url.endsWith("/v1/actions/act_rec_001/resolution")) {
        actionState = "FAILED";
        resolvePostedBody = typeof init?.body === "string" ? init.body : null;
        return Promise.resolve(
          createJsonResponse({
            resolution_id: "res_001",
            action_id: "act_rec_001",
            run_id: "run_rec_001",
            action_state: "FAILED",
            run_state: "FAILED",
            resolution: "EFFECT_ABSENT",
            evidence_ref: "erp-check-901",
            resolved_at: "2026-11-30T05:05:00Z",
          }),
        );
      }
      return Promise.resolve(createJsonResponse({}, 404));
    });

    const client = new GarApiClient({ baseUrl: "", fetchImpl: fetchMock });
    render(
      <TestProviders
        apiClient={client}
        principalId="ops_001"
        initialEntries={["/actions/act_rec_001"]}
        routePath="/actions/:actionId"
        element={<RecoveryPage />}
      />,
    );

    expect(await screen.findByText("Action state: OUTCOME_UNKNOWN")).toBeInTheDocument();
    // Blind write retry must never be offered
    expect(screen.queryByRole("button", { name: /retry write|resubmit/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Run read-only reconciliation check" }));
    expect(await screen.findByText("Action state: NEEDS_OPERATOR")).toBeInTheDocument();

    const submitResolutionBtn = screen.getByRole("button", { name: "Submit manual resolution" });
    expect(submitResolutionBtn).toBeDisabled();

    await user.click(screen.getByRole("radio", { name: /EFFECT_ABSENT/ }));
    await user.type(screen.getByLabelText("Evidence reference (min 3 chars)"), "erp-check-901");
    await user.type(
      screen.getByLabelText("Verification reason (min 5 chars)"),
      "Confirmed no downstream entry matching idempotency key.",
    );
    expect(submitResolutionBtn).toBeDisabled();

    await user.click(screen.getByRole("checkbox", { name: /Confirm recording immutable resolution/ }));
    expect(submitResolutionBtn).toBeEnabled();

    await user.click(submitResolutionBtn);
    await waitFor(() => {
      expect(resolvePostedBody).not.toBeNull();
    });
    expect(await screen.findByText(/Manual resolution saved \(res_001\)/)).toBeInTheDocument();
  });

  it("renders scorecard null/unmeasured metrics, small-sample disclosures, and safe HTML escaping", async () => {
    const hostileDisclosure = "<script>alert('score')</script>Small n=2 sample";
    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input) => {
      if (requestUrl(input).includes("/v1/admin/scorecard")) {
        const scorecard = makeScorecard({
          runtime_telemetry_by_profile: [
            {
              ...makeScorecard().runtime_telemetry_by_profile[0]!,
              small_sample_disclosure: hostileDisclosure,
            },
          ],
        });
        return Promise.resolve(createJsonResponse(scorecard));
      }
      return Promise.resolve(createJsonResponse({}, 404));
    });

    const client = new GarApiClient({ baseUrl: "", fetchImpl: fetchMock });
    const { container } = render(
      <TestProviders
        apiClient={client}
        principalId="ops_001"
        initialEntries={["/operations/scorecard"]}
        routePath="/operations/scorecard"
        element={<ScorecardPage />}
      />,
    );

    expect(await screen.findByText("expense_reader@v1")).toBeInTheDocument();
    expect(screen.getAllByText(/null \(unmeasured\)/).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(hostileDisclosure)).toBeInTheDocument();
    expect(screen.getByText("eval_seed_001")).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
  });
});

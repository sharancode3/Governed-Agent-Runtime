import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { GarApiClient } from "../api/client";
import { ApprovalDetailPage } from "../pages/ApprovalDetailPage";
import { ApprovalsPage } from "../pages/ApprovalsPage";
import { TestProviders } from "./TestProviders";
import {
  PAST_ISO,
  createJsonResponse,
  makeApproval,
  requestUrl,
} from "./fixtures";

describe("ApprovalsPage and ApprovalDetailPage workflows", () => {
  it("shows non-approver role guidance and renders exact action fields cleanly", async () => {
    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input) => {
      const url = requestUrl(input);
      if (url.includes("/v1/approvals")) {
        return Promise.resolve(
          createJsonResponse(
            {
              error: {
                code: "FORBIDDEN",
                message: "Approver role required.",
                correlation_id: "corr_apr_403",
              },
            },
            403,
          ),
        );
      }
      return Promise.resolve(createJsonResponse({}, 404));
    });

    const client = new GarApiClient({ baseUrl: "", fetchImpl: fetchMock });
    render(
      <TestProviders
        apiClient={client}
        principalId="emp_101"
        initialEntries={["/approvals"]}
        routePath="/approvals"
        element={<ApprovalsPage />}
      />,
    );

    expect(
      await screen.findByText("Active persona lacks approver role"),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(/Could not load approvals \(FORBIDDEN\)/),
    ).toBeInTheDocument();
  });

  it("displays normalized action metadata, prevents duplicate decision submission, and distinguishes approval from execution", async () => {
    const user = userEvent.setup();
    let resolveDecision: ((value: Response) => void) | undefined;
    let decideCount = 0;

    const xssComment = "<img src=x onerror=alert(99)>";
    const pendingApr = makeApproval({
      approval_id: "apr_review_1",
      requester_principal_id: "emp_101",
      target: { claim_id: "claim_demo_001", untrusted_label: xssComment },
      arguments: { amount_minor: 45000, currency: "INR" },
      action_digest: "sha256_exact_action_digest",
      reason_code: "REQUIRE_APPROVAL",
      resource_version: "v1",
    });

    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input, init) => {
      const url = requestUrl(input);
      if (url.endsWith("/v1/approvals/apr_review_1") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(createJsonResponse(pendingApr));
      }
      if (url.includes("/v1/runs/run_test_001")) {
        return Promise.resolve(
          createJsonResponse(
            {
              error: {
                code: "FORBIDDEN",
                message: "Scoped to requester or operator",
                correlation_id: "corr_run_403",
              },
            },
            403,
          ),
        );
      }
      if (url.endsWith("/v1/approvals/apr_review_1/decision") && init?.method === "POST") {
        decideCount += 1;
        return new Promise<Response>((resolve) => {
          resolveDecision = resolve;
        });
      }
      return Promise.resolve(createJsonResponse({}, 404));
    });

    const client = new GarApiClient({ baseUrl: "", fetchImpl: fetchMock });
    const { container } = render(
      <TestProviders
        apiClient={client}
        principalId="mgr_901"
        initialEntries={["/approvals/apr_review_1"]}
        routePath="/approvals/:approvalId"
        element={<ApprovalDetailPage />}
      />,
    );

    expect(await screen.findByText("Exact action normalized by backend")).toBeInTheDocument();
    expect(screen.getByText("expense.submit_claim")).toBeInTheDocument();
    expect(screen.getByText("sha256_exact_action_digest")).toBeInTheDocument();
    expect(screen.getByText(/45000 minor units \(450\.00 INR\)/)).toBeInTheDocument();
    expect(screen.getByText(xssComment)).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();

    // Radio options start unselected and Submit button is disabled
    const submitBtn = screen.getByRole("button", { name: "Submit decision" });
    expect(submitBtn).toBeDisabled();

    await user.click(screen.getByRole("radio", { name: /Approve exact normalized action/ }));
    expect(submitBtn).toBeEnabled();

    await user.click(submitBtn);
    await waitFor(() => {
      expect(decideCount).toBe(1);
    });
    expect(screen.getByRole("button", { name: "Recording decision..." })).toBeDisabled();

    // Backend accepts APPROVED decision while downstream execution ends OUTCOME_UNKNOWN
    expect(resolveDecision).toBeDefined();
    resolveDecision!(
      createJsonResponse({
        approval_id: "apr_review_1",
        approval_state: "APPROVED",
        run_id: "run_test_001",
        action_state: "OUTCOME_UNKNOWN",
        replayed: false,
      }),
    );

    expect(await screen.findByText("Decision recorded (APPROVED)")).toBeInTheDocument();
    expect(
      screen.getByText(
        /Decision recorded \(APPROVED\); current backend action state is OUTCOME_UNKNOWN\. Check run status to confirm execution completion\./,
      ),
    ).toBeInTheDocument();
  });

  it("shows expired approval warning, surfaces APPROVAL_EXPIRED conflicts, and blocks self-approval UI", async () => {
    const user = userEvent.setup();
    const expiredApr = makeApproval({
      approval_id: "apr_exp_1",
      requester_principal_id: "emp_101",
      expires_at: PAST_ISO,
    });

    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input, init) => {
      const url = requestUrl(input);
      if (url.endsWith("/v1/approvals/apr_exp_1") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(createJsonResponse(expiredApr));
      }
      if (url.includes("/v1/runs/")) {
        return Promise.resolve(
          createJsonResponse({ error: { code: "FORBIDDEN", message: "forbidden", correlation_id: "c1" } }, 403),
        );
      }
      if (url.endsWith("/v1/approvals/apr_exp_1/decision") && init?.method === "POST") {
        return Promise.resolve(
          createJsonResponse(
            {
              error: {
                code: "APPROVAL_EXPIRED",
                message: "Approval expired before human decision could be applied.",
                correlation_id: "corr_exp_409",
              },
            },
            409,
          ),
        );
      }
      return Promise.resolve(createJsonResponse({}, 404));
    });

    const client = new GarApiClient({ baseUrl: "", fetchImpl: fetchMock });
    const { unmount } = render(
      <TestProviders
        apiClient={client}
        principalId="mgr_901"
        initialEntries={["/approvals/apr_exp_1"]}
        routePath="/approvals/:approvalId"
        element={<ApprovalDetailPage />}
      />,
    );

    expect(
      await screen.findByText("Approval expiry timestamp has passed"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: /Approve exact normalized action/ }));
    await user.click(screen.getByRole("button", { name: "Submit decision" }));

    expect(
      await screen.findByText("Decision could not be applied (APPROVAL_EXPIRED)"),
    ).toBeInTheDocument();
    expect(screen.getByText(/corr_exp_409/)).toBeInTheDocument();
    unmount();

    // Non-approver persona inspecting approval hides decision controls cleanly
    const nonApproverView = render(
      <TestProviders
        apiClient={client}
        principalId="emp_101"
        initialEntries={["/approvals/apr_exp_1"]}
        routePath="/approvals/:approvalId"
        element={<ApprovalDetailPage />}
      />,
    );
    expect(
      await screen.findByText("Decision controls hidden for non-approver persona"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Submit decision" })).not.toBeInTheDocument();
    nonApproverView.unmount();

    // Approver inspecting an approval they requested themselves sees self-approval guard
    const selfApr = makeApproval({
      approval_id: "apr_self_1",
      requester_principal_id: "mgr_901",
    });
    const selfClient = new GarApiClient({
      baseUrl: "",
      fetchImpl: vi.fn<typeof fetch>((input) => {
        if (requestUrl(input).endsWith("/v1/approvals/apr_self_1")) {
          return Promise.resolve(createJsonResponse(selfApr));
        }
        return Promise.resolve(createJsonResponse({ error: { code: "FORBIDDEN", message: "forbidden", correlation_id: "c2" } }, 403));
      }),
    });
    render(
      <TestProviders
        apiClient={selfClient}
        principalId="mgr_901"
        initialEntries={["/approvals/apr_self_1"]}
        routePath="/approvals/:approvalId"
        element={<ApprovalDetailPage />}
      />,
    );
    expect(await screen.findByText("Self-approval is forbidden")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Submit decision" })).not.toBeInTheDocument();
  });
});

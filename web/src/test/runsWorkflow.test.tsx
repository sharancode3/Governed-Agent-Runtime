import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GarApiClient } from "../api/client";
import type { CreateRunResponse } from "../api/types";
import { RunDetailPage } from "../pages/RunDetailPage";
import { RunsPage } from "../pages/RunsPage";
import { TestProviders } from "./TestProviders";
import {
  NOW_ISO,
  SEED_AGENT_ASSISTANT,
  SEED_AGENT_READER,
  createJsonResponse,
  makeAuditEvent,
  makeRunDetail,
  makeRunSummary,
  requestUrl,
} from "./fixtures";

describe("Requester RunsPage and RunDetailPage workflows", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders authorized profiles, supports server-side filters/pagination, and shows empty/error states", async () => {
    const user = userEvent.setup();
    const listRunsCalls: string[] = [];

    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input) => {
      const url = requestUrl(input);
      if (url.includes("/v1/agents")) {
        return Promise.resolve(
          createJsonResponse({ agents: [SEED_AGENT_READER, SEED_AGENT_ASSISTANT] }),
        );
      }
      if (url.includes("/v1/runs")) {
        listRunsCalls.push(url);
        if (url.includes("state=DENIED")) {
          return Promise.resolve(
            createJsonResponse({ total: 0, limit: 20, offset: 0, runs: [] }),
          );
        }
        return Promise.resolve(
          createJsonResponse({
            total: 25,
            limit: 20,
            offset: url.includes("offset=20") ? 20 : 0,
            runs: [
              makeRunSummary({
                run_id: url.includes("offset=20") ? "run_page_2" : "run_page_1",
                state: "WAITING_FOR_APPROVAL",
                pending_approval_id: "apr_waiting_1",
              }),
            ],
          }),
        );
      }
      return Promise.resolve(createJsonResponse({}, 404));
    });

    const client = new GarApiClient({ baseUrl: "", fetchImpl: fetchMock });
    render(
      <TestProviders
        apiClient={client}
        principalId="emp_101"
        initialEntries={["/runs"]}
        routePath="/runs"
        element={<RunsPage />}
      />,
    );

    expect(await screen.findByText("run_page_1")).toBeInTheDocument();
    expect(screen.getByText("A specific action is waiting for review.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review approval" })).toHaveAttribute(
      "href",
      "/approvals/apr_waiting_1",
    );

    await user.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText("run_page_2")).toBeInTheDocument();
    expect(listRunsCalls.some((u) => u.includes("offset=20"))).toBe(true);

    const stateSelect = screen.getByLabelText("Run state");
    await user.selectOptions(stateSelect, "DENIED");
    expect(
      await screen.findByText("No runs matched your scope and filters"),
    ).toBeInTheDocument();

    // Invalid date window triggers validation notice without issuing an invalid API call
    fireEvent.change(screen.getByLabelText("Created after (UTC date)"), {
      target: { value: "2026-12-05" },
    });
    await waitFor(() => {
      expect(listRunsCalls.some((u) => u.includes("created_after=2026-12-05"))).toBe(true);
    });
    const callsBeforeInvalidDate = listRunsCalls.length;
    fireEvent.change(screen.getByLabelText("Created before (UTC date)"), {
      target: { value: "2026-12-01" },
    });
    expect(await screen.findByText("Invalid date range")).toBeInTheDocument();
    expect(listRunsCalls.length).toBe(callsBeforeInvalidDate);
    expect(listRunsCalls.some((u) => u.includes("created_before=2026-12-01"))).toBe(false);
  });

  it("reuses exact Idempotency-Key only on explicit retry without automatic resubmission, then rotates after success", async () => {
    const user = userEvent.setup();
    const submittedKeys: string[] = [];
    let attempt = 0;

    const createdPayload: CreateRunResponse = {
      run_id: "run_created_retry",
      state: "WAITING_FOR_APPROVAL",
      agent_profile_id: "expense_reader",
      agent_profile_version: 1,
      policy_version: "demo-policy-1",
      build_version: "0.10.0",
      effective_model_ref: "scripted-deterministic-v1",
      created_at: NOW_ISO,
      status_url: "/v1/runs/run_created_retry",
    };

    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input, init) => {
      const url = requestUrl(input);
      if (url.includes("/v1/agents")) {
        return Promise.resolve(createJsonResponse({ agents: [SEED_AGENT_READER] }));
      }
      if (url.endsWith("/v1/runs") && init?.method === "POST") {
        const hdrs = new Headers(init.headers);
        submittedKeys.push(hdrs.get("Idempotency-Key") ?? "");
        attempt += 1;
        if (attempt === 1) {
          return Promise.resolve(
            createJsonResponse(
              {
                error: {
                  code: "DEPENDENCY_NOT_READY",
                  message: "PostgreSQL temporarily unavailable",
                  correlation_id: "corr_503",
                },
              },
              503,
            ),
          );
        }
        return Promise.resolve(createJsonResponse(createdPayload, 201));
      }
      return Promise.resolve(createJsonResponse({ total: 0, limit: 20, offset: 0, runs: [] }));
    });

    const client = new GarApiClient({ baseUrl: "", fetchImpl: fetchMock });
    render(
      <TestProviders
        apiClient={client}
        principalId="emp_101"
        initialEntries={["/runs"]}
        routePath="/runs"
        element={<RunsPage />}
      />,
    );

    const taskField = await screen.findByLabelText("Task");
    await user.type(taskField, "Prepare synthetic hotel receipt draft");
    await user.click(screen.getByRole("button", { name: "Create run" }));

    const retryBtn = await screen.findByRole("button", {
      name: "Retry same request (reuses idempotency key)",
    });
    // Must not auto-resubmit on 503 failure
    expect(submittedKeys).toHaveLength(1);

    await user.click(retryBtn);
    await waitFor(() => {
      expect(submittedKeys).toHaveLength(2);
    });
    expect(submittedKeys[0]).toBe(submittedKeys[1]);
    expect(await screen.findByText(/Run run_created_retry/)).toBeInTheDocument();

    // Subsequent distinct submission receives a fresh key
    await user.type(screen.getByLabelText("Task"), "Second task submission");
    await user.click(screen.getByRole("button", { name: "Create run" }));
    await waitFor(() => {
      expect(submittedKeys).toHaveLength(3);
    });
    expect(submittedKeys[2]).not.toBe(submittedKeys[1]);
  });

  it("polls non-terminal runs on bounded intervals, stops on terminal state, and escapes hostile HTML strings", async () => {
    vi.useFakeTimers();
    let getRunCount = 0;
    const xssPayload = "<script>window.__xss=1</script><img src=x onerror=alert(1)>";

    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input) => {
      const url = requestUrl(input);
      if (url.endsWith("/v1/runs/run_poll_1")) {
        getRunCount += 1;
        if (getRunCount === 1) {
          return Promise.resolve(
            createJsonResponse(
              makeRunDetail({
                run_id: "run_poll_1",
                state: "RUNNING",
                task_summary: xssPayload,
                finished_at: null,
              }),
            ),
          );
        }
        return Promise.resolve(
          createJsonResponse(
            makeRunDetail({
              run_id: "run_poll_1",
              state: "SUCCEEDED",
              task_summary: xssPayload,
            }),
          ),
        );
      }
      if (url.includes("/v1/runs/run_poll_1/events")) {
        return Promise.resolve(
          createJsonResponse({
            run_id: "run_poll_1",
            total: 1,
            limit: 50,
            offset: 0,
            events: [
              makeAuditEvent({
                run_id: "run_poll_1",
                details: { untrusted_note: xssPayload },
              }),
            ],
          }),
        );
      }
      return Promise.resolve(createJsonResponse({}, 404));
    });

    const client = new GarApiClient({ baseUrl: "", fetchImpl: fetchMock });
    const { container } = render(
      <TestProviders
        apiClient={client}
        principalId="emp_101"
        initialEntries={["/runs/run_poll_1"]}
        routePath="/runs/:runId"
        element={<RunDetailPage />}
      />,
    );

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(getRunCount).toBe(1);
    expect(screen.getByText("RUNNING")).toBeInTheDocument();

    // Advance one bounded polling interval (2000ms) -> transitions to SUCCEEDED
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2100);
    });
    expect(getRunCount).toBe(2);
    expect(screen.getByText("SUCCEEDED")).toBeInTheDocument();

    // Further timer advancement causes zero extra polls once terminal
    await act(async () => {
      await vi.advanceTimersByTimeAsync(20000);
    });
    expect(getRunCount).toBe(2);

    // Untrusted strings appear as inert text with zero executable script or img nodes
    expect(screen.getAllByText(xssPayload).length).toBeGreaterThanOrEqual(2);
    expect(container.querySelector("script, img")).toBeNull();
  });

  it("caps non-terminal polling at 15 cycles and displays explicit manual refresh state", async () => {
    vi.useFakeTimers();
    let getRunCount = 0;

    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input) => {
      const url = requestUrl(input);
      if (url.endsWith("/v1/runs/run_stuck_1")) {
        getRunCount += 1;
        return Promise.resolve(
          createJsonResponse(
            makeRunDetail({
              run_id: "run_stuck_1",
              state: "WAITING_FOR_APPROVAL",
              pending_approval_id: "apr_1",
              finished_at: null,
            }),
          ),
        );
      }
      if (url.includes("/events")) {
        return Promise.resolve(
          createJsonResponse({ run_id: "run_stuck_1", total: 0, limit: 50, offset: 0, events: [] }),
        );
      }
      return Promise.resolve(createJsonResponse({}, 404));
    });

    const client = new GarApiClient({ baseUrl: "", fetchImpl: fetchMock });
    render(
      <TestProviders
        apiClient={client}
        principalId="emp_101"
        initialEntries={["/runs/run_stuck_1"]}
        routePath="/runs/:runId"
        element={<RunDetailPage />}
      />,
    );

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(screen.getByText("A specific action is waiting for review.")).toBeInTheDocument();

    for (let i = 0; i < 16; i += 1) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(10100);
      });
    }

    expect(getRunCount).toBe(16); // initial load + 15 polls max
    expect(screen.getByText("Automatic polling stopped at cap")).toBeInTheDocument();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(30000);
    });
    expect(getRunCount).toBe(16);
  });
});

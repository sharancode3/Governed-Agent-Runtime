import { describe, expect, it, vi } from "vitest";
import { GarApiClient } from "../api/client";
import { createJsonResponse, requestUrl } from "./fixtures";

describe("GarApiClient", () => {
  it("serializes demo principal, correlation ID, idempotency key, and bounded query parameters", async () => {
    const captured: { url: string; init?: RequestInit }[] = [];
    const fetchMock: typeof fetch = vi.fn<typeof fetch>((input, init) => {
      const reqUrl = requestUrl(input);
      captured.push({ url: reqUrl, init });
      if (reqUrl.includes("/v1/runs") && init?.method === "POST") {
        return Promise.resolve(
          createJsonResponse(
            {
              run_id: "run_1",
              state: "SUCCEEDED",
              agent_profile_id: "expense_reader",
              agent_profile_version: 1,
              policy_version: "demo-policy-1",
              build_version: "0.10.0",
              effective_model_ref: "scripted-deterministic-v1",
              created_at: "2026-11-30T05:00:00Z",
              status_url: "/v1/runs/run_1",
            },
            201,
            { "X-Correlation-ID": "srv_corr_1" },
          ),
        );
      }
      return Promise.resolve(
        createJsonResponse({ total: 0, limit: 20, offset: 0, runs: [] }, 200),
      );
    });

    const client = new GarApiClient({
      baseUrl: "http://127.0.0.1:8000/",
      fetchImpl: fetchMock,
      getDevPrincipalHeader: () => "emp_101",
    });

    const createRes = await client.createRun(
      { task: "List claims", agent_profile_id: "expense_reader" },
      "run_idem_abc",
    );
    expect(createRes.ok).toBe(true);
    if (createRes.ok) {
      expect(createRes.status).toBe(201);
      expect(createRes.correlationId).toBe("srv_corr_1");
    }

    const postHeaders = new Headers(captured[0]?.init?.headers);
    expect(captured[0]?.url).toBe("http://127.0.0.1:8000/v1/runs");
    expect(postHeaders.get("X-GAR-Dev-Principal")).toBe("emp_101");
    expect(postHeaders.get("Idempotency-Key")).toBe("run_idem_abc");
    expect(postHeaders.get("X-Correlation-ID")).toMatch(/^ui_/);

    await client.listRuns({
      state: "WAITING_FOR_APPROVAL",
      agent_profile_id: "expense_assistant",
      limit: 10,
      offset: 20,
    });
    expect(captured[1]?.url).toBe(
      "http://127.0.0.1:8000/v1/runs?state=WAITING_FOR_APPROVAL&agent_profile_id=expense_assistant&limit=10&offset=20",
    );
  });

  it("maps structured ErrorEnvelope, 503 dependency failures, and network errors safely", async () => {
    const responses: Array<() => Promise<Response>> = [
      () =>
        Promise.resolve(
          createJsonResponse(
            {
              error: {
                code: "FORBIDDEN",
                message: "Operator role required.",
                correlation_id: "trace_403_abc",
              },
            },
            403,
          ),
        ),
      () => Promise.resolve(new Response("Service Unavailable", { status: 503 })),
      () => Promise.reject(new TypeError("Failed to fetch")),
      () =>
        Promise.resolve(
          createJsonResponse(
            {
              status: "not_ready",
              service: "gar-api",
              build_version: "0.10.0",
              dependencies: { postgres: "ready", opa: "unavailable" },
            },
            503,
          ),
        ),
    ];

    let idx = 0;
    const client = new GarApiClient({
      baseUrl: "",
      fetchImpl: vi.fn<typeof fetch>(() => {
        const next = responses[idx];
        idx += 1;
        if (!next) {
          return Promise.reject(new Error("Unexpected call"));
        }
        return next();
      }),
    });

    const forbidden = await client.listRecoveryActions();
    expect(forbidden).toEqual({
      ok: false,
      status: 403,
      error: {
        code: "FORBIDDEN",
        message: "Operator role required.",
        correlation_id: "trace_403_abc",
      },
    });

    const nonJson503 = await client.listAgents();
    expect(nonJson503.ok).toBe(false);
    if (!nonJson503.ok) {
      expect(nonJson503.status).toBe(503);
      expect(nonJson503.error.code).toBe("DEPENDENCY_NOT_READY");
    }

    const netErr = await client.listAgents();
    expect(netErr.ok).toBe(false);
    if (!netErr.ok) {
      expect(netErr.status).toBe(0);
      expect(netErr.error.code).toBe("NETWORK_ERROR");
      expect(netErr.error.correlation_id).toMatch(/^ui_/);
    }

    const readiness = await client.getHealthReady();
    expect(readiness.ok).toBe(true);
    if (readiness.ok) {
      expect(readiness.status).toBe(503);
      expect(readiness.data.dependencies.opa).toBe("unavailable");
    }
  });
});

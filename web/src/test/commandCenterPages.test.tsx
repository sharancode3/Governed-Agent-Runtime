import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { GarApiClient } from "../api/client";
import { CommandCenterOverviewPage } from "../pages/CommandCenterOverviewPage";
import { CostPage } from "../pages/CostPage";
import { EvaluationPage } from "../pages/EvaluationPage";
import { IncidentsPage } from "../pages/IncidentsPage";
import { InventoryPage } from "../pages/InventoryPage";
import { TestProviders } from "./TestProviders";

function toUrl(input: RequestInfo | URL): string {
  if (typeof input === "string") {
    return input;
  }
  if (input instanceof URL) {
    return input.toString();
  }
  return input.url;
}

function jsonResponse(payload: unknown, status = 200): Promise<Response> {
  return Promise.resolve(
    new Response(JSON.stringify(payload), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

describe("Phase 06 Command-Center UI views", () => {
  it("renders requester-scoped CommandCenterOverviewPage honestly without fabricated fleet numbers", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = toUrl(input);
      if (url.endsWith("/health/ready")) {
        return jsonResponse({
          status: "ready",
          service: "gar-api",
          build_version: "0.10.0",
          dependencies: { postgres: "ready", opa: "ready" },
        });
      }
      if (url.includes("/v1/runs")) {
        return jsonResponse({ total: 1, limit: 5, offset: 0, runs: [] });
      }
      return jsonResponse({ error: { code: "FORBIDDEN", message: "Forbidden", correlation_id: "c1" } }, 403);
    });

    const client = new GarApiClient({
      baseUrl: "",
      fetchImpl: fetchMock as unknown as typeof fetch,
      getDevPrincipalHeader: () => "emp_101",
    });

    render(
      <TestProviders
        apiClient={client}
        principalId="emp_101"
        initialEntries={["/overview"]}
        routePath="/overview"
        element={<CommandCenterOverviewPage />}
      />,
    );

    expect(
      await screen.findByText(/Requester scope active \(server-enforced RBAC\)/i),
    ).toBeInTheDocument();
  });

  it("renders synthetic 500-agent Fleet Inventory distinguishing OBSERVED_ONLY vs ONBOARDED_RUNTIME", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = toUrl(input);
      if (url.includes("/v1/inventory/summary")) {
        return jsonResponse({
          tenant_id: "tenant_demo",
          synthetic_only: true,
          discovery_disclaimer: "Deterministic synthetic seed",
          total_assets: 500,
          onboarded_executable_count: 2,
          requires_manual_review_count: 14,
          missing_evidence_count: 14,
          by_lifecycle: { DISCOVERED: 490 },
          by_risk_tier: { LOW: 100, MEDIUM: 250, HIGH_CRITICAL: 150 },
          by_domain: { finance: 90 },
          by_provider: { gemini: 120 },
          by_framework: { langgraph: 100 },
        });
      }
      return jsonResponse({
        total: 1,
        limit: 25,
        offset: 0,
        synthetic_only: true,
        assets: [
          {
            asset_id: "inv_unknown_1",
            tenant_id: "tenant_demo",
            display_name: "Shadow Finance Bot",
            owner: "UNKNOWN",
            purpose: "Unverified ledger helper",
            domain: "finance",
            business_criticality: "UNKNOWN",
            provider: "UNKNOWN",
            model_name: "UNKNOWN",
            model_version: "UNKNOWN",
            framework: "custom_sdk",
            tools_capabilities: [],
            data_sources: ["synthetic_claims"],
            data_sensitivity: "RESTRICTED",
            permissions: "UNKNOWN",
            permission_scope: "tenant_demo:unknown",
            environment: "staging",
            deployment_status: "STAGING",
            external_exposure: "INTERNAL_ONLY",
            side_effect_impact: "FINANCIAL_OR_ACCESS",
            discovery_source: "SYNTHETIC_FLEET_CATALOG_V1",
            is_synthetic: true,
            last_seen_at: "2026-11-30T10:00:00+00:00",
            lifecycle_state: "ASSESSED",
            runtime_profile_id: null,
            provenance: {},
            risk_assessment: {
              tier: "HIGH_CRITICAL",
              rule_version: "risk-rubric-v1",
              score: 90,
              rationale: ["Missing owner/provider triggers conservative Tier 3."],
              missing_evidence_flags: ["UNKNOWN_OWNER", "UNKNOWN_PROVIDER"],
              requires_manual_review: true,
              controls: {
                assessment_cadence: "EVERY_CHANGE",
                online_sampling_pct: 50,
                deployment_gate: "MANDATORY_RED_TEAM_AND_SIGNOFF",
                human_review_rule: "MANDATORY",
                containment_authority: "OPERATOR_REVOKE",
                fallback_policy: "SAFE_STOP",
                grants_runtime_permission: false,
              },
              evaluated_at: "2026-11-30T10:00:00+00:00",
            },
          },
        ],
      });
    });

    const client = new GarApiClient({
      baseUrl: "",
      fetchImpl: fetchMock as unknown as typeof fetch,
      getDevPrincipalHeader: () => "ops_001",
    });

    render(
      <TestProviders
        apiClient={client}
        principalId="ops_001"
        initialEntries={["/inventory"]}
        routePath="/inventory"
        element={<InventoryPage />}
      />,
    );

    expect(await screen.findByText(/Shadow Finance Bot/i)).toBeInTheDocument();
    expect(screen.getByText(/OBSERVED_ONLY \(non-executable catalog record\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Unknown Owner, Unknown Provider/i)).toBeInTheDocument();
  });

  it("separates offline deterministic runs from online advisory samples in EvaluationPage", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = toUrl(input);
      if (url.includes("/v1/evaluation/catalog")) {
        return jsonResponse({
          catalog_version: "gar-eval-catalog-v2.0",
          datasets: { frozen_p0_regression: { total: 25 } },
          metrics: [],
          risk_tier_schedules: { HIGH_CRITICAL: { online_sampling_pct: 50 } },
        });
      }
      if (url.includes("/v1/evaluation/runs")) {
        return jsonResponse({
          total: 1,
          runs: [
            {
              eval_run_id: "eval_p0_1",
              scenario_set_version: "p0-v1",
              agent_profile_id: "expense_assistant",
              agent_profile_version: 1,
              policy_version: "demo-policy-1",
              build_version: "0.10.0",
              model_ref: "scripted-deterministic-v1",
              sample_count: 25,
              summary: { passed_cases: 25, total_cases: 25, unauthorized_side_effects: 0 },
              created_at: "2026-11-30T10:00:00+00:00",
            },
          ],
        });
      }
      if (url.includes("/v1/evaluation/online-samples")) {
        return jsonResponse({
          total: 1,
          limit: 50,
          offset: 0,
          samples: [
            {
              sample_id: "osmp_1",
              eval_version: "gar-eval-catalog-v2.0",
              dataset_id: "online-sampled-v1",
              tenant_id: "tenant_demo",
              run_id: "run_1",
              agent_profile_id: "expense_assistant",
              agent_profile_version: 1,
              risk_tier: "HIGH_CRITICAL",
              sampling_rate_pct: 50,
              sampling_reason: "tier_3_sample",
              redacted_task_digest: "abc",
              redacted_outcome_summary: "SUCCEEDED",
              deterministic_oracle_passed: true,
              deterministic_signals: {},
              advisory_grader_ref: "ReferenceRuleTextGrader",
              advisory_groundedness_pct: null,
              advisory_relevance_pct: null,
              advisory_hallucination_flag: null,
              advisory_rationale: null,
              advisory_disagreement: false,
              grader_status: "GRADER_UNAVAILABLE",
              human_review_required: true,
              human_review_status: "PENDING",
              created_at: "2026-11-30T10:00:00+00:00",
              retention_expires_at: "2026-12-30T10:00:00+00:00",
            },
          ],
        });
      }
      return jsonResponse({ total: 0, limit: 5, offset: 0, runs: [] });
    });

    const client = new GarApiClient({
      baseUrl: "",
      fetchImpl: fetchMock as unknown as typeof fetch,
      getDevPrincipalHeader: () => "ops_001",
    });

    render(
      <TestProviders
        apiClient={client}
        principalId="ops_001"
        initialEntries={["/evaluation"]}
        routePath="/evaluation"
        element={<EvaluationPage />}
      />,
    );

    expect(await screen.findByText(/eval_p0_1/i)).toBeInTheDocument();
    expect(screen.getByText(/GRADER_UNAVAILABLE/i)).toBeInTheDocument();
    expect(screen.getByText(/null \(unmeasured\)/i)).toBeInTheDocument();
  });

  it("renders IncidentsPage with breakers & tier-restricted regional outage check, and CostPage with honest null costs and non-auto recommendations", async () => {
    const user = userEvent.setup();
    const incFetch = vi.fn((input: RequestInfo | URL) => {
      const url = toUrl(input);
      if (url.includes("/v1/resilience/breakers")) {
        return jsonResponse({
          breakers: [
            {
              dependency_name: "opa_pdp",
              state: "CLOSED",
              failure_count: 0,
              failure_threshold: 3,
              cooldown_seconds: 30,
              half_open_probe_in_flight: false,
              last_state_change_at: "2026-11-30T10:00:00+00:00",
              paused_by_operator: false,
            },
          ],
        });
      }
      if (url.includes("/v1/resilience/regional-outage")) {
        return jsonResponse({
          synthetic_simulation: true,
          outage_active: true,
          region_primary_state: "OPEN",
          risk_tier: "HIGH_CRITICAL",
          fallback_allowed: false,
          selected_model_ref: null,
          selected_route: "NONE",
          degrade_mode: "SAFE_STOP_HUMAN_TAKEOVER",
          requires_human_takeover: true,
          reason: "HIGH_CRITICAL blocks unapproved downgrade.",
          incident: null,
        });
      }
      return jsonResponse({ total: 0, limit: 50, offset: 0, incidents: [] });
    });

    const incClient = new GarApiClient({
      baseUrl: "",
      fetchImpl: incFetch as unknown as typeof fetch,
      getDevPrincipalHeader: () => "ops_001",
    });

    const { unmount } = render(
      <TestProviders
        apiClient={incClient}
        principalId="ops_001"
        initialEntries={["/incidents"]}
        routePath="/incidents"
        element={<IncidentsPage />}
      />,
    );

    expect(await screen.findByText("opa_pdp")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Simulate region_primary outage/i }));
    expect(await screen.findByText(/SAFE_STOP_HUMAN_TAKEOVER/i)).toBeInTheDocument();
    unmount();

    const costFetch = vi.fn((input: RequestInfo | URL) => {
      const url = toUrl(input);
      if (url.includes("/v1/cost/summary")) {
        return jsonResponse({
          tenant_id: "tenant_demo",
          items: [
            {
              agent_profile_id: "expense_reader",
              agent_profile_version: 1,
              run_count: 2,
              total_calls: 2,
              measured_token_calls: 0,
              unmeasured_token_calls: 2,
              token_coverage_ratio: 0,
              provider_reported_cost_calls: 0,
              estimated_cost_calls: 0,
              unknown_cost_calls: 2,
              cost_coverage_ratio: 0,
              provider_reported_cost_usd: null,
              estimated_cost_usd: null,
              pinned_price_versions: [],
              unknown_cost_reasons: ["MISSING_TOKEN_USAGE"],
              measured_latency_calls: 2,
              median_latency_ms: 4,
              p95_latency_ms: 5,
            },
          ],
          total: 1,
          limit: 50,
          offset: 0,
          total_runs: 2,
          total_calls: 2,
          provider_reported_cost_usd: null,
          estimated_cost_usd: null,
          unknown_cost_calls: 2,
          unmeasured_token_calls: 2,
          disclosures: ["Unknown pricing remains null."],
        });
      }
      if (url.includes("/v1/cost/pricing")) {
        return jsonResponse({ items: [], total: 0, limit: 50, offset: 0 });
      }
      if (url.includes("/v1/cost/anomalies")) {
        return jsonResponse({ items: [], total: 0, limit: 25, offset: 0 });
      }
      return jsonResponse({
        total: 1,
        limit: 25,
        offset: 0,
        items: [
          {
            rec_id: "rec_1",
            tenant_id: "tenant_demo",
            agent_profile_id: "expense_reader",
            category: "RISK_TIER_OR_PRICING_HYGIENE",
            title: "Close usage observability gap",
            evidence_refs: ["usg_1"],
            sample_count: 2,
            observed_metrics: {},
            expected_effect: "Adds attribution without fabricating costs.",
            confidence_note: "Observed 2 calls.",
            uncertainty_note: "Requires human approval.",
            requires_human_approval: true,
            auto_applied: false,
            status: "PENDING_REVIEW",
            created_at: "2026-11-30T10:00:00+00:00",
          },
        ],
      });
    });

    const costClient = new GarApiClient({
      baseUrl: "",
      fetchImpl: costFetch as unknown as typeof fetch,
      getDevPrincipalHeader: () => "ops_001",
    });

    render(
      <TestProviders
        apiClient={costClient}
        principalId="ops_001"
        initialEntries={["/operations/cost"]}
        routePath="/operations/cost"
        element={<CostPage />}
      />,
    );

    expect(await screen.findAllByText(/null \(unpriced \/ unknown\)/i)).not.toHaveLength(0);
    expect(screen.getByText(/requires_human_approval=true · auto_applied=false/i)).toBeInTheDocument();
  });
});

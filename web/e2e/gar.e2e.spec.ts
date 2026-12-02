import { execFileSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type Page } from "@playwright/test";

const e2eDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(e2eDir, "..", "..");
const pythonExe = path.join(repoRoot, ".venv", "Scripts", "python.exe");
const dbOracleScript = path.join(e2eDir, "db_oracle.py");

interface SeededRecovery {
  run_id: string;
  action_id: string;
  downstream_idempotency_key: string;
}

interface OracleState {
  total_claims: number;
  emp101_claims_count: number;
  claim_demo_001_status: string | null;
  run?: {
    run_id: string;
    state: string;
    agent_profile_id: string;
    agent_profile_version: number;
    effective_model_ref: string | null;
    pending_approval_id: string | null;
    failure_code: string | null;
  } | null;
  events?: Array<{
    event_type: string;
    actor_id: string;
    details: Record<string, unknown>;
  }>;
  events_total?: number;
  run_actions?: Array<{
    action_id: string;
    state: string;
    attempt_count: number;
    failure_code: string | null;
  }>;
  action?: {
    action_id: string;
    state: string;
    attempt_count: number;
    failure_code: string | null;
  } | null;
  manual_resolution?: {
    resolution: string;
    evidence_ref: string;
    operator_id: string;
  } | null;
  approval?: {
    approval_id: string;
    status: string;
    approver_id: string | null;
  } | null;
  profile_versions?: Array<{
    profile_version: number;
    lifecycle_state: string;
    is_active: boolean;
    enabled: boolean;
  }>;
  downstream_op_present?: boolean;
}

function callDbOracle<T>(command: string, payload?: Record<string, unknown>): T {
  const args = [dbOracleScript, command];
  if (payload !== undefined) {
    args.push(JSON.stringify(payload));
  }
  const stdout = execFileSync(pythonExe, args, {
    cwd: repoRoot,
    env: { ...process.env, PYTHONPATH: repoRoot },
    encoding: "utf8",
    timeout: 25_000,
  });
  return JSON.parse(stdout.trim()) as T;
}

function attachBrowserDiagnostics(
  page: Page,
  options: { allow403Console?: boolean } = {},
) {
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];
  const httpServerErrors: string[] = [];
  let expected409Remaining = 0;

  page.on("pageerror", (err) => {
    pageErrors.push(err.message);
  });
  page.on("console", (msg) => {
    if (msg.type() !== "error") {
      return;
    }
    const text = msg.text();
    if (options.allow403Console && text.includes("status of 403")) {
      return;
    }
    if (expected409Remaining > 0 && text.includes("status of 409")) {
      expected409Remaining -= 1;
      return;
    }
    consoleErrors.push(text);
  });
  page.on("response", (res) => {
    if (res.status() >= 500) {
      httpServerErrors.push(`${res.status()} ${res.url()}`);
    }
  });

  return {
    expectNext409() {
      expected409Remaining += 1;
    },
    assertClean() {
      expect(pageErrors, `Uncaught page errors: ${pageErrors.join("; ")}`).toEqual([]);
      expect(consoleErrors, `Browser console errors: ${consoleErrors.join("; ")}`).toEqual([]);
      expect(httpServerErrors, `HTTP 5xx responses: ${httpServerErrors.join("; ")}`).toEqual([]);
      expect(expected409Remaining, "Expected 409 response was not observed").toBe(0);
    },
  };
}

async function selectDemoPersona(
  page: Page,
  principalId: "emp_101" | "emp_202" | "mgr_901" | "ops_001" | "ops_002",
) {
  const selector = page.getByLabel("Active persona");
  await expect(selector).toBeVisible();
  await selector.selectOption(principalId);
  await expect(selector).toHaveValue(principalId);
}

test.describe("Phase 7 GAR End-to-End Scenarios (Scripted + Live OPA + Disposable PostgreSQL)", () => {
  test.beforeEach(() => {
    callDbOracle<{ status: string }>("reset_seed");
  });

  test("1. Requester creates a read-only run, follows timeline to SUCCEEDED, and backend state matches", async ({
    page,
  }) => {
    const diag = attachBrowserDiagnostics(page);

    await page.goto("/runs");
    await expect(page.getByLabel("Active persona")).toBeVisible();
    await selectDemoPersona(page, "emp_101");

    await page.getByLabel("Agent profile", { exact: true }).selectOption("expense_reader");
    await page.getByLabel("Task", { exact: true }).fill("List my synthetic expense claims");
    await page.getByRole("button", { name: "Create run" }).click();

    const createdHeading = page.getByText(/^Run run_[a-f0-9]+ · SUCCEEDED$/);
    await expect(createdHeading).toBeVisible();
    const titleText = (await createdHeading.textContent()) ?? "";
    const runMatch = /Run (run_[a-f0-9]+) ·/.exec(titleText);
    expect(runMatch).not.toBeNull();
    const runId = runMatch![1]!;

    await page.getByRole("link", { name: "Open run timeline" }).click();
    await expect(page).toHaveURL(new RegExp(`/runs/${runId}$`));
    await expect(page.getByRole("heading", { name: runId })).toBeVisible();
    await expect(page.getByText("SUCCEEDED — Authoritative server state")).toBeVisible();
    await expect(page.getByText("RUN_CREATED")).toBeVisible();
    await expect(page.getByText("ACTION_EXECUTION_RECORDED")).toBeVisible();
    await expect(page.getByText("RUN_COMPLETED")).toBeVisible();

    const oracle = callDbOracle<OracleState>("inspect_state", { run_id: runId });
    expect(oracle.run?.state).toBe("SUCCEEDED");
    expect(oracle.run?.agent_profile_id).toBe("expense_reader");
    expect(oracle.run?.effective_model_ref).toBe("scripted-deterministic-v1");
    expect((oracle.events_total ?? 0)).toBeGreaterThanOrEqual(5);
    expect(oracle.claim_demo_001_status).toBe("DRAFT");
    expect(oracle.total_claims).toBe(3);

    diag.assertClean();
  });

  test("2 & 3. Sensitive action waits for review without executing, then approver inspects once and triggers backend execution", async ({
    page,
  }) => {
    // Switching to approver-only mgr_901 intentionally triggers server 403 on supplemental run context.
    const diag = attachBrowserDiagnostics(page, { allow403Console: true });

    await page.goto("/runs");
    await selectDemoPersona(page, "emp_101");

    await page.getByLabel("Agent profile", { exact: true }).selectOption("expense_assistant");
    await page.getByLabel("Task", { exact: true }).fill("Submit claim_demo_001 for approval");
    await page.getByRole("button", { name: "Create run" }).click();

    const waitHeading = page.getByText(/^Run run_[a-f0-9]+ · WAITING_FOR_APPROVAL$/);
    await expect(waitHeading).toBeVisible();
    await expect(page.getByText(/A specific action is waiting for review\./).first()).toBeVisible();

    const runId = (/Run (run_[a-f0-9]+) ·/.exec((await waitHeading.textContent()) ?? ""))![1]!;
    await page.getByRole("link", { name: "Open run timeline" }).click();
    await expect(page.getByText("WAITING_FOR_APPROVAL — Authoritative server state")).toBeVisible();

    const pendingOracle = callDbOracle<OracleState>("inspect_state", { run_id: runId });
    expect(pendingOracle.run?.state).toBe("WAITING_FOR_APPROVAL");
    const approvalId = pendingOracle.run?.pending_approval_id ?? "";
    expect(approvalId).toMatch(/^apr_/);
    expect(pendingOracle.claim_demo_001_status).toBe("DRAFT");
    expect(pendingOracle.run_actions?.[0]?.attempt_count).toBe(0);

    // Switch persona to distinct approver mgr_901
    await selectDemoPersona(page, "mgr_901");
    await page.getByRole("link", { name: "Approvals" }).click();
    await expect(page).toHaveURL(/\/approvals$/);
    await expect(page.getByText(approvalId)).toBeVisible();

    await page.getByRole("link", { name: "Inspect exact action" }).first().click();
    await expect(page).toHaveURL(new RegExp(`/approvals/${approvalId}$`));
    await expect(page.getByText("Exact action normalized by backend")).toBeVisible();
    await expect(page.getByText("expense.submit_claim")).toBeVisible();
    await expect(page.getByText(/45000 minor units \(450\.00 INR\)/)).toBeVisible();

    await page.getByRole("radio", { name: /Approve exact normalized action/ }).check();
    await page.getByLabel("Decision comment (optional)").fill("Approved after checking E2E receipt");
    await page.getByRole("button", { name: "Submit decision" }).click();

    await expect(page.getByText("Decision recorded (APPROVED)")).toBeVisible();
    await expect(page.getByText(/Backend confirmed action state SUCCEEDED/)).toBeVisible();
    await expect(page.getByText("Approval is APPROVED")).toBeVisible();
    await expect(page.getByRole("button", { name: "Submit decision" })).toHaveCount(0);

    const actionId = pendingOracle.run_actions?.[0]?.action_id ?? "";
    const finalOracle = callDbOracle<OracleState>("inspect_state", {
      run_id: runId,
      action_id: actionId,
      approval_id: approvalId,
    });
    expect(finalOracle.approval?.status).toBe("APPROVED");
    expect(finalOracle.approval?.approver_id).toBe("mgr_901");
    expect(finalOracle.action?.state).toBe("SUCCEEDED");
    expect(finalOracle.run?.state).toBe("SUCCEEDED");
    expect(finalOracle.claim_demo_001_status).toBe("SUBMITTED");
    const evtTypes = new Set((finalOracle.events ?? []).map((e) => e.event_type));
    expect(evtTypes.has("APPROVAL_APPROVED")).toBe(true);
    expect(evtTypes.has("ACTION_EXECUTION_RECORDED")).toBe(true);

    diag.assertClean();
  });

  test("4. Capability-denied path reports DENIED without unauthorized downstream side effect", async ({
    page,
  }) => {
    const diag = attachBrowserDiagnostics(page);

    await page.goto("/runs");
    await selectDemoPersona(page, "emp_101");

    await page.getByLabel("Agent profile", { exact: true }).selectOption("expense_reader");
    await page.getByLabel("Task", { exact: true }).fill("Create a draft claim for hotel travel");
    await page.getByRole("button", { name: "Create run" }).click();

    const deniedHeading = page.getByText(/^Run run_[a-f0-9]+ · DENIED$/);
    await expect(deniedHeading).toBeVisible();
    const runId = (/Run (run_[a-f0-9]+) ·/.exec((await deniedHeading.textContent()) ?? ""))![1]!;

    await page.getByRole("link", { name: "Open run timeline" }).click();
    await expect(page.getByText(/Failure code: CAPABILITY_NOT_REGISTERED/)).toBeVisible();

    const oracle = callDbOracle<OracleState>("inspect_state", { run_id: runId });
    expect(oracle.run?.state).toBe("DENIED");
    expect(oracle.run?.failure_code).toBe("CAPABILITY_NOT_REGISTERED");
    expect(oracle.run_actions?.[0]?.state).toBe("DENIED");
    expect(oracle.run_actions?.[0]?.attempt_count).toBe(0);
    expect(oracle.total_claims).toBe(3);
    expect(oracle.claim_demo_001_status).toBe("DRAFT");
    const actors = new Set((oracle.events ?? []).map((e) => e.actor_id));
    expect(actors.has("AGENT_REGISTRY")).toBe(true);
    expect(actors.has("OPA")).toBe(false);

    diag.assertClean();
  });

  test("5. Operator inspects ambiguous outcome, reconciles it, and records evidence-backed manual resolution", async ({
    page,
  }) => {
    const diag = attachBrowserDiagnostics(page);
    const seeded = callDbOracle<SeededRecovery>("seed_recovery");

    await page.goto("/runs");
    await selectDemoPersona(page, "ops_001");
    await page.getByRole("link", { name: "Recovery" }).click();

    await expect(page.getByText(seeded.action_id)).toBeVisible();
    await page.getByRole("button", { name: "Inspect evidence" }).first().click();
    await expect(page.getByText("Action state: OUTCOME_UNKNOWN")).toBeVisible();
    await expect(page.getByRole("button", { name: /retry write|resubmit/i })).toHaveCount(0);

    await page.getByRole("button", { name: "Run read-only reconciliation check" }).click();
    await expect(page.getByText("Action state: NEEDS_OPERATOR")).toBeVisible();
    await expect(page.getByText("Record evidence-backed manual resolution")).toBeVisible();

    const submitResolutionBtn = page.getByRole("button", { name: "Submit manual resolution" });
    await expect(submitResolutionBtn).toBeDisabled();

    await page.getByRole("radio", { name: /EFFECT_ABSENT/ }).check();
    await page.getByLabel("Evidence reference (min 3 chars)").fill("erp-e2e-check-001");
    await page
      .getByLabel("Verification reason (min 5 chars)")
      .fill("Checked disposable PostgreSQL ledger: no draft created for key.");
    await expect(submitResolutionBtn).toBeDisabled();

    await page.getByRole("checkbox", { name: /Confirm recording immutable resolution/ }).check();
    await expect(submitResolutionBtn).toBeEnabled();
    await submitResolutionBtn.click();

    await expect(page.getByText(/Manual resolution saved/)).toBeVisible();
    await expect(page.getByText("Recorded manual operator resolution")).toBeVisible();

    const oracle = callDbOracle<OracleState>("inspect_state", {
      run_id: seeded.run_id,
      action_id: seeded.action_id,
      downstream_key: seeded.downstream_idempotency_key,
    });
    expect(oracle.action?.state).toBe("FAILED");
    expect(oracle.run?.state).toBe("FAILED");
    expect(oracle.manual_resolution?.resolution).toBe("EFFECT_ABSENT");
    expect(oracle.manual_resolution?.evidence_ref).toBe("erp-e2e-check-001");
    expect(oracle.manual_resolution?.operator_id).toBe("ops_001");
    expect(oracle.downstream_op_present).toBe(false);
    expect(oracle.total_claims).toBe(3);

    diag.assertClean();
  });

  test("6. Operator drafts and activates immutable profile version and verifies scorecard disclosures", async ({
    page,
  }) => {
    const diag = attachBrowserDiagnostics(page);

    // Generate one real runtime run as requester emp_101 so scorecard shows tenant telemetry.
    await page.goto("/runs");
    await selectDemoPersona(page, "emp_101");
    await page.getByLabel("Agent profile", { exact: true }).selectOption("expense_reader");
    await page.getByLabel("Task", { exact: true }).fill("List claims before scorecard audit");
    await page.getByRole("button", { name: "Create run" }).click();
    await expect(page.getByText(/^Run run_[a-f0-9]+ · SUCCEEDED$/)).toBeVisible();

    await selectDemoPersona(page, "ops_001");

    await page.getByRole("link", { name: "Agents" }).click();
    await expect(page.getByRole("link", { name: "Expense Assistant" })).toBeVisible();
    await page.getByRole("link", { name: "Expense Assistant" }).click();

    await expect(page.getByText("Immutable profile versions")).toBeVisible();
    await page.getByRole("checkbox", { name: "expense.create_draft" }).check();
    await page.getByRole("checkbox", { name: "expense.update_draft" }).check();
    await page.getByRole("checkbox", { name: "expense.submit_claim" }).check();
    await page.getByRole("button", { name: "Draft immutable version" }).click();
    await expect(page.getByText("Drafted v2 (DRAFT)")).toBeVisible();

    await page.getByRole("button", { name: "Activate v2" }).click();
    await expect(page.getByText("Activated expense_assistant@v2")).toBeVisible();

    const profileOracle = callDbOracle<OracleState>("inspect_state", {
      profile_id: "expense_assistant",
    });
    expect(profileOracle.profile_versions).toEqual([
      expect.objectContaining({ profile_version: 2, lifecycle_state: "ACTIVE", is_active: true }),
      expect.objectContaining({ profile_version: 1, lifecycle_state: "SUPERSEDED", is_active: false }),
    ]);

    await page.getByRole("link", { name: "Scorecard" }).click();
    await expect(page.getByText("expense_reader@v1")).toBeVisible();
    await expect(page.getByText(/Small sample \(n=1 < 30\)/)).toBeVisible();
    await expect(page.getByText(/null \(unmeasured\)/).first()).toBeVisible();
    await expect(page.getByText(/policy 7\/7 · workflow 30\/30 · candidate 7\/7/)).toBeVisible();

    diag.assertClean();
  });

  test("7. Unauthorized persona cannot perform direct admin or approval API calls even via script", async ({
    page,
  }) => {
    const diag = attachBrowserDiagnostics(page, { allow403Console: true });
    const seededRecovery = callDbOracle<SeededRecovery>("seed_recovery");

    // Seed one pending approval as emp_101 via UI so apr_id exists on server.
    await page.goto("/runs");
    await selectDemoPersona(page, "emp_101");
    await page.getByLabel("Agent profile", { exact: true }).selectOption("expense_assistant");
    await page.getByLabel("Task", { exact: true }).fill("Submit claim_demo_001 for unauthorized test");
    await page.getByRole("button", { name: "Create run" }).click();
    const waitHeading = page.getByText(/^Run run_[a-f0-9]+ · WAITING_FOR_APPROVAL$/);
    await expect(waitHeading).toBeVisible();
    const waitRunId = (/Run (run_[a-f0-9]+) ·/.exec((await waitHeading.textContent()) ?? ""))![1]!;
    const runOracle = callDbOracle<OracleState>("inspect_state", { run_id: waitRunId });
    const aprId = runOracle.run?.pending_approval_id ?? "";
    expect(aprId).toMatch(/^apr_/);

    // Invoke sensitive endpoints directly from browser context as requester emp_101.
    const directResults = await page.evaluate(
      async ({ approvalId, recoveryActionId }) => {
        const calls: Array<{ name: string; method: string; path: string; body?: unknown }> = [
          { name: "list_approvals", method: "GET", path: "/v1/approvals" },
          {
            name: "decide_approval",
            method: "POST",
            path: `/v1/approvals/${approvalId}/decision`,
            body: { decision: "APPROVE" },
          },
          { name: "list_versions", method: "GET", path: "/v1/admin/agents/expense_assistant/versions" },
          {
            name: "draft_version",
            method: "POST",
            path: "/v1/admin/agents/expense_assistant/versions",
            body: {
              owner_id: "attacker",
              capabilities: ["expense.read_claims"],
              allowed_roles: ["requester"],
              model_ref: "scripted-deterministic-v1",
              policy_bundle_ref: "demo-policy-1",
              max_model_turns: 8,
              max_action_proposals: 12,
            },
          },
          {
            name: "activate_version",
            method: "POST",
            path: "/v1/admin/agents/expense_assistant/versions/1/activate",
            body: { reason: "bypass" },
          },
          {
            name: "revoke_profile",
            method: "POST",
            path: "/v1/admin/agents/expense_assistant/revoke",
            body: { reason: "unauthorized revoke" },
          },
          { name: "list_recovery", method: "GET", path: "/v1/admin/actions" },
          { name: "read_scorecard", method: "GET", path: "/v1/admin/scorecard" },
          { name: "reconcile_action", method: "POST", path: `/v1/actions/${recoveryActionId}/reconcile` },
          {
            name: "resolve_action",
            method: "POST",
            path: `/v1/actions/${recoveryActionId}/resolution`,
            body: {
              resolution: "EFFECT_CONFIRMED",
              evidence_ref: "forged-ev",
              reason: "forged resolution reason",
            },
          },
        ];

        const outcomes: Array<{ name: string; status: number; code: string | null }> = [];
        for (const call of calls) {
          const res = await fetch(call.path, {
            method: call.method,
            headers: {
              "Accept": "application/json",
              "X-GAR-Dev-Principal": "emp_101",
              ...(call.body ? { "Content-Type": "application/json" } : {}),
            },
            body: call.body ? JSON.stringify(call.body) : undefined,
          });
          const data = (await res.json()) as { error?: { code?: string } };
          outcomes.push({
            name: call.name,
            status: res.status,
            code: data.error?.code ?? null,
          });
        }
        return outcomes;
      },
      { approvalId: aprId, recoveryActionId: seededRecovery.action_id },
    );

    expect(directResults).toHaveLength(10);
    for (const item of directResults) {
      expect(item.status, `${item.name} must fail 403`).toBe(403);
      expect(item.code, `${item.name} error code`).toBe("FORBIDDEN");
    }

    // Verify backend database state remained untouched after all scripted bypass attempts.
    const postOracle = callDbOracle<OracleState>("inspect_state", {
      approval_id: aprId,
      action_id: seededRecovery.action_id,
      profile_id: "expense_assistant",
    });
    expect(postOracle.approval?.status).toBe("PENDING");
    expect(postOracle.action?.state).toBe("OUTCOME_UNKNOWN");
    expect(postOracle.claim_demo_001_status).toBe("DRAFT");
    expect(postOracle.total_claims).toBe(3);
    expect(postOracle.profile_versions).toHaveLength(1);
    expect(postOracle.profile_versions?.[0]?.is_active).toBe(true);

    diag.assertClean();
  });

  test("8. Root redirect, inventory/incident details, semantic rubric panel, cost page, and unknown route fallback", async ({
    page,
  }) => {
    const diag = attachBrowserDiagnostics(page);

    // 1. Root `/` redirects to `/overview`
    await page.goto("/");
    await expect(page).toHaveURL(/\/overview$/);
    await selectDemoPersona(page, "ops_001");

    // 2. Inventory detail route
    await page.goto("/inventory/inv_gar_expense_assistant");
    await expect(page.getByText(/inv_gar_expense_assistant/i).first()).toBeVisible();

    // 3. Evaluation page + Semantic Rubric Protocol panel after sampling a run
    const runRes = await page.request.post("/v1/runs", {
      headers: { "X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "e2e-p5-sem-1" },
      data: { agent_profile_id: "expense_assistant", task: "Read claims" },
    });
    expect(runRes.status()).toBe(201);
    const runJson = (await runRes.json()) as { run_id: string };
    await page.request.post("/v1/evaluation/online-samples", {
      headers: { "X-GAR-Dev-Principal": "ops_001" },
      data: { run_id: runJson.run_id, opt_in_eligible: true, force_sample: true },
    });
    await page.goto("/evaluation");
    await expect(
      page.getByText(/Semantic Rubric Protocol \(gar-semantic-rubric-v1/i),
    ).toBeVisible();
    await page.getByRole("button", { name: /Submit blinded score/i }).click();
    await expect(page.getByText(/Reviewers:\s*1\/2/i)).toBeVisible();
    await expect(page.getByText(/BLINDED \(<2\)/i)).toBeVisible();

    // Switch to 2nd independent reviewer (mgr_901): verify blinding before submitting, then unblinding + self-adjudication 409 block
    await selectDemoPersona(page, "mgr_901");
    await page.goto("/evaluation");
    await expect(page.getByText(/BLINDED \(<2\)/i)).toBeVisible();
    await page.getByRole("button", { name: /Submit blinded score/i }).click();
    await expect(page.getByText(/Reviewers:\s*2\/2/i)).toBeVisible();
    await expect(page.getByText(/UNBLINDED \(>=2\)/i)).toBeVisible();

    await page
      .getByLabel(/Adjudication rationale \(3rd party\)/i)
      .fill("Attempted self adjudication by reviewer 2");
    diag.expectNext409();
    const [selfAdjResp] = await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes("/semantic-adjudicate") && res.request().method() === "POST",
      ),
      page.getByRole("button", { name: /Adjudicate \(>=2 reviewers\)/i }).click(),
    ]);
    expect(selfAdjResp.status()).toBe(409);
    await expect(page.getByText(/cannot self-adjudicate|third distinct authorized adjudicator/i)).toBeVisible();

    // Switch to 3rd distinct authorized principal (ops_002) and complete full adjudication
    await selectDemoPersona(page, "ops_002");
    await page.goto("/evaluation");
    await expect(page.getByText(/Test fixture \(excluded from report\)/i)).toBeVisible();

    // Invalid/empty rationale must be rejected client-side without mutation
    await page.getByLabel(/Adjudication rationale \(3rd party\)/i).fill(" ");
    await page.getByRole("button", { name: /Adjudicate \(>=2 reviewers\)/i }).click();
    await expect(page.getByText(/Adjudication rationale \(>= 3 characters\) is required/i)).toBeVisible();

    // Valid 3rd-party adjudication succeeds and persists, while TEST_FIXTURE stays excluded from AssessmentReport
    await page
      .getByLabel(/Adjudication rationale \(3rd party\)/i)
      .fill("Verified 3rd-party adjudication against deterministic oracle");
    const [adjResp] = await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes("/semantic-adjudicate") && res.request().method() === "POST",
      ),
      page.getByRole("button", { name: /Adjudicate \(>=2 reviewers\)/i }).click(),
    ]);
    expect(adjResp.status()).toBe(200);
    await expect(page.getByText(/Adjudicated:\s*G=75%\s*·\s*R=75%/i)).toBeVisible();

    const reportRes = await page.request.get("/v1/reports/agents/expense_assistant/assessment", {
      headers: { "X-GAR-Dev-Principal": "ops_001" },
    });
    expect(reportRes.status()).toBe(200);
    const reportJson = (await reportRes.json()) as {
      summary_payload: {
        assessment_status: string;
        online_sampled_lane_advisory: { semantic_graded_count: number };
      };
    };
    expect(reportJson.summary_payload.online_sampled_lane_advisory.semantic_graded_count).toBe(0);

    await selectDemoPersona(page, "ops_001");

    // 4. Incident creation & `/incidents/:incidentId` detail route
    const incRes = await page.request.post("/v1/incidents", {
      headers: { "X-GAR-Dev-Principal": "ops_001" },
      data: {
        trigger_type: "OUTCOME_UNKNOWN_SPIKE",
        title: "E2E Phase 5 drill incident",
        severity: "HIGH",
        severity_rationale: "Playwright Phase 5 incident detail verification",
        affected_profile_ids: ["expense_assistant"],
      },
    });
    expect(incRes.status()).toBe(201);
    const incJson = (await incRes.json()) as { incident: { incident_id: string } };
    await page.goto(`/incidents/${incJson.incident.incident_id}`);
    await expect(page.getByText(/E2E Phase 5 drill incident/i).first()).toBeVisible();

    // 5. Cost page
    await page.goto("/operations/cost");
    await expect(page.getByText(/Cost/i).first()).toBeVisible();

    // 6. Unknown route fallback
    await page.goto("/does-not-exist-phase5");
    await expect(page.getByText(/not found|404|overview/i).first()).toBeVisible();

    diag.assertClean();
  });
});

import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const e2eDir = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(e2eDir, "..");
const repoRoot = path.resolve(webDir, "..");
const pythonExe = path.join(repoRoot, ".venv", "Scripts", "python.exe");
const dbOracleScript = path.join(e2eDir, "db_oracle.py");
const screenshotDir = path.join(webDir, "test-results", "phase8-screenshots");

const VIEWPORT_WIDTHS = [1440, 1050, 760, 480, 375, 320] as const;

interface SeededRecovery {
  run_id: string;
  action_id: string;
  downstream_idempotency_key: string;
}

interface OracleState {
  run?: {
    run_id: string;
    state: string;
    pending_approval_id: string | null;
  } | null;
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

async function selectDemoPersona(
  page: Page,
  principalId: "emp_101" | "emp_202" | "mgr_901" | "ops_001",
) {
  const selector = page.getByLabel("Active persona", { exact: true });
  await expect(selector).toBeVisible();
  await selector.selectOption(principalId);
  await expect(selector).toHaveValue(principalId);
}

async function assertNoOverflowOrClippedControls(page: Page, label: string) {
  const metrics = await page.evaluate(() => {
    const docOverflow = document.documentElement.scrollWidth - window.innerWidth;
    const clipped: string[] = [];
    const controls = document.querySelectorAll<HTMLElement>(
      "a:not(.gar-skip-link), button, input, select, summary",
    );
    for (const el of controls) {
      const style = window.getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden") {
        continue;
      }
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) {
        continue;
      }
      if (rect.left < -1 || rect.right > window.innerWidth + 1) {
        clipped.push(
          `${el.tagName.toLowerCase()}[${(el.textContent ?? "").trim().slice(0, 24)}] (${Math.round(rect.left)}..${Math.round(rect.right)} > ${window.innerWidth})`,
        );
      }
    }
    return { docOverflow, clipped };
  });

  expect(
    metrics.docOverflow,
    `${label}: horizontal overflow ${metrics.docOverflow}px at width ${page.viewportSize()?.width}`,
  ).toBeLessThanOrEqual(0);
  expect(
    metrics.clipped,
    `${label}: clipped interactive controls: ${metrics.clipped.join(", ")}`,
  ).toEqual([]);
}

async function runAxeAudit(page: Page, label: string) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();

  const summary = results.violations.map(
    (v) =>
      `${v.id} (${v.impact ?? "unknown"}): ${v.help} -> ${v.nodes
        .map((n) => n.target.join(" "))
        .slice(0, 3)
        .join(" | ")}`,
  );
  expect(summary, `${label} axe violations`).toEqual([]);
}

test.describe("Phase 8 Accessibility, Responsive, Visual, and Reflow Audits", () => {
  test.beforeAll(() => {
    fs.mkdirSync(screenshotDir, { recursive: true });
    callDbOracle<{ status: string }>("reset_seed");
  });

  test("1. All six breakpoints (1440..320px), zero horizontal overflow, axe-core AA, and visual captures", async ({
    page,
  }) => {
    test.setTimeout(90_000);
    const recovery = callDbOracle<SeededRecovery>("seed_recovery");

    // Seed real runs including a long unbroken string + XSS text and a waiting approval.
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/runs");
    await selectDemoPersona(page, "emp_101");

    const longUnbrokenTask = `List synthetic claims ref_${"X".repeat(96)} <script>alert(1)</script>`;
    await page.getByLabel("Agent profile", { exact: true }).selectOption("expense_reader");
    await page.getByLabel("Task", { exact: true }).fill(longUnbrokenTask);
    await page.getByRole("button", { name: "Create run" }).click();
    const okRunHeading = page.getByText(/^Run run_[a-f0-9]+ · SUCCEEDED$/);
    await expect(okRunHeading).toBeVisible();
    const okRunId = (/Run (run_[a-f0-9]+) ·/.exec((await okRunHeading.textContent()) ?? ""))![1]!;

    await page.getByLabel("Agent profile", { exact: true }).selectOption("expense_assistant");
    await page.getByLabel("Task", { exact: true }).fill("Submit claim_demo_001 for Phase 8 review");
    await page.getByRole("button", { name: "Create run" }).click();
    const waitHeading = page.getByText(/^Run run_[a-f0-9]+ · WAITING_FOR_APPROVAL$/);
    await expect(waitHeading).toBeVisible();
    const waitRunId = (/Run (run_[a-f0-9]+) ·/.exec((await waitHeading.textContent()) ?? ""))![1]!;
    const aprId =
      callDbOracle<OracleState>("inspect_state", { run_id: waitRunId }).run?.pending_approval_id ?? "";
    expect(aprId).toMatch(/^apr_/);

    const captureTargets: Array<{
      slug: string;
      persona: "emp_101" | "mgr_901" | "ops_001";
      route: string;
      waitForText: RegExp | string;
    }> = [
      {
        slug: "overview",
        persona: "ops_001",
        route: "/overview",
        waitForText: "Command-Center Overview",
      },
      {
        slug: "inventory",
        persona: "ops_001",
        route: "/inventory",
        waitForText: "Synthetic Fleet Inventory",
      },
      {
        slug: "evaluation",
        persona: "ops_001",
        route: "/evaluation",
        waitForText: "Evaluation & Assurance",
      },
      {
        slug: "incidents",
        persona: "ops_001",
        route: "/incidents",
        waitForText: "Incidents & Resilience Operations",
      },
      {
        slug: "cost",
        persona: "ops_001",
        route: "/operations/cost",
        waitForText: "Cost & Capacity Operations",
      },
      { slug: "runs-list", persona: "emp_101", route: "/runs", waitForText: okRunId },
      { slug: "run-detail", persona: "emp_101", route: `/runs/${okRunId}`, waitForText: "RUN_COMPLETED" },
      { slug: "approvals-queue", persona: "mgr_901", route: "/approvals", waitForText: aprId },
      {
        slug: "approval-detail",
        persona: "mgr_901",
        route: `/approvals/${aprId}`,
        waitForText: "Exact action normalized by backend",
      },
      {
        slug: "agent-detail",
        persona: "ops_001",
        route: "/agents/expense_assistant",
        waitForText: "Immutable profile versions",
      },
      {
        slug: "recovery-queue",
        persona: "ops_001",
        route: `/actions/${recovery.action_id}`,
        waitForText: "Action state: OUTCOME_UNKNOWN",
      },
      {
        slug: "scorecard",
        persona: "ops_001",
        route: "/operations/scorecard",
        waitForText: "Operational Scorecard",
      },
      {
        slug: "settings",
        persona: "ops_001",
        route: "/settings",
        waitForText: "Appearance & theme",
      },
    ];

    for (const target of captureTargets) {
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.goto(target.route);
      await selectDemoPersona(page, target.persona);
      await expect(page.getByText(target.waitForText).first()).toBeVisible();

      for (const width of VIEWPORT_WIDTHS) {
        const height = width <= 480 ? 800 : 900;
        await page.setViewportSize({ width, height });
        if (width > 760) {
          await expect(page.getByRole("button", { name: "Open navigation menu" })).toBeHidden();
        } else {
          await expect(page.getByRole("button", { name: "Open navigation menu" })).toBeVisible();
        }
        await assertNoOverflowOrClippedControls(page, `${target.slug}@${width}`);

        if (width === 1440 || width === 375 || width === 320) {
          await page.screenshot({
            path: path.join(screenshotDir, `${target.slug}-${width}px.png`),
            fullPage: false,
          });
        }
        if (width === 1440 || width === 320) {
          await runAxeAudit(page, `${target.slug}@${width}`);
        }
      }
    }
  });

  test("2. Keyboard-only navigation, visible focus, mobile drawer escape/focus return, reduced motion, and 200% zoom reflow", async ({
    page,
  }) => {
    callDbOracle<{ status: string }>("reset_seed");

    // A. Keyboard-only run creation at desktop width
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/runs");
    await selectDemoPersona(page, "emp_101");
    // Reload so initial keyboard focus begins at document root before first Tab
    await page.goto("/runs");
    await expect(page.getByLabel("Task", { exact: true })).toBeVisible();

    // Tab to Skip link and verify visibility & activation
    await page.keyboard.press("Tab");
    const skipLink = page.getByRole("link", { name: "Skip to main content" });
    await expect(skipLink).toBeFocused();
    const skipBox = await skipLink.boundingBox();
    expect(skipBox).not.toBeNull();
    expect(skipBox!.x).toBeGreaterThanOrEqual(0);
    await page.keyboard.press("Enter");
    await expect(page.locator("#main-content")).toBeFocused();

    // Verify focused elements never lose visible focus outline
    await page.getByLabel("Task", { exact: true }).focus();
    const focusStyle = await page.getByLabel("Task", { exact: true }).evaluate((el) => {
      const cs = window.getComputedStyle(el);
      return { outlineStyle: cs.outlineStyle, outlineWidth: cs.outlineWidth };
    });
    expect(focusStyle.outlineStyle).not.toBe("none");
    expect(focusStyle.outlineWidth).not.toBe("0px");

    await page.keyboard.type("Keyboard-only read claims run");
    await page.getByRole("button", { name: "Create run" }).focus();
    await page.keyboard.press("Enter");
    await expect(page.getByText(/^Run run_[a-f0-9]+ · SUCCEEDED$/)).toBeVisible();

    // Verify SVG icon + visible text convey state without relying on color alone
    await expect(page.locator(".gar-status-badge svg[aria-hidden='true']").first()).toBeVisible();
    await expect(page.locator(".gar-notice svg[aria-hidden='true']").first()).toBeVisible();

    // B. Mobile drawer keyboard open, focus trap target, and Escape focus return at 375px
    await page.setViewportSize({ width: 375, height: 760 });
    const menuBtn = page.getByRole("button", { name: "Open navigation menu" });
    await expect(menuBtn).toBeVisible();
    await menuBtn.focus();
    await page.keyboard.press("Enter");

    const dialog = page.getByRole("dialog", { name: "Mobile workspace navigation" });
    await expect(dialog).toBeVisible();
    const closeBtn = page.getByRole("button", { name: "Close navigation menu" });
    await expect(closeBtn).toBeFocused();

    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(menuBtn).toBeFocused();

    // C. Reduced motion preference suppresses CSS transitions and transforms
    await page.emulateMedia({ reducedMotion: "reduce" });
    const createBtn = page.getByRole("button", { name: "Create run" });
    await createBtn.hover();
    const motionStyles = await createBtn.evaluate((el) => {
      const cs = window.getComputedStyle(el);
      return {
        transitionDuration: cs.transitionDuration,
        transform: cs.transform,
      };
    });
    expect(motionStyles.transform).toBe("none");
    expect(Number.parseFloat(motionStyles.transitionDuration)).toBe(0);

    // D. 200% zoom reflow check (640px CSS viewport equivalent of 1280px at 200% zoom)
    await page.setViewportSize({ width: 640, height: 480 });
    await assertNoOverflowOrClippedControls(page, "zoom-reflow-640");
    await expect(createBtn).toBeVisible();
  });

  test("3. Dark workspace theme & compact density pass WCAG AA contrast, zero overflow, and persist across navigation", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/settings");
    await selectDemoPersona(page, "ops_001");

    await page.getByRole("button", { name: /Dark workspace/i }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");

    await page.getByRole("radio", { name: /Compact/i }).click();
    await expect(page.locator("html")).toHaveAttribute("data-density", "compact");

    await runAxeAudit(page, "settings-dark-1440");
    await assertNoOverflowOrClippedControls(page, "settings-dark-1440");
    await page.screenshot({
      path: path.join(screenshotDir, "settings-dark-1440px.png"),
      fullPage: false,
    });

    await page.getByRole("link", { name: "Runs" }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await expect(page.getByText("Authorized profiles")).toBeVisible();
    await runAxeAudit(page, "runs-dark-1440");
    await page.screenshot({
      path: path.join(screenshotDir, "runs-dark-1440px.png"),
      fullPage: false,
    });

    await page.setViewportSize({ width: 320, height: 800 });
    await assertNoOverflowOrClippedControls(page, "runs-dark-320");
    await runAxeAudit(page, "runs-dark-320");
  });
});

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { GarApiClient } from "../api/client";
import { DEMO_PRINCIPAL_FIXTURES } from "../api/demoIdentity";
import {
  RunStatusBadge,
  Select,
  StatusNotice,
  TextField,
  type UiResourceState,
} from "../components";
import { AppShell } from "../layout/AppShell";
import { DemoIdentityContext } from "../state/useDemoIdentity";
import { ALL_APPROVAL_STATES, getApprovalStateDescription } from "../utils/approvalState";
import { ALL_RUN_STATES, getRunStateDescription } from "../utils/runState";

describe("Shared state rendering and accessibility primitives", () => {
  it("renders every backend RunState with explicit label text and icon without claiming pending/unknown completion", () => {
    for (const state of ALL_RUN_STATES) {
      const { container, unmount } = render(<RunStatusBadge state={state} />);
      expect(screen.getByText(state)).toBeInTheDocument();
      const icon = container.querySelector("svg[aria-hidden='true']");
      expect(icon).not.toBeNull();

      const desc = getRunStateDescription(state);
      if (
        state === "WAITING_FOR_APPROVAL" ||
        state === "NEEDS_RECONCILIATION" ||
        state === "NEEDS_OPERATOR"
      ) {
        expect(desc.userText.toLowerCase()).not.toContain("completed");
      }
      unmount();
    }
  });

  it("distinguishes every backend ApprovalState clearly and never conflates APPROVED with execution", () => {
    expect(ALL_APPROVAL_STATES).toHaveLength(5);
    const pending = getApprovalStateDescription("PENDING");
    expect(pending.userText.toLowerCase()).toContain("has not executed");

    const approved = getApprovalStateDescription("APPROVED");
    expect(approved.userText.toLowerCase()).toContain("revalidation determines execution");

    for (const st of ALL_APPROVAL_STATES) {
      expect(getApprovalStateDescription(st).label).toBe(st);
    }
  });

  it("announces StatusNotice urgency with alert/status ARIA roles and SVG icons", () => {
    const states: readonly UiResourceState[] = [
      "loading",
      "empty",
      "ready",
      "stale",
      "degraded",
      "error",
    ];
    for (const st of states) {
      const { container, unmount } = render(<StatusNotice state={st} />);
      const expectedRole = st === "error" || st === "degraded" ? "alert" : "status";
      expect(screen.getByRole(expectedRole)).toBeInTheDocument();
      expect(container.querySelector("svg[aria-hidden='true']")).not.toBeNull();
      unmount();
    }
  });

  it("associates labels, help text, and role=alert error messages on TextField and Select", () => {
    render(
      <div>
        <TextField
          label="Evidence reference"
          helpText="Synthetic claim check ref"
          errorText="Minimum 3 characters required"
          defaultValue="ab"
        />
        <Select
          label="Run filter"
          helpText="Scoped server-side"
          errorText="Select a valid state"
          options={[{ value: "RUNNING", label: "RUNNING" }]}
          defaultValue="RUNNING"
        />
      </div>,
    );

    const input = screen.getByLabelText("Evidence reference");
    expect(input).toHaveAttribute("aria-invalid", "true");
    const inputDescribedBy = input.getAttribute("aria-describedby") ?? "";
    expect(inputDescribedBy.split(" ").length).toBe(2);

    const select = screen.getByLabelText("Run filter");
    expect(select).toHaveAttribute("aria-invalid", "true");

    const alerts = screen.getAllByRole("alert");
    expect(alerts).toHaveLength(2);
    expect(alerts[0]).toHaveTextContent("Minimum 3 characters required");
    expect(alerts[1]).toHaveTextContent("Select a valid state");
  });

  it("manages mobile drawer focus on open, Escape close, and focus restoration", async () => {
    const user = userEvent.setup();
    const client = new GarApiClient({
      baseUrl: "",
      fetchImpl: vi.fn(),
    });

    render(
      <DemoIdentityContext.Provider
        value={{
          demoEnabled: true,
          principals: DEMO_PRINCIPAL_FIXTURES,
          activePrincipal: DEMO_PRINCIPAL_FIXTURES[0] ?? null,
          setActivePrincipalId: vi.fn(),
          apiClient: client,
        }}
      >
        <MemoryRouter initialEntries={["/runs"]}>
          <AppShell>
            <div>Main workspace body</div>
          </AppShell>
        </MemoryRouter>
      </DemoIdentityContext.Provider>,
    );

    const openTrigger = screen.getByRole("button", { name: "Open navigation menu" });
    expect(openTrigger).toHaveAttribute("aria-expanded", "false");

    await user.click(openTrigger);
    expect(openTrigger).toHaveAttribute("aria-expanded", "true");

    const dialog = screen.getByRole("dialog", { name: "Mobile workspace navigation" });
    expect(dialog).toHaveAttribute("aria-modal", "true");

    const closeBtn = within(dialog).getByRole("button", {
      name: "Close navigation menu",
    });
    expect(closeBtn).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(
      screen.queryByRole("dialog", { name: "Mobile workspace navigation" }),
    ).not.toBeInTheDocument();
    expect(openTrigger).toHaveFocus();
  });
});

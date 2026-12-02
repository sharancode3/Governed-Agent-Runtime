import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { GarApiClient } from "../api/client";
import { SettingsPage } from "../pages/SettingsPage";
import { TestProviders } from "./TestProviders";

describe("SettingsPage and UI preferences", () => {
  beforeEach(() => {
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
    delete document.documentElement.dataset.density;
    delete document.documentElement.dataset.motion;
  });

  it("switches theme, density, motion, and auto-refresh cleanly and persists to localStorage", async () => {
    const user = userEvent.setup();
    const client = new GarApiClient({ baseUrl: "", fetchImpl: vi.fn() });

    render(
      <TestProviders
        apiClient={client}
        principalId="ops_001"
        initialEntries={["/settings"]}
        routePath="/settings"
        element={<SettingsPage />}
      />,
    );

    expect(
      screen.getByRole("heading", { name: "Settings" }),
    ).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(document.documentElement.dataset.density).toBe("comfortable");
    expect(document.documentElement.dataset.motion).toBe("system");

    await user.click(screen.getByRole("button", { name: /Dark workspace/i }));
    expect(document.documentElement.dataset.theme).toBe("dark");

    await user.click(screen.getByRole("radio", { name: /Compact/i }));
    expect(document.documentElement.dataset.density).toBe("compact");

    await user.click(
      screen.getByRole("radio", { name: /Always reduced motion/i }),
    );
    expect(document.documentElement.dataset.motion).toBe("reduced");

    const pollToggle = screen.getByRole("button", { name: "Enabled" });
    await user.click(pollToggle);
    expect(
      screen.getByRole("button", { name: "Manual only" }),
    ).toBeInTheDocument();

    const stored = JSON.parse(
      window.localStorage.getItem("gar.ui.preferences.v1") ?? "{}",
    ) as Record<string, unknown>;
    expect(stored).toEqual({
      themeMode: "dark",
      density: "compact",
      motionPreference: "reduced",
      autoRefreshRuns: false,
    });

    await user.click(screen.getByRole("button", { name: /Reset defaults/i }));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(document.documentElement.dataset.density).toBe("comfortable");
    expect(document.documentElement.dataset.motion).toBe("system");
    expect(
      screen.getByRole("button", { name: "Enabled" }),
    ).toBeInTheDocument();
  });
});

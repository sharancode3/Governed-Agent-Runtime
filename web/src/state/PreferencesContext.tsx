import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  DEFAULT_UI_PREFERENCES,
  PreferencesContext,
  type LayoutDensity,
  type MotionPreference,
  type PreferencesContextValue,
  type ResolvedTheme,
  type ThemeMode,
  type UiPreferences,
} from "./usePreferences";

const PREFERENCES_STORAGE_KEY = "gar.ui.preferences.v1";

function isThemeMode(value: unknown): value is ThemeMode {
  return value === "system" || value === "light" || value === "dark";
}

function isDensity(value: unknown): value is LayoutDensity {
  return value === "comfortable" || value === "compact";
}

function isMotionPreference(value: unknown): value is MotionPreference {
  return value === "system" || value === "reduced";
}

function readStoredPreferences(): UiPreferences {
  try {
    const raw = window.localStorage.getItem(PREFERENCES_STORAGE_KEY);
    if (!raw) {
      return DEFAULT_UI_PREFERENCES;
    }
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    return {
      themeMode: isThemeMode(parsed.themeMode)
        ? parsed.themeMode
        : DEFAULT_UI_PREFERENCES.themeMode,
      density: isDensity(parsed.density)
        ? parsed.density
        : DEFAULT_UI_PREFERENCES.density,
      motionPreference: isMotionPreference(parsed.motionPreference)
        ? parsed.motionPreference
        : DEFAULT_UI_PREFERENCES.motionPreference,
      autoRefreshRuns:
        typeof parsed.autoRefreshRuns === "boolean"
          ? parsed.autoRefreshRuns
          : DEFAULT_UI_PREFERENCES.autoRefreshRuns,
    };
  } catch {
    return DEFAULT_UI_PREFERENCES;
  }
}

function getSystemPrefersDark(): boolean {
  try {
    return (
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-color-scheme: dark)").matches
    );
  } catch {
    return false;
  }
}

export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [preferences, setPreferences] = useState<UiPreferences>(
    readStoredPreferences,
  );
  const [systemDark, setSystemDark] = useState<boolean>(getSystemPrefersDark);

  useEffect(() => {
    if (
      typeof window === "undefined" ||
      typeof window.matchMedia !== "function"
    ) {
      return;
    }
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const listener = (event: MediaQueryListEvent) => {
      setSystemDark(event.matches);
    };
    media.addEventListener("change", listener);
    return () => media.removeEventListener("change", listener);
  }, []);

  const resolvedTheme: ResolvedTheme =
    preferences.themeMode === "system"
      ? systemDark
        ? "dark"
        : "light"
      : preferences.themeMode;

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = resolvedTheme;
    root.dataset.density = preferences.density;
    root.dataset.motion = preferences.motionPreference;
    try {
      window.localStorage.setItem(
        PREFERENCES_STORAGE_KEY,
        JSON.stringify(preferences),
      );
    } catch {
      // Ignore storage quota or private-mode restrictions safely.
    }
  }, [preferences, resolvedTheme]);

  const setThemeMode = useCallback((themeMode: ThemeMode) => {
    setPreferences((prev) => ({ ...prev, themeMode }));
  }, []);

  const cycleThemeMode = useCallback(() => {
    setPreferences((prev) => {
      const next: ThemeMode =
        prev.themeMode === "system"
          ? "light"
          : prev.themeMode === "light"
            ? "dark"
            : "system";
      return { ...prev, themeMode: next };
    });
  }, []);

  const setDensity = useCallback((density: LayoutDensity) => {
    setPreferences((prev) => ({ ...prev, density }));
  }, []);

  const setMotionPreference = useCallback(
    (motionPreference: MotionPreference) => {
      setPreferences((prev) => ({ ...prev, motionPreference }));
    },
    [],
  );

  const setAutoRefreshRuns = useCallback((autoRefreshRuns: boolean) => {
    setPreferences((prev) => ({ ...prev, autoRefreshRuns }));
  }, []);

  const resetPreferences = useCallback(() => {
    setPreferences(DEFAULT_UI_PREFERENCES);
  }, []);

  const value = useMemo<PreferencesContextValue>(
    () => ({
      preferences,
      resolvedTheme,
      setThemeMode,
      cycleThemeMode,
      setDensity,
      setMotionPreference,
      setAutoRefreshRuns,
      resetPreferences,
    }),
    [
      preferences,
      resolvedTheme,
      setThemeMode,
      cycleThemeMode,
      setDensity,
      setMotionPreference,
      setAutoRefreshRuns,
      resetPreferences,
    ],
  );

  return (
    <PreferencesContext.Provider value={value}>
      {children}
    </PreferencesContext.Provider>
  );
}

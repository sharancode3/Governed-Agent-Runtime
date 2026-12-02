import { createContext, useContext } from "react";

export type ThemeMode = "system" | "light" | "dark";
export type ResolvedTheme = "light" | "dark";
export type LayoutDensity = "comfortable" | "compact";
export type MotionPreference = "system" | "reduced";

export interface UiPreferences {
  themeMode: ThemeMode;
  density: LayoutDensity;
  motionPreference: MotionPreference;
  autoRefreshRuns: boolean;
}

export const DEFAULT_UI_PREFERENCES: UiPreferences = {
  themeMode: "system",
  density: "comfortable",
  motionPreference: "system",
  autoRefreshRuns: true,
};

export interface PreferencesContextValue {
  preferences: UiPreferences;
  resolvedTheme: ResolvedTheme;
  setThemeMode: (mode: ThemeMode) => void;
  cycleThemeMode: () => void;
  setDensity: (density: LayoutDensity) => void;
  setMotionPreference: (mode: MotionPreference) => void;
  setAutoRefreshRuns: (enabled: boolean) => void;
  resetPreferences: () => void;
}

export const PreferencesContext = createContext<PreferencesContextValue | null>(
  null,
);

const NOOP = () => undefined;

const FALLBACK_PREFERENCES_VALUE: PreferencesContextValue = {
  preferences: DEFAULT_UI_PREFERENCES,
  resolvedTheme: "light",
  setThemeMode: NOOP,
  cycleThemeMode: NOOP,
  setDensity: NOOP,
  setMotionPreference: NOOP,
  setAutoRefreshRuns: NOOP,
  resetPreferences: NOOP,
};

export function usePreferences(): PreferencesContextValue {
  return useContext(PreferencesContext) ?? FALLBACK_PREFERENCES_VALUE;
}

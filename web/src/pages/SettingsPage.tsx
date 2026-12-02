import {
  Check,
  Monitor,
  Moon,
  RotateCcw,
  ShieldCheck,
  Sun,
} from "lucide-react";
import { Button, Panel, StatusNotice } from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import {
  usePreferences,
  type LayoutDensity,
  type MotionPreference,
  type ThemeMode,
} from "../state/usePreferences";

const THEME_OPTIONS: ReadonlyArray<{
  mode: ThemeMode;
  label: string;
  description: string;
  swatchClass: string;
}> = [
  {
    mode: "system",
    label: "System default",
    description: "Follows your OS light or dark preference automatically.",
    swatchClass: "gar-swatch-system",
  },
  {
    mode: "light",
    label: "Light workspace",
    description: "Near-white reading surface with crisp panel contrast.",
    swatchClass: "gar-swatch-light",
  },
  {
    mode: "dark",
    label: "Dark workspace",
    description: "Low-glare slate surfaces tested for WCAG AA contrast.",
    swatchClass: "gar-swatch-dark",
  },
];

function renderThemeIcon(mode: ThemeMode) {
  switch (mode) {
    case "light":
      return <Sun size={16} aria-hidden="true" />;
    case "dark":
      return <Moon size={16} aria-hidden="true" />;
    default:
      return <Monitor size={16} aria-hidden="true" />;
  }
}

export function SettingsPage() {
  const { demoEnabled, activePrincipal } = useDemoIdentity();
  const {
    preferences,
    resolvedTheme,
    setThemeMode,
    setDensity,
    setMotionPreference,
    setAutoRefreshRuns,
    resetPreferences,
  } = usePreferences();

  return (
    <div className="gar-stack">
      <div className="gar-page-header">
        <div>
          <h1>Settings</h1>
          <p className="gar-page-intro">
            Configure theme appearance, responsive density, motion, and timeline
            polling. All preferences persist locally in your browser and never
            alter server identity, permissions, or policy decisions.
          </p>
        </div>

        <Button variant="secondary" onClick={resetPreferences}>
          <RotateCcw size={16} aria-hidden="true" />
          <span>Reset defaults</span>
        </Button>
      </div>

      <Panel
        title="Appearance & theme"
        subtitle={`Active theme: ${resolvedTheme === "dark" ? "Dark" : "Light"} (${
          preferences.themeMode === "system" ? "matched to OS" : "manual selection"
        })`}
      >
        <div className="gar-theme-grid" role="group" aria-label="Theme selection">
          {THEME_OPTIONS.map((opt) => {
            const active = preferences.themeMode === opt.mode;
            return (
              <button
                key={opt.mode}
                type="button"
                className="gar-theme-card"
                aria-pressed={active}
                onClick={() => setThemeMode(opt.mode)}
              >
                <div className={`gar-swatch ${opt.swatchClass}`} aria-hidden="true">
                  <div className="gar-swatch-bar" />
                  <div className="gar-swatch-card" />
                </div>
                <div className="gar-theme-card-title">
                  <span className="gar-row">
                    {renderThemeIcon(opt.mode)}
                    <span>{opt.label}</span>
                  </span>
                  {active ? <Check size={16} aria-hidden="true" /> : null}
                </div>
                <div className="gar-theme-card-desc">{opt.description}</div>
              </button>
            );
          })}
        </div>
      </Panel>

      <div className="gar-grid">
        <Panel
          title="Layout & device density"
          subtitle="Adjust spacing rhythm while preserving >=44px touch targets across devices."
        >
          <fieldset className="gar-choice-fieldset">
            <legend>Interface density</legend>
            {(
              [
                {
                  value: "comfortable",
                  title: "Comfortable",
                  desc: "Open reading spacing and generous 24px gutters (default).",
                },
                {
                  value: "compact",
                  title: "Compact",
                  desc: "Tighter panel padding and table rows for high-volume review.",
                },
              ] satisfies ReadonlyArray<{
                value: LayoutDensity;
                title: string;
                desc: string;
              }>
            ).map((opt) => (
              <label key={opt.value} className="gar-choice-option">
                <input
                  type="radio"
                  name="gar-density"
                  value={opt.value}
                  checked={preferences.density === opt.value}
                  onChange={() => setDensity(opt.value)}
                />
                <span>
                  <strong>{opt.title}</strong> — {opt.desc}
                </span>
              </label>
            ))}
          </fieldset>
        </Panel>

        <Panel
          title="Accessibility & timeline behavior"
          subtitle="Control animation reduction and background status polling."
        >
          <div className="gar-stack">
            <fieldset className="gar-choice-fieldset">
              <legend>Motion & transitions</legend>
              {(
                [
                  {
                    value: "system",
                    title: "Follow OS setting",
                    desc: "160ms ease-out micro-transitions unless OS reduces motion.",
                  },
                  {
                    value: "reduced",
                    title: "Always reduced motion",
                    desc: "Disable transitions and hover movement immediately.",
                  },
                ] satisfies ReadonlyArray<{
                  value: MotionPreference;
                  title: string;
                  desc: string;
                }>
              ).map((opt) => (
                <label key={opt.value} className="gar-choice-option">
                  <input
                    type="radio"
                    name="gar-motion"
                    value={opt.value}
                    checked={preferences.motionPreference === opt.value}
                    onChange={() => setMotionPreference(opt.value)}
                  />
                  <span>
                    <strong>{opt.title}</strong> — {opt.desc}
                  </span>
                </label>
              ))}
            </fieldset>

            <div className="gar-switch-row">
              <div className="gar-switch-copy">
                <strong>Auto-refresh active run timelines</strong>
                <span className="gar-field-help">
                  Polls non-terminal runs with bounded backoff; stops automatically
                  on terminal states.
                </span>
              </div>
              <Button
                variant={preferences.autoRefreshRuns ? "primary" : "secondary"}
                aria-pressed={preferences.autoRefreshRuns}
                onClick={() => setAutoRefreshRuns(!preferences.autoRefreshRuns)}
              >
                {preferences.autoRefreshRuns ? "Enabled" : "Manual only"}
              </Button>
            </div>
          </div>
        </Panel>
      </div>

      <Panel
        title="Session & client trust boundary"
        subtitle="Browser preferences never override server authorization."
      >
        <div className="gar-stack">
          <StatusNotice
            state="ready"
            title="Server-authoritative governance active"
            message="Identity, role permissions, capability checks, OPA policy decisions, and approval bindings are enforced exclusively by the backend."
          />
          <dl className="gar-meta-list">
            <div className="gar-meta-item">
              <dt>Identity fixture mode</dt>
              <dd className="gar-mono">
                {demoEnabled ? "synthetic_fixture_only (local dev)" : "Disabled"}
              </dd>
            </div>
            <div className="gar-meta-item">
              <dt>Active persona</dt>
              <dd className="gar-mono">
                {activePrincipal ? activePrincipal.principalId : "None"}
              </dd>
            </div>
            <div className="gar-meta-item">
              <dt>Server-mapped roles</dt>
              <dd className="gar-mono">
                {activePrincipal ? activePrincipal.roles.join(", ") : "—"}
              </dd>
            </div>
            <div className="gar-meta-item">
              <dt>Storage boundary</dt>
              <dd>
                <span className="gar-row">
                  <ShieldCheck size={15} aria-hidden="true" />
                  <span>UI preferences only (browser local storage)</span>
                </span>
              </dd>
            </div>
          </dl>
        </div>
      </Panel>
    </div>
  );
}

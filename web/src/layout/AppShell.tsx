import {
  Activity,
  Bot,
  CheckCircle2,
  CheckSquare,
  Coins,
  LayoutDashboard,
  Layers,
  Menu,
  Moon,
  PlayCircle,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Siren,
  Sun,
  X,
} from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { NavLink, useLocation } from "react-router-dom";
import type { DemoPrincipalId } from "../api/demoIdentity";
import { Button, Select } from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { usePreferences } from "../state/usePreferences";

interface NavItem {
  to: string;
  label: string;
  group: "workspace" | "command" | "operations" | "preferences";
  icon: ReactNode;
}

const NAV_ITEMS: readonly NavItem[] = [
  {
    to: "/overview",
    label: "Overview",
    group: "workspace",
    icon: <LayoutDashboard size={18} aria-hidden="true" />,
  },
  {
    to: "/runs",
    label: "Runs",
    group: "workspace",
    icon: <PlayCircle size={18} aria-hidden="true" />,
  },
  {
    to: "/approvals",
    label: "Approvals",
    group: "workspace",
    icon: <CheckSquare size={18} aria-hidden="true" />,
  },
  {
    to: "/inventory",
    label: "Fleet Inventory",
    group: "command",
    icon: <Layers size={18} aria-hidden="true" />,
  },
  {
    to: "/evaluation",
    label: "Evaluation",
    group: "command",
    icon: <CheckCircle2 size={18} aria-hidden="true" />,
  },
  {
    to: "/incidents",
    label: "Incidents",
    group: "command",
    icon: <Siren size={18} aria-hidden="true" />,
  },
  {
    to: "/operations/cost",
    label: "Cost & Capacity",
    group: "command",
    icon: <Coins size={18} aria-hidden="true" />,
  },
  {
    to: "/agents",
    label: "Agents",
    group: "operations",
    icon: <Bot size={18} aria-hidden="true" />,
  },
  {
    to: "/recovery",
    label: "Recovery",
    group: "operations",
    icon: <ShieldAlert size={18} aria-hidden="true" />,
  },
  {
    to: "/operations/scorecard",
    label: "Scorecard",
    group: "operations",
    icon: <Activity size={18} aria-hidden="true" />,
  },
  {
    to: "/settings",
    label: "Settings",
    group: "preferences",
    icon: <Settings size={18} aria-hidden="true" />,
  },
];

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { demoEnabled, activePrincipal } = useDemoIdentity();
  const workspaceLinks = NAV_ITEMS.filter((item) => item.group === "workspace");
  const commandLinks = NAV_ITEMS.filter((item) => item.group === "command");
  const operationsLinks = NAV_ITEMS.filter((item) => item.group === "operations");
  const preferenceLinks = NAV_ITEMS.filter((item) => item.group === "preferences");

  return (
    <>
      <div className="gar-brand">
        <span className="gar-brand-mark" aria-hidden="true">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
            <path
              d="M12 3L4 6.5V12C4 16.97 7.41 21.56 12 22.8C16.59 21.56 20 16.97 20 12V6.5L12 3Z"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinejoin="round"
            />
            <path
              d="M9 12.2L11.1 14.3L15.4 10"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </span>
        <div className="gar-brand-text">
          <span className="gar-brand-title">Governed Agent Runtime</span>
          <span className="gar-brand-subtitle">PS1 Control Plane</span>
        </div>
      </div>

      <nav className="gar-nav" aria-label="Workspace navigation">
        <div className="gar-nav-group">
          <div className="gar-nav-group-label">Workspace</div>
          {workspaceLinks.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className="gar-nav-link"
              onClick={onNavigate}
            >
              {item.icon}
              <span>{item.label}</span>
            </NavLink>
          ))}
        </div>

        <div className="gar-nav-group">
          <div className="gar-nav-group-label">Command Center</div>
          {commandLinks.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className="gar-nav-link"
              onClick={onNavigate}
            >
              {item.icon}
              <span>{item.label}</span>
            </NavLink>
          ))}
        </div>

        <div className="gar-nav-group">
          <div className="gar-nav-group-label">Runtime Operations</div>
          {operationsLinks.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className="gar-nav-link"
              onClick={onNavigate}
            >
              {item.icon}
              <span>{item.label}</span>
            </NavLink>
          ))}
        </div>

        <div className="gar-nav-group">
          <div className="gar-nav-group-label">Application</div>
          {preferenceLinks.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className="gar-nav-link"
              onClick={onNavigate}
            >
              {item.icon}
              <span>{item.label}</span>
            </NavLink>
          ))}
        </div>
      </nav>

      <div className="gar-sidebar-footer">
        {demoEnabled && activePrincipal ? (
          <span>
            <strong>{activePrincipal.label}</strong>
          </span>
        ) : (
          <span>Read-only session</span>
        )}
      </div>
    </>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { demoEnabled, principals, activePrincipal, setActivePrincipalId } =
    useDemoIdentity();
  const { resolvedTheme, setThemeMode } = usePreferences();
  const location = useLocation();
  const [drawerPath, setDrawerPath] = useState<string | null>(null);
  const drawerOpen = drawerPath === location.pathname;
  const menuButtonRef = useRef<HTMLButtonElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const mainRef = useRef<HTMLElement | null>(null);
  const previousPathnameRef = useRef<string>(location.pathname);

  useEffect(() => {
    if (previousPathnameRef.current !== location.pathname) {
      previousPathnameRef.current = location.pathname;
      mainRef.current?.focus();
    }
  }, [location.pathname]);

  useEffect(() => {
    if (!drawerOpen) {
      return;
    }
    closeButtonRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setDrawerPath(null);
        menuButtonRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen]);

  const handleCloseDrawer = () => {
    setDrawerPath(null);
    menuButtonRef.current?.focus();
  };

  return (
    <div className="gar-shell">
      <a className="gar-skip-link" href="#main-content">
        Skip to main content
      </a>

      <aside className="gar-sidebar" aria-label="Primary sidebar">
        <SidebarContent />
      </aside>

      {drawerOpen ? (
        <div
          className="gar-drawer-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile workspace navigation"
          onClick={(e) => {
            if (e.target === e.currentTarget) {
              handleCloseDrawer();
            }
          }}
        >
          <div className="gar-drawer-panel">
            <div className="gar-drawer-header">
              <strong>Navigation</strong>
              <Button
                ref={closeButtonRef}
                variant="secondary"
                iconOnly
                aria-label="Close navigation menu"
                onClick={handleCloseDrawer}
              >
                <X size={18} aria-hidden="true" />
              </Button>
            </div>
            <SidebarContent onNavigate={() => setDrawerPath(null)} />
          </div>
        </div>
      ) : null}

      <div className="gar-main-column">
        <header className="gar-toolbar">
          <div className="gar-toolbar-left">
            <Button
              ref={menuButtonRef}
              variant="secondary"
              iconOnly
              className="gar-menu-trigger"
              aria-label="Open navigation menu"
              aria-expanded={drawerOpen}
              onClick={() => setDrawerPath(location.pathname)}
            >
              <Menu size={18} aria-hidden="true" />
            </Button>
            <span className="gar-toolbar-context">
              <ShieldCheck size={16} aria-hidden="true" />
              <span>Thin client · Server-authoritative governance</span>
            </span>
          </div>

          <div className="gar-toolbar-right">
            <Button
              variant="secondary"
              iconOnly
              className="gar-theme-toggle-btn"
              aria-label={
                resolvedTheme === "dark"
                  ? "Switch to light theme"
                  : "Switch to dark theme"
              }
              title={
                resolvedTheme === "dark"
                  ? "Switch to light theme"
                  : "Switch to dark theme"
              }
              onClick={() =>
                setThemeMode(resolvedTheme === "dark" ? "light" : "dark")
              }
            >
              {resolvedTheme === "dark" ? (
                <Sun size={18} aria-hidden="true" />
              ) : (
                <Moon size={18} aria-hidden="true" />
              )}
            </Button>

            {demoEnabled && activePrincipal ? (
              <div className="gar-demo-identity">
                <Select
                  label="Active persona"
                  inlineLabel
                  value={activePrincipal.principalId}
                  onChange={(e) =>
                    setActivePrincipalId(e.target.value as DemoPrincipalId)
                  }
                  options={principals.map((p) => ({
                    value: p.principalId,
                    label: p.label,
                  }))}
                />
              </div>
            ) : null}
          </div>
        </header>

        <main
          id="main-content"
          ref={mainRef}
          className="gar-main"
          tabIndex={-1}
        >
          {children}
        </main>
      </div>
    </div>
  );
}

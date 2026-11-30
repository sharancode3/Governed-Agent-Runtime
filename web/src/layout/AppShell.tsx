import {
  Activity,
  Bot,
  CheckSquare,
  Menu,
  PlayCircle,
  ShieldAlert,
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

interface NavItem {
  to: string;
  label: string;
  group: "workspace" | "operations";
  icon: ReactNode;
}

const NAV_ITEMS: readonly NavItem[] = [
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
];

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { demoEnabled, activePrincipal } = useDemoIdentity();
  const workspaceLinks = NAV_ITEMS.filter((item) => item.group === "workspace");
  const operationsLinks = NAV_ITEMS.filter((item) => item.group === "operations");

  return (
    <>
      <div className="gar-brand">
        <span className="gar-brand-title">Governed Agent Runtime</span>
        <span className="gar-brand-subtitle">PS1 Control Plane Console</span>
      </div>

      <nav aria-label="Workspace navigation">
        <div className="gar-nav-group">
          <div className="gar-nav-group-label">P0 Workspace</div>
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
          <div className="gar-nav-group-label">P1 Operations</div>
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
      </nav>

      <div className="gar-sidebar-footer">
        {demoEnabled && activePrincipal ? (
          <span>
            Active fixture: <strong>{activePrincipal.principalId}</strong> (
            {activePrincipal.roles.join(", ")})
          </span>
        ) : (
          <span>Local demo identity disabled</span>
        )}
      </div>
    </>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { demoEnabled, principals, activePrincipal, setActivePrincipalId } =
    useDemoIdentity();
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
            <span className="gar-field-help">
              Thin client · Server-authoritative governance
            </span>
          </div>

          <div className="gar-toolbar-right">
            {demoEnabled && activePrincipal ? (
              <div className="gar-demo-identity">
                <span className="gar-demo-badge">Demo identity (local only)</span>
                <Select
                  label="Demo principal"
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

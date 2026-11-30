import {
  useCallback,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { GarApiClient } from "../api/client";
import {
  DEFAULT_DEMO_PRINCIPAL_ID,
  DEMO_PRINCIPAL_FIXTURES,
  findDemoPrincipal,
  isDemoIdentityEnabled,
  type DemoPrincipalId,
} from "../api/demoIdentity";
import {
  DemoIdentityContext,
  type DemoIdentityContextValue,
} from "./useDemoIdentity";

const STORAGE_KEY = "gar_demo_principal_id";

function readInitialPrincipalId(enabled: boolean): DemoPrincipalId | null {
  if (!enabled) {
    return null;
  }
  try {
    const saved = window.sessionStorage.getItem(STORAGE_KEY);
    const match = findDemoPrincipal(saved);
    return match ? match.principalId : DEFAULT_DEMO_PRINCIPAL_ID;
  } catch {
    return DEFAULT_DEMO_PRINCIPAL_ID;
  }
}

export function DemoIdentityProvider({ children }: { children: ReactNode }) {
  const demoEnabled = isDemoIdentityEnabled();
  const [principalId, setPrincipalId] = useState<DemoPrincipalId | null>(() =>
    readInitialPrincipalId(demoEnabled),
  );

  const setActivePrincipalId = useCallback(
    (nextId: DemoPrincipalId) => {
      if (!demoEnabled) {
        return;
      }
      setPrincipalId(nextId);
      try {
        window.sessionStorage.setItem(STORAGE_KEY, nextId);
      } catch {
        // Ignore storage restriction errors in sandboxed contexts.
      }
    },
    [demoEnabled],
  );

  const activePrincipal = useMemo(
    () => (demoEnabled ? (findDemoPrincipal(principalId) ?? null) : null),
    [demoEnabled, principalId],
  );

  const apiClient = useMemo(
    () =>
      new GarApiClient({
        getDevPrincipalHeader: () =>
          demoEnabled && activePrincipal ? activePrincipal.principalId : null,
      }),
    [demoEnabled, activePrincipal],
  );

  const value = useMemo<DemoIdentityContextValue>(
    () => ({
      demoEnabled,
      principals: DEMO_PRINCIPAL_FIXTURES,
      activePrincipal,
      setActivePrincipalId,
      apiClient,
    }),
    [demoEnabled, activePrincipal, setActivePrincipalId, apiClient],
  );

  return (
    <DemoIdentityContext.Provider value={value}>
      {children}
    </DemoIdentityContext.Provider>
  );
}

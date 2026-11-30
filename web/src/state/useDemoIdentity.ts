import { createContext, useContext } from "react";
import type { GarApiClient } from "../api/client";
import type { DemoPrincipalFixture, DemoPrincipalId } from "../api/demoIdentity";

export interface DemoIdentityContextValue {
  demoEnabled: boolean;
  principals: readonly DemoPrincipalFixture[];
  activePrincipal: DemoPrincipalFixture | null;
  setActivePrincipalId: (id: DemoPrincipalId) => void;
  apiClient: GarApiClient;
}

export const DemoIdentityContext = createContext<DemoIdentityContextValue | null>(
  null,
);

export function useDemoIdentity(): DemoIdentityContextValue {
  const ctx = useContext(DemoIdentityContext);
  if (!ctx) {
    throw new Error("useDemoIdentity must be used inside DemoIdentityProvider.");
  }
  return ctx;
}

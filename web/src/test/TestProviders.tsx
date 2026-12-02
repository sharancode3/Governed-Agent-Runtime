import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import type { GarApiClient } from "../api/client";
import {
  DEMO_PRINCIPAL_FIXTURES,
  findDemoPrincipal,
  type DemoPrincipalId,
} from "../api/demoIdentity";
import { PreferencesProvider } from "../state/PreferencesContext";
import { DemoIdentityContext } from "../state/useDemoIdentity";

export function TestProviders({
  apiClient,
  principalId = "emp_101",
  initialEntries = ["/"],
  routePath = "/",
  element,
}: {
  apiClient: GarApiClient;
  principalId?: DemoPrincipalId | null;
  initialEntries?: readonly string[];
  routePath?: string;
  element: ReactNode;
}) {
  const activePrincipal = principalId ? (findDemoPrincipal(principalId) ?? null) : null;
  return (
    <PreferencesProvider>
      <DemoIdentityContext.Provider
        value={{
          demoEnabled: principalId !== null,
          principals: DEMO_PRINCIPAL_FIXTURES,
          activePrincipal,
          setActivePrincipalId: () => undefined,
          apiClient,
        }}
      >
        <MemoryRouter initialEntries={[...initialEntries]}>
          <Routes>
            <Route path={routePath} element={element} />
            <Route path="*" element={<div>Navigated away</div>} />
          </Routes>
        </MemoryRouter>
      </DemoIdentityContext.Provider>
    </PreferencesProvider>
  );
}

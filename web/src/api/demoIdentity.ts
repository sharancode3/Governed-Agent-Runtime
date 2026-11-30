/**
 * Local-demo-only synthetic identity fixture definitions mirrored from app/api/auth.py.
 * These options represent server-mapped test personas and NEVER production login or trusted client claims.
 */
export interface DemoPrincipalFixture {
  principalId: "emp_101" | "emp_202" | "mgr_901" | "ops_001";
  label: string;
  roles: readonly ("requester" | "approver" | "operator")[];
  tenantId: "tenant_demo";
}

export const DEMO_PRINCIPAL_FIXTURES: readonly DemoPrincipalFixture[] = [
  {
    principalId: "emp_101",
    label: "emp_101 (Requester · tenant_demo)",
    roles: ["requester"],
    tenantId: "tenant_demo",
  },
  {
    principalId: "emp_202",
    label: "emp_202 (Requester B · tenant_demo)",
    roles: ["requester"],
    tenantId: "tenant_demo",
  },
  {
    principalId: "mgr_901",
    label: "mgr_901 (Approver · tenant_demo)",
    roles: ["approver"],
    tenantId: "tenant_demo",
  },
  {
    principalId: "ops_001",
    label: "ops_001 (Operator + Approver · tenant_demo)",
    roles: ["operator", "approver"],
    tenantId: "tenant_demo",
  },
] as const;

export type DemoPrincipalId = DemoPrincipalFixture["principalId"];

export const DEFAULT_DEMO_PRINCIPAL_ID: DemoPrincipalId = "emp_101";

export function isDemoIdentityEnabled(): boolean {
  const explicitFlag = import.meta.env.VITE_GAR_DEMO_IDENTITY;
  if (explicitFlag === "false") {
    return false;
  }
  if (explicitFlag === "true") {
    return true;
  }
  return Boolean(import.meta.env.DEV);
}

export function findDemoPrincipal(
  principalId: string | null | undefined,
): DemoPrincipalFixture | undefined {
  return DEMO_PRINCIPAL_FIXTURES.find((p) => p.principalId === principalId);
}

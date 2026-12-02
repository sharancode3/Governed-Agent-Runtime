/**
 * Local-demo-only synthetic identity fixture definitions mirrored from app/api/auth.py.
 * These options represent server-mapped test personas and NEVER production login or trusted client claims.
 */
export interface DemoPrincipalFixture {
  principalId: "emp_101" | "emp_202" | "mgr_901" | "ops_001" | "ops_002";
  label: string;
  roles: readonly ("requester" | "approver" | "operator")[];
  tenantId: "tenant_demo";
}

export const DEMO_PRINCIPAL_FIXTURES: readonly DemoPrincipalFixture[] = [
  {
    principalId: "emp_101",
    label: "Alex Rivera · Requester",
    roles: ["requester"],
    tenantId: "tenant_demo",
  },
  {
    principalId: "emp_202",
    label: "Sam Patel · Requester B",
    roles: ["requester"],
    tenantId: "tenant_demo",
  },
  {
    principalId: "mgr_901",
    label: "Maya Chen · Approver",
    roles: ["approver"],
    tenantId: "tenant_demo",
  },
  {
    principalId: "ops_001",
    label: "Jordan Lee · Operator & Approver",
    roles: ["operator", "approver"],
    tenantId: "tenant_demo",
  },
  {
    principalId: "ops_002",
    label: "Priya Nair · Adjudicator / Operator",
    roles: ["operator"],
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

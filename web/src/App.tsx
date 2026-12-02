import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./layout/AppShell";
import { AgentDetailPage } from "./pages/AgentDetailPage";
import { AgentsPage } from "./pages/AgentsPage";
import { ApprovalDetailPage } from "./pages/ApprovalDetailPage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { CommandCenterOverviewPage } from "./pages/CommandCenterOverviewPage";
import { CostPage } from "./pages/CostPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { IncidentDetailPage } from "./pages/IncidentDetailPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { InventoryDetailPage } from "./pages/InventoryDetailPage";
import { InventoryPage } from "./pages/InventoryPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { RecoveryPage } from "./pages/RecoveryPage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { RunsPage } from "./pages/RunsPage";
import { ScorecardPage } from "./pages/ScorecardPage";
import { SettingsPage } from "./pages/SettingsPage";
import { DemoIdentityProvider } from "./state/DemoIdentityContext";
import { PreferencesProvider } from "./state/PreferencesContext";

export function App() {
  return (
    <PreferencesProvider>
      <DemoIdentityProvider>
        <BrowserRouter>
          <AppShell>
            <Routes>
              <Route path="/" element={<Navigate to="/overview" replace />} />
              <Route path="/overview" element={<CommandCenterOverviewPage />} />
              <Route path="/runs" element={<RunsPage />} />
              <Route path="/runs/:runId" element={<RunDetailPage />} />
              <Route path="/approvals" element={<ApprovalsPage />} />
              <Route
                path="/approvals/:approvalId"
                element={<ApprovalDetailPage />}
              />
              <Route path="/inventory" element={<InventoryPage />} />
              <Route
                path="/inventory/:assetId"
                element={<InventoryDetailPage />}
              />
              <Route path="/evaluation" element={<EvaluationPage />} />
              <Route path="/incidents" element={<IncidentsPage />} />
              <Route
                path="/incidents/:incidentId"
                element={<IncidentDetailPage />}
              />
              <Route path="/operations/cost" element={<CostPage />} />
              <Route path="/agents" element={<AgentsPage />} />
              <Route path="/agents/:profileId" element={<AgentDetailPage />} />
              <Route path="/recovery" element={<RecoveryPage />} />
              <Route path="/actions/:actionId" element={<RecoveryPage />} />
              <Route path="/operations/scorecard" element={<ScorecardPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Routes>
          </AppShell>
        </BrowserRouter>
      </DemoIdentityProvider>
    </PreferencesProvider>
  );
}

export default App;

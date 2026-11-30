import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./layout/AppShell";
import { AgentDetailPage } from "./pages/AgentDetailPage";
import { AgentsPage } from "./pages/AgentsPage";
import { ApprovalDetailPage } from "./pages/ApprovalDetailPage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { RecoveryPage } from "./pages/RecoveryPage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { RunsPage } from "./pages/RunsPage";
import { ScorecardPage } from "./pages/ScorecardPage";
import { DemoIdentityProvider } from "./state/DemoIdentityContext";

export function App() {
  return (
    <DemoIdentityProvider>
      <BrowserRouter>
        <AppShell>
          <Routes>
            <Route path="/" element={<Navigate to="/runs" replace />} />
            <Route path="/runs" element={<RunsPage />} />
            <Route path="/runs/:runId" element={<RunDetailPage />} />
            <Route path="/approvals" element={<ApprovalsPage />} />
            <Route
              path="/approvals/:approvalId"
              element={<ApprovalDetailPage />}
            />
            <Route path="/agents" element={<AgentsPage />} />
            <Route path="/agents/:profileId" element={<AgentDetailPage />} />
            <Route path="/recovery" element={<RecoveryPage />} />
            <Route path="/actions/:actionId" element={<RecoveryPage />} />
            <Route path="/operations/scorecard" element={<ScorecardPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </AppShell>
      </BrowserRouter>
    </DemoIdentityProvider>
  );
}

export default App;

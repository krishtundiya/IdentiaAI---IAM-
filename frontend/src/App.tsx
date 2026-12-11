import { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import type { Permission } from "./auth/permissions";
import { Layout } from "./components/Layout";
import { Loading } from "./components/ui";
import { AdministrationPage } from "./pages/admin/AdministrationPage";
import { AuditReportsPage } from "./pages/audit/AuditReportsPage";
import { AnalyticsPage } from "./pages/analytics/AnalyticsPage";
import { RiskIdentityPage } from "./pages/analytics/RiskIdentityPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DirectoryPage } from "./pages/directory/DirectoryPage";
import { DirectoryUserPage } from "./pages/directory/DirectoryUserPage";
import { IdentityDetailPage } from "./pages/identities/IdentityDetailPage";
import { IdentityFormPage } from "./pages/identities/IdentityFormPage";
import { IdentityListPage } from "./pages/identities/IdentityListPage";
import { KnowledgePage } from "./pages/knowledge/KnowledgePage";
import { CampaignDetailPage } from "./pages/governance/CampaignDetailPage";
import { GovernancePage } from "./pages/governance/GovernancePage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { AccessRequestDetailPage } from "./pages/requests/AccessRequestDetailPage";
import { AccessRequestListPage } from "./pages/requests/AccessRequestListPage";
import { TicketDetailPage } from "./pages/tickets/TicketDetailPage";
import { TicketListPage } from "./pages/tickets/TicketListPage";
import { WorkflowDetailPage } from "./pages/workflows/WorkflowDetailPage";
import { WorkflowListPage } from "./pages/workflows/WorkflowListPage";

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, ready, signedOut } = useAuth();
  const location = useLocation();
  if (!ready) return <Loading label="Checking session..." />;
  if (!user) {
    // After an explicit sign-out, do not send the next user back to the previous page.
    return <Navigate to="/login" replace state={signedOut ? undefined : { from: location.pathname }} />;
  }
  return <Layout>{children}</Layout>;
}

/** Hides pages the role cannot use. The API still enforces permissions itself. */
function RequirePermission({ permission, children }: { permission: Permission; children: ReactNode }) {
  const { can } = useAuth();
  if (!can(permission)) {
    return (
      <div role="alert" className="rounded-md bg-amber-50 p-4 text-sm text-amber-800">
        You do not have permission to view this page.
      </div>
    );
  }
  return <>{children}</>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="*"
        element={
          <RequireAuth>
            <Routes>
              <Route path="/" element={<DashboardPage />} />
              <Route path="/identities" element={<IdentityListPage />} />
              <Route
                path="/identities/new"
                element={
                  <RequirePermission permission="employee:write">
                    <IdentityFormPage />
                  </RequirePermission>
                }
              />
              <Route path="/identities/:id" element={<IdentityDetailPage />} />
              <Route
                path="/identities/:id/edit"
                element={
                  <RequirePermission permission="employee:write">
                    <IdentityFormPage />
                  </RequirePermission>
                }
              />
              <Route path="/tickets" element={<TicketListPage />} />
              <Route path="/tickets/:id" element={<TicketDetailPage />} />
              <Route
                path="/workflows"
                element={
                  <RequirePermission permission="workflow:manage">
                    <WorkflowListPage />
                  </RequirePermission>
                }
              />
              <Route
                path="/workflows/:id"
                element={
                  <RequirePermission permission="workflow:manage">
                    <WorkflowDetailPage />
                  </RequirePermission>
                }
              />
              <Route
                path="/directory"
                element={
                  <RequirePermission permission="directory:manage">
                    <DirectoryPage />
                  </RequirePermission>
                }
              />
              <Route
                path="/directory/users/:id"
                element={
                  <RequirePermission permission="directory:manage">
                    <DirectoryUserPage />
                  </RequirePermission>
                }
              />
              <Route path="/requests" element={<AccessRequestListPage />} />
              <Route path="/requests/:id" element={<AccessRequestDetailPage />} />
              <Route
                path="/governance"
                element={
                  <RequirePermission permission="certification:review">
                    <GovernancePage />
                  </RequirePermission>
                }
              />
              <Route
                path="/governance/campaigns/:id"
                element={
                  <RequirePermission permission="certification:review">
                    <CampaignDetailPage />
                  </RequirePermission>
                }
              />
              <Route path="/knowledge" element={<KnowledgePage />} />
              <Route
                path="/analytics"
                element={
                  <RequirePermission permission="security:analytics">
                    <AnalyticsPage />
                  </RequirePermission>
                }
              />
              <Route
                path="/analytics/identities/:id"
                element={
                  <RequirePermission permission="security:analytics">
                    <RiskIdentityPage />
                  </RequirePermission>
                }
              />
              <Route
                path="/audit"
                element={
                  <RequirePermission permission="report:view">
                    <AuditReportsPage />
                  </RequirePermission>
                }
              />
              <Route
                path="/admin"
                element={
                  <RequirePermission permission="user:admin">
                    <AdministrationPage />
                  </RequirePermission>
                }
              />
              <Route path="*" element={<NotFoundPage />} />
            </Routes>
          </RequireAuth>
        }
      />
    </Routes>
  );
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;

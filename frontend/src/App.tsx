import { lazy, ReactNode, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import type { Permission } from "./auth/permissions";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { Loading } from "./components/ui";
import { ToastProvider } from "./components/Toast";
import { ThemeProvider } from "./theme/ThemeContext";

// Each page is its own bundle chunk, loaded the first time it is opened.
const AdministrationPage = lazy(() => import("./pages/admin/AdministrationPage").then((m) => ({ default: m.AdministrationPage })));
const ApplicationsPage = lazy(() => import("./pages/applications/ApplicationsPage").then((m) => ({ default: m.ApplicationsPage })));
const AuditReportsPage = lazy(() => import("./pages/audit/AuditReportsPage").then((m) => ({ default: m.AuditReportsPage })));
const AnalyticsPage = lazy(() => import("./pages/analytics/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage })));
const RiskIdentityPage = lazy(() => import("./pages/analytics/RiskIdentityPage").then((m) => ({ default: m.RiskIdentityPage })));
const DashboardPage = lazy(() => import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const DirectoryPage = lazy(() => import("./pages/directory/DirectoryPage").then((m) => ({ default: m.DirectoryPage })));
const DirectoryUserPage = lazy(() => import("./pages/directory/DirectoryUserPage").then((m) => ({ default: m.DirectoryUserPage })));
const IdentityDetailPage = lazy(() => import("./pages/identities/IdentityDetailPage").then((m) => ({ default: m.IdentityDetailPage })));
const IdentityFormPage = lazy(() => import("./pages/identities/IdentityFormPage").then((m) => ({ default: m.IdentityFormPage })));
const IdentityListPage = lazy(() => import("./pages/identities/IdentityListPage").then((m) => ({ default: m.IdentityListPage })));
const KnowledgePage = lazy(() => import("./pages/knowledge/KnowledgePage").then((m) => ({ default: m.KnowledgePage })));
const CampaignDetailPage = lazy(() => import("./pages/governance/CampaignDetailPage").then((m) => ({ default: m.CampaignDetailPage })));
const GovernancePage = lazy(() => import("./pages/governance/GovernancePage").then((m) => ({ default: m.GovernancePage })));
const NotFoundPage = lazy(() => import("./pages/NotFoundPage").then((m) => ({ default: m.NotFoundPage })));
const AccessRequestDetailPage = lazy(() => import("./pages/requests/AccessRequestDetailPage").then((m) => ({ default: m.AccessRequestDetailPage })));
const AccessRequestListPage = lazy(() => import("./pages/requests/AccessRequestListPage").then((m) => ({ default: m.AccessRequestListPage })));
const TicketDetailPage = lazy(() => import("./pages/tickets/TicketDetailPage").then((m) => ({ default: m.TicketDetailPage })));
const TicketListPage = lazy(() => import("./pages/tickets/TicketListPage").then((m) => ({ default: m.TicketListPage })));
const WorkflowDetailPage = lazy(() => import("./pages/workflows/WorkflowDetailPage").then((m) => ({ default: m.WorkflowDetailPage })));
const WorkflowListPage = lazy(() => import("./pages/workflows/WorkflowListPage").then((m) => ({ default: m.WorkflowListPage })));

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, ready, signedOut } = useAuth();
  const location = useLocation();
  if (!ready) return <Loading label="Checking session..." />;
  if (!user) {
    // After an explicit sign-out, do not send the next user back to the previous page.
    return <Navigate to="/login" replace state={signedOut ? undefined : { from: location.pathname }} />;
  }
  return (
    <Layout>
      <Suspense fallback={<Loading label="Loading page..." />}>{children}</Suspense>
    </Layout>
  );
}

/** Hides pages the role cannot use. The API still enforces permissions itself. */
function RequirePermission({ permission, children }: { permission: Permission; children: ReactNode }) {
  const { can } = useAuth();
  if (!can(permission)) {
    return (
      <div role="alert" className="rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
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
              <Route
                path="/applications"
                element={
                  <RequirePermission permission="employee:read_all">
                    <ApplicationsPage />
                  </RequirePermission>
                }
              />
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
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

export default App;

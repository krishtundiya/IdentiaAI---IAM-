import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { DashboardPage } from "./pages/DashboardPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";

export function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route
            path="/identities"
            element={<PlaceholderPage title="Identity Management" phase="Phase 3" />}
          />
          <Route
            path="/tickets"
            element={<PlaceholderPage title="IAM Ticket Intelligence" phase="Phase 6" />}
          />
          <Route
            path="/workflows"
            element={<PlaceholderPage title="JML Workflows" phase="Phase 5" />}
          />
          <Route
            path="/directory"
            element={<PlaceholderPage title="Directory Management" phase="Phase 3" />}
          />
          <Route
            path="/requests"
            element={<PlaceholderPage title="Access Requests" phase="Phase 4" />}
          />
          <Route
            path="/governance"
            element={<PlaceholderPage title="Access Governance" phase="Phase 7" />}
          />
          <Route
            path="/knowledge"
            element={<PlaceholderPage title="Knowledge Assistant" phase="Phase 8" />}
          />
          <Route
            path="/analytics"
            element={<PlaceholderPage title="Security Analytics" phase="Phase 9" />}
          />
          <Route
            path="/audit"
            element={<PlaceholderPage title="Audit & Reports" phase="Phase 9" />}
          />
          <Route
            path="/admin"
            element={<PlaceholderPage title="Administration" phase="Phase 2 / Phase 4" />}
          />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}

export default App;

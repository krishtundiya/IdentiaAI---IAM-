import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { analyst, employeeUser, mockApi, renderApp } from "./helpers";

const manager = {
  id: 3,
  email: "manager@identia.local",
  full_name: "Synthetic Manager",
  role: "Manager",
  employee_id: 2,
  is_active: true,
};
const admin = { ...analyst, id: 1, email: "admin@identia.local", full_name: "Synthetic Admin", role: "System Administrator" };

const identityReport = {
  id: "identity_inventory",
  title: "Identity inventory",
  description: "Every workforce identity.",
  columns: [
    { key: "employee_number", label: "Employee number" },
    { key: "employee_name", label: "Employee" },
    { key: "account_enabled", label: "Account enabled" },
  ],
  filters: ["department_id", "status"],
  status_options: ["active", "terminated"],
  date_label: null,
  notes: [],
  scope: "your team",
};

const entry = {
  id: 77,
  created_at: "2026-12-10T10:00:00Z",
  actor_user_id: 2,
  actor_name: "Synthetic IAM Analyst",
  actor_email: "analyst@identia.local",
  actor_role: "IAM Analyst",
  action: "employee_updated",
  result: "success",
  target_type: "employee",
  target_id: "8",
  employee_id: 8,
  employee_name: "Synthetic Employee",
  employee_number: "SYN-1008",
  related_type: null,
  related_id: null,
  before: { job_title: "Analyst" },
  after: { job_title: "Senior Analyst" },
  details: {},
};

describe("Audit & reports", () => {
  it("is hidden from employees", async () => {
    mockApi({ "GET /auth/me": () => employeeUser });
    renderApp("/audit", { loggedInAs: employeeUser });
    expect(await screen.findByText(/do not have permission/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Audit & reports|Reports/ })).not.toBeInTheDocument();
  });

  it("shows a manager team reports only, without the audit log", async () => {
    let lastQuery = "";
    mockApi({
      "GET /auth/me": () => manager,
      "GET /departments": () => [{ id: 4, name: "Finance", description: null }],
      "GET /reports/identity_inventory": (url) => {
        lastQuery = url;
        return {
          ...identityReport,
          generated_at: "2026-12-10T10:00:00Z",
          total: 1,
          rows: [{ employee_number: "SYN-1021", employee_name: "Aarav Rivera", account_enabled: true }],
          limit: 50,
          offset: 0,
        };
      },
      "GET /reports": () => [identityReport],
    });
    renderApp("/audit", { loggedInAs: manager });
    const table = await screen.findByRole("table", { name: "Identity inventory report" });
    expect(within(table).getByText("Aarav Rivera")).toBeInTheDocument();
    expect(within(table).getByText("Yes")).toBeInTheDocument();
    expect(screen.getByText("Scope: your team")).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Audit log" })).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Status"), "terminated");
    await waitFor(() => expect(lastQuery).toContain("status=terminated"));
  });

  it("lets an admin search the audit log and open an entry with before and after", async () => {
    let lastQuery = "";
    mockApi({
      "GET /auth/me": () => admin,
      "GET /reports": () => [],
      "GET /audit-logs/facets": () => ({
        actions: ["employee_updated", "login_failed"],
        target_types: ["employee"],
        results: ["success", "failure"],
        related_types: [],
        actors: [{ id: 2, name: "Synthetic IAM Analyst", email: "analyst@identia.local" }],
      }),
      "GET /audit-logs/77": () => ({ ...entry, entity_history: [], related_history: [] }),
      "GET /audit-logs": (url) => {
        lastQuery = url;
        return { items: [entry], total: 1, limit: 50, offset: 0 };
      },
    });
    renderApp("/audit", { loggedInAs: admin });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Audit log" }));
    expect(await screen.findByText(/cannot be edited or deleted/)).toBeInTheDocument();
    await user.selectOptions(await screen.findByLabelText("Result"), "failure");
    await user.type(screen.getByLabelText("From"), "2026-12-01");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(lastQuery).toContain("result=failure"));
    expect(lastQuery).toContain("date_from=2026-12-01");
    await user.click(within(screen.getByRole("table", { name: "Audit log" })).getByRole("button", { name: "employee_updated" }));
    const detail = await screen.findByLabelText("Audit entry detail");
    expect(detail).toHaveTextContent("Senior Analyst");
    expect(detail).toHaveTextContent(/Previous state/);
    expect(detail).toHaveTextContent("Synthetic IAM Analyst (analyst@identia.local, IAM Analyst)");
  });
});

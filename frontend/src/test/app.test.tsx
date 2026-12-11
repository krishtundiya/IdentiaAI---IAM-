import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { analyst, employeeUser, mockApi, renderApp } from "./helpers";
import { validate } from "../pages/identities/IdentityFormPage";
import { can } from "../auth/permissions";

const summary = {
  metrics: {
    total_identities: 105,
    active_identities: 98,
    inactive_identities: 7,
    applications: 8,
    pending_access_requests: 1,
    pending_approvals: 1,
    open_tickets: 9,
    failed_workflows: 2,
    high_risk_identities: 3,
  },
  charts: {
    ticket_categories: [{ label: "Password Reset", count: 3 }],
    department_identities: [{ label: "Finance", count: 17 }],
    risk_severity: [],
    workflow_statuses: [{ label: "failed", count: 2 }],
  },
  recent_activity: null,
};

const emp = {
  id: 8,
  employee_number: "SYN-1008",
  name: "Maya Kim",
  email: "maya@identia.local",
  job_title: "Specialist",
  department_id: 2,
  manager_id: 2,
  employment_status: "active",
  ad_username: "syn_maya",
  ad_account_locked: false,
  ad_account_enabled: true,
};

describe("authentication", () => {
  it("redirects to login and signs in", async () => {
    mockApi({
      "POST /auth/login": () => ({ access_token: "t", token_type: "bearer", expires_at: "", user: analyst }),
      "GET /dashboard/summary": () => summary,
    });
    renderApp("/");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Email"), "analyst@identia.local");
    await user.type(screen.getByLabelText("Password"), "secret");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Total identities")).toBeInTheDocument();
    expect(sessionStorage.getItem("identia.session")).toBe("t");
  });

  it("signs in with one click as a local demo account", async () => {
    let body: unknown = null;
    mockApi({
      "POST /auth/login": (_u, init) => {
        body = JSON.parse(String(init?.body));
        return { access_token: "t", token_type: "bearer", expires_at: "", user: analyst };
      },
      "GET /dashboard/summary": () => summary,
    });
    renderApp("/login");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "IAM Analyst" }));
    expect(await screen.findByText("Total identities")).toBeInTheDocument();
    expect(body).toEqual({ email: "analyst@identia.local", password: "Analyst-Demo-2026!" });
  });

  it("shows a generic error on failed login", async () => {
    mockApi({
      "POST /auth/login": () =>
        new Response(JSON.stringify({ message: "Incorrect email or password." }), { status: 401 }),
    });
    renderApp("/login");
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Email"), "x@identia.local");
    await user.type(screen.getByLabelText("Password"), "bad");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password.");
  });
});

describe("dashboard", () => {
  it("renders metrics and charts from the API", async () => {
    mockApi({ "GET /auth/me": () => analyst, "GET /dashboard/summary": () => summary });
    renderApp("/", { loggedInAs: analyst });
    expect(await screen.findByText("105")).toBeInTheDocument();
    expect(screen.getByText("Identities by department")).toBeInTheDocument();
    expect(screen.getByText("No records yet.")).toBeInTheDocument(); // empty risk chart
  });

  it("does not request org metrics for an employee", async () => {
    const spy = mockApi({ "GET /auth/me": () => employeeUser });
    renderApp("/", { loggedInAs: employeeUser });
    expect(await screen.findByText(/available to IAM staff only/)).toBeInTheDocument();
    expect(spy.mock.calls.some(([u]) => String(u).includes("/dashboard"))).toBe(false);
    expect(screen.queryByText("Administration")).not.toBeInTheDocument();
  });
});

describe("identity management", () => {
  it("lists identities and filters by status", async () => {
    const spy = mockApi({
      "GET /auth/me": () => analyst,
      "GET /departments": () => [{ id: 2, name: "Information Security", description: null }],
      "GET /employees": () => ({ items: [emp], total: 1, limit: 20, offset: 0 }),
    });
    renderApp("/identities", { loggedInAs: analyst });
    const row = (await screen.findByText("Maya Kim")).closest("tr")!;
    expect(within(row).getByText("Information Security")).toBeInTheDocument();
    await userEvent.setup().selectOptions(screen.getByLabelText("Status"), "terminated");
    await waitFor(() =>
      expect(spy.mock.calls.some(([u]) => String(u).includes("status=terminated"))).toBe(true),
    );
  });

  it("deactivates with a mandatory reason", async () => {
    const spy = mockApi({
      "GET /auth/me": () => analyst,
      "GET /employees/8/access": () => [],
      "GET /employees/8/requests": () => [],
      "GET /employees/8/tickets": () => [],
      "GET /employees/8": () => ({
        ...emp,
        department_name: "Information Security",
        manager_name: "Elena Rostova",
        direct_report_count: 0,
        created_at: "2026-12-01T00:00:00Z",
      }),
      "POST /employees/8/deactivate": () => ({ ...emp, employment_status: "inactive" }),
    });
    renderApp("/identities/8", { loggedInAs: analyst });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Deactivate/ }));
    const dialog = screen.getByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Deactivate" });
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByRole("textbox"), "left company");
    await user.click(confirm);
    await waitFor(() => {
      const call = spy.mock.calls.find(([u]) => String(u).endsWith("/deactivate"));
      expect(call?.[1]?.body).toBe(JSON.stringify({ reason: "left company" }));
    });
    expect(await screen.findByText("Identity deactivated.")).toBeInTheDocument();
  });

  it("hides write actions from employees", async () => {
    mockApi({
      "GET /auth/me": () => employeeUser,
      "GET /departments": () => [],
      "GET /employees": () => ({ items: [emp], total: 1, limit: 20, offset: 0 }),
    });
    renderApp("/identities", { loggedInAs: employeeUser });
    await screen.findByText("Maya Kim");
    expect(screen.queryByText("New identity")).not.toBeInTheDocument();
  });
});

describe("form validation and permissions", () => {
  it("validates the create form", () => {
    const errors = validate(
      { employee_number: "1", name: " ", email: "nope", job_title: "", department_id: 0, manager_id: null, ad_username: "a b" },
      false,
    );
    expect(Object.keys(errors).sort()).toEqual(
      ["ad_username", "department_id", "email", "employee_number", "job_title", "name"].sort(),
    );
  });

  it("mirrors backend role permissions for UI hints", () => {
    expect(can("IAM Analyst", "employee:write")).toBe(true);
    expect(can("Manager", "employee:write")).toBe(false);
    expect(can("System Administrator", "audit:view")).toBe(true);
    expect(can(undefined, "dashboard:view")).toBe(false);
  });
});

describe("navigation", () => {
  it("shows a not-found page for unknown addresses", async () => {
    mockApi({ "GET /auth/me": () => analyst });
    renderApp("/no-such-page", { loggedInAs: analyst });
    expect(await screen.findByText("Page not found")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to the dashboard" })).toBeInTheDocument();
  });

  it("lists application users for administrators only", async () => {
    const admin = { ...analyst, id: 1, email: "admin@identia.local", role: "System Administrator" };
    mockApi({
      "GET /auth/me": () => admin,
      "GET /admin/users": () => ({
        items: [
          { id: 4, email: "employee@identia.local", full_name: "Synthetic Employee", role: "Employee", employee_id: 8, is_active: true },
          { id: 9, email: "old@identia.local", full_name: "Former Analyst", role: "IAM Analyst", employee_id: null, is_active: false },
        ],
        total: 2,
        limit: 25,
        offset: 0,
      }),
    });
    renderApp("/admin", { loggedInAs: admin });
    const table = await screen.findByRole("table", { name: "Application users" });
    expect(within(table).getByRole("link", { name: "Identity #8" })).toBeInTheDocument();
    expect(within(table).getByText("disabled")).toBeInTheDocument();
  });

  it("hides administration from analysts", async () => {
    mockApi({ "GET /auth/me": () => analyst });
    renderApp("/admin", { loggedInAs: analyst });
    expect(await screen.findByText(/do not have permission/)).toBeInTheDocument();
  });
});

import { describe, expect, it } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { analyst, employeeUser, mockApi, renderApp } from "./helpers";

const manager = { ...analyst, id: 3, email: "manager@identia.local", full_name: "Marcus Vance", role: "Manager", employee_id: 61 };
const admin = { ...analyst, id: 1, email: "admin@identia.local", full_name: "Synthetic Admin", role: "System Administrator" };
const page = <T,>(items: T[], total = items.length) => ({ items, total, limit: 25, offset: 0 });

const summary = {
  metrics: {
    total_identities: 107,
    active_identities: 98,
    inactive_identities: 9,
    applications: 8,
    pending_access_requests: 4,
    pending_approvals: 2,
    open_tickets: 9,
    failed_workflows: 1,
    high_risk_identities: 3,
  },
  charts: { ticket_categories: [], department_identities: [], risk_severity: [], workflow_statuses: [] },
  recent_activity: null,
};

describe("application shell", () => {
  it("groups navigation by IAM function for staff", async () => {
    mockApi({ "GET /auth/me": () => analyst, "GET /dashboard/summary": () => summary });
    renderApp("/", { loggedInAs: analyst });
    const nav = await screen.findByRole("navigation", { name: "Main" });
    for (const group of ["Overview", "Identities", "Access", "Governance", "Service", "Security"]) {
      expect(within(nav).getByText(group, { selector: "p" })).toBeInTheDocument();
    }
    expect(within(nav).getByRole("link", { name: "Joiner · mover · leaver" })).toHaveAttribute("href", "/workflows");
    expect(within(nav).queryByText("Administration")).not.toBeInTheDocument();
  });

  it("gives employees self-service labels and no admin areas", async () => {
    mockApi({ "GET /auth/me": () => employeeUser });
    renderApp("/", { loggedInAs: employeeUser });
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "My profile" })).toHaveAttribute("href", "/identities/8");
    expect(within(nav).getByRole("link", { name: "My access requests" })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "My help tickets" })).toBeInTheDocument();
    for (const hidden of ["Directory", "Risk analytics", "Governance", "Administration"]) {
      expect(within(nav).queryByText(hidden)).not.toBeInTheDocument();
    }
  });

  it("shows breadcrumbs for detail pages", async () => {
    mockApi({ "GET /auth/me": () => analyst });
    renderApp("/requests/42", { loggedInAs: analyst });
    const crumbs = await screen.findByRole("navigation", { name: "Breadcrumb" });
    expect(within(crumbs).getByText("Access")).toBeInTheDocument();
    expect(within(crumbs).getByRole("link", { name: "Access requests" })).toHaveAttribute("href", "/requests");
    expect(within(crumbs).getByText("Request details")).toHaveAttribute("aria-current", "page");
  });

  it("collapses the sidebar and remembers the choice", async () => {
    mockApi({ "GET /auth/me": () => analyst, "GET /dashboard/summary": () => summary });
    renderApp("/", { loggedInAs: analyst });
    const user = userEvent.setup();
    const toggle = await screen.findByRole("button", { name: "Collapse sidebar" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await user.click(toggle);
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toHaveAttribute("aria-expanded", "false");
    expect(localStorage.getItem("identia.sidebar.collapsed")).toBe("1");
    // Labels stay available to screen readers when collapsed.
    expect(within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", { name: "Tickets" })).toBeInTheDocument();
  });

  it("opens the mobile navigation drawer and closes it on Escape", async () => {
    mockApi({ "GET /auth/me": () => analyst, "GET /dashboard/summary": () => summary });
    renderApp("/", { loggedInAs: analyst });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Open navigation" }));
    const drawer = screen.getByRole("dialog", { name: "Navigation" });
    expect(within(drawer).getByRole("link", { name: "Tickets" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Navigation" })).not.toBeInTheDocument());
  });

  it("switches to dark theme from the account menu", async () => {
    mockApi({ "GET /auth/me": () => analyst, "GET /dashboard/summary": () => summary });
    renderApp("/", { loggedInAs: analyst });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^Account menu: Synthetic IAM Analyst/ }));
    await user.click(screen.getByRole("radio", { name: "Dark" }));
    expect(document.documentElement).toHaveClass("dark");
    expect(localStorage.getItem("identia.theme")).toBe("dark");
    await user.click(screen.getByRole("radio", { name: "Light" }));
    expect(document.documentElement).not.toHaveClass("dark");
  });

  it("lists live notification counts that link to the work queue", async () => {
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /dashboard/summary": () => summary,
      "GET /access-requests": () => page([], 2),
      "GET /certifications/my-items": () => [],
      "GET /workflows": () => page([], 1),
      "GET /tickets": () => page([], 0),
    });
    renderApp("/", { loggedInAs: analyst });
    const bell = await screen.findByRole("button", { name: "Notifications, 3 items need attention" });
    await userEvent.setup().click(bell);
    const panel = screen.getByRole("region", { name: "Notifications" });
    expect(within(panel).getByRole("link", { name: /2 access requests await your decision/ })).toHaveAttribute("href", "/requests?tab=approvals");
    expect(within(panel).getByRole("link", { name: /1 lifecycle workflow has failed/ })).toHaveAttribute("href", "/workflows?status=failed");
    // Zero counts are not shown.
    expect(within(panel).queryByText(/tickets are open/)).not.toBeInTheDocument();
  });

  it("searches pages and identities with Ctrl+K", async () => {
    const spy = mockApi({
      "GET /auth/me": () => analyst,
      "GET /dashboard/summary": () => summary,
      "GET /employees": () => page([{ id: 8, name: "Maya Alvarez", employee_number: "SYN-1008", job_title: "Information Security Specialist" }]),
      "GET /tickets": () => page([]),
    });
    renderApp("/", { loggedInAs: analyst });
    await screen.findByRole("navigation", { name: "Main" });
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const dialog = await screen.findByRole("dialog", { name: "Search" });
    const input = within(dialog).getByRole("combobox");
    expect(input).toHaveFocus();
    const user = userEvent.setup();
    await user.type(input, "maya");
    const option = await within(dialog).findByRole("option", { name: /Maya Alvarez/ });
    expect(spy.mock.calls.some(([u]) => String(u).includes("/employees?search=maya"))).toBe(true);
    await user.keyboard("{ArrowDown}");
    expect(option).toHaveAttribute("aria-selected", "true");
  });

  it("does not search identities for employees", async () => {
    const spy = mockApi({ "GET /auth/me": () => employeeUser, "GET /tickets": () => page([]) });
    renderApp("/", { loggedInAs: employeeUser });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^Search/ }));
    await user.type(screen.getByRole("combobox"), "admin");
    await within(screen.getByRole("dialog", { name: "Search" })).findByText("No matches.");
    expect(spy.mock.calls.some(([u]) => String(u).includes("/employees?"))).toBe(false);
  });
});

describe("role dashboards", () => {
  it("makes every staff work-queue tile a link to the filtered list", async () => {
    mockApi({ "GET /auth/me": () => admin, "GET /dashboard/summary": () => summary });
    renderApp("/", { loggedInAs: admin });
    expect((await screen.findByText("Failed workflows")).closest("a")).toHaveAttribute("href", "/workflows?status=failed");
    expect(screen.getByText("Awaiting my approval", { selector: "span" }).closest("a")).toHaveAttribute("href", "/requests?tab=approvals");
    expect(screen.getByText("Open tickets").closest("a")).toHaveAttribute("href", "/tickets?open_only=1");
    expect(screen.getByText("Active").closest("a")).toHaveAttribute("href", "/identities?status=active");
  });

  it("shows a manager their approvals and assigned reviews", async () => {
    mockApi({
      "GET /auth/me": () => manager,
      "GET /access-requests": (u) =>
        u.includes("scope=approvals")
          ? page([{ id: 3, employee_name: "Jordan Patel", group_name: "LedgerFlow - Administrator", request_type: "grant", risk_level: "high", status: "pending", current_stage: "manager", created_at: "2026-12-10T10:00:00Z" }])
          : page([]),
      "GET /certifications/my-items": () => [
        { id: 5, campaign_id: 2, employee_name: "Ava Chen", group_name: "LedgerFlow - Approver", campaign_name: "Q4 2026 Privileged Access Review", due_date: "2026-12-31", decision: "pending" },
      ],
      "GET /employees/me": () => ({ id: 61, employment_status: "active", ad_username: "syn_marcus", employee_number: "SYN-1061" }),
      "GET /employees/61/access": () => [],
      "GET /tickets": () => page([]),
    });
    renderApp("/", { loggedInAs: manager });
    expect(await screen.findByRole("link", { name: /#3 · Jordan Patel · LedgerFlow - Administrator/ })).toHaveAttribute("href", "/requests/3");
    expect(await screen.findByRole("link", { name: /Ava Chen · LedgerFlow - Approver/ })).toHaveAttribute("href", "/governance/campaigns/2");
  });

  it("shows an employee their own access, requests and shortcuts", async () => {
    mockApi({
      "GET /auth/me": () => employeeUser,
      "GET /employees/me": () => ({ id: 8, employment_status: "active", ad_username: "syn_maya_1008", employee_number: "SYN-1008" }),
      "GET /employees/8/access": () => [
        { membership_id: 1, group_id: 1, group_name: "CloudVault - Standard User", application_id: 1, application_name: "CloudVault", risk_level: "low", status: "active", assigned_at: "2026-12-01T00:00:00Z" },
        { membership_id: 2, group_id: 2, group_name: "DataPulse BI - Standard User", application_id: 2, application_name: "DataPulse BI", risk_level: "low", status: "active", assigned_at: "2026-12-01T00:00:00Z" },
      ],
      "GET /access-requests": () => page([{ id: 1, group_name: "IdentiaCore Directory - Administrator", status: "approved", current_stage: null, created_at: "2026-12-01T00:00:00Z" }]),
      "GET /tickets": (u) => (u.includes("open_only=true") ? page([], 1) : page([{ id: 1, ticket_number: "INC-SYN-1001", short_description: "Locked out after password expiry", category: "account_lockout", status: "open" }])),
    });
    renderApp("/", { loggedInAs: employeeUser });
    expect(await screen.findByRole("heading", { name: "Welcome, Synthetic Employee" })).toBeInTheDocument();
    const access = (await screen.findByRole("heading", { name: "My access" })).closest("section")!;
    expect(await within(access).findByText("CloudVault")).toBeInTheDocument();
    expect(screen.getByText("Applications I can use").closest("a")).toHaveTextContent("2");
    expect(await screen.findByRole("link", { name: /#1 · IdentiaCore Directory - Administrator/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Request access/ })).toHaveAttribute("href", "/requests?new=1");
    expect(screen.getByRole("link", { name: /Get help/ })).toHaveAttribute("href", "/tickets?new=1");
  });
});

describe("shared components", () => {
  it("keeps tab state in the address and supports arrow keys", async () => {
    mockApi({ "GET /auth/me": () => analyst, "GET /access-requests": () => page([]), "GET /rbac/roles": () => [] });
    renderApp("/requests?tab=all", { loggedInAs: analyst });
    const all = await screen.findByRole("tab", { name: "All requests" });
    expect(all).toHaveAttribute("aria-selected", "true");
    all.focus();
    await userEvent.setup().keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Roles" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Roles" })).toHaveFocus();
  });

  it("opens the new-request form from a dashboard shortcut", async () => {
    mockApi({ "GET /auth/me": () => employeeUser, "GET /access-requests": () => page([]), "GET /rbac/groups": () => [] });
    renderApp("/requests?new=1", { loggedInAs: employeeUser });
    expect(await screen.findByRole("button", { name: /Cancel/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "New request" })).not.toBeInTheDocument();
  });

  it("traps focus in confirmation dialogs and closes them on Escape", async () => {
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /employees/8/access": () => [],
      "GET /employees/8/requests": () => [],
      "GET /employees/8/tickets": () => [],
      "GET /employees/8": () => ({ id: 8, name: "Maya Kim", employee_number: "SYN-1008", email: "m@identia.local", job_title: "Specialist", department_id: 2, manager_id: 2, employment_status: "active", ad_username: "syn_maya", ad_account_locked: false, ad_account_enabled: true, department_name: "Information Security", manager_name: "Elena Rostova", direct_report_count: 0, created_at: "2026-12-01T00:00:00Z" }),
    });
    renderApp("/identities/8", { loggedInAs: analyst });
    const user = userEvent.setup();
    const open = await screen.findByRole("button", { name: /Deactivate/ });
    await user.click(open);
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("textbox")).toHaveFocus();
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(open).toHaveFocus();
  });
});

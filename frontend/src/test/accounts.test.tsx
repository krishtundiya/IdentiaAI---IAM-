import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { analyst, employeeUser, mockApi, renderApp } from "./helpers";

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

const admin = { ...analyst, id: 1, email: "admin@identia.local", full_name: "Synthetic SysAdmin", role: "System Administrator" };
const users = [
  admin,
  { ...employeeUser },
  { id: 9, email: "ops@identia.local", full_name: "Ops Analyst", role: "IAM Analyst", employee_id: null, is_active: true },
];
const page = () => ({ items: users, total: users.length, limit: 25, offset: 0 });

describe("changing your own password", () => {
  it("checks the new password, sends both passwords and keeps the session with the new token", async () => {
    let body: unknown = null;
    mockApi({
      "GET /auth/me": () => employeeUser,
      "GET /employees/me": () => ({}),
      "POST /auth/change-password": (_u, init) => {
        body = JSON.parse(String(init?.body));
        return { access_token: "fresh-token", expires_at: "2026-12-12T00:00:00Z", user: employeeUser };
      },
    });
    renderApp("/knowledge", { loggedInAs: employeeUser });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^Account menu:/ }));
    await user.click(screen.getByRole("button", { name: "Change password" }));
    const dialog = screen.getByRole("dialog", { name: "Change password" });
    const submit = within(dialog).getByRole("button", { name: "Change password" });
    await user.type(within(dialog).getByLabelText("Current password"), "Employee-Demo-2026!");
    await user.type(within(dialog).getByLabelText("New password"), "too-short");
    expect(within(dialog).getByText("9 of at least 12 characters")).toBeInTheDocument();
    expect(submit).toBeDisabled();
    await user.type(within(dialog).getByLabelText("New password"), "-but-now-long");
    await user.type(within(dialog).getByLabelText("Confirm new password"), "different");
    expect(within(dialog).getByText("The passwords do not match.")).toBeInTheDocument();
    await user.clear(within(dialog).getByLabelText("Confirm new password"));
    await user.type(within(dialog).getByLabelText("Confirm new password"), "too-short-but-now-long");
    await user.click(submit);
    await waitFor(() =>
      expect(body).toEqual({ current_password: "Employee-Demo-2026!", new_password: "too-short-but-now-long" }),
    );
    expect(await screen.findByText(/Password changed/)).toBeInTheDocument();
    expect(sessionStorage.getItem("identia.session")).toBe("fresh-token");
    expect(screen.queryByRole("dialog", { name: "Change password" })).not.toBeInTheDocument();
  });

  it("shows the server's reason when the change is refused", async () => {
    mockApi({
      "GET /auth/me": () => employeeUser,
      "POST /auth/change-password": () =>
        new Response(JSON.stringify({ message: "Current password is incorrect." }), { status: 400 }),
    });
    renderApp("/knowledge", { loggedInAs: employeeUser });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^Account menu:/ }));
    await user.click(screen.getByRole("button", { name: "Change password" }));
    const dialog = screen.getByRole("dialog", { name: "Change password" });
    await user.type(within(dialog).getByLabelText("Current password"), "wrong");
    await user.type(within(dialog).getByLabelText("New password"), "a-long-new-password");
    await user.type(within(dialog).getByLabelText("Confirm new password"), "a-long-new-password");
    await user.click(within(dialog).getByRole("button", { name: "Change password" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Current password is incorrect.");
    expect(sessionStorage.getItem("identia.session")).toBe("test-token");
  });
});

describe("account administration", () => {
  it("offers no actions on your own account and disables another with a reason", async () => {
    let body: unknown = null;
    mockApi({
      "GET /auth/me": () => admin,
      "GET /admin/users": page,
      "PATCH /admin/users/4": (_u, init) => {
        body = JSON.parse(String(init?.body));
        return { ...employeeUser, is_active: false };
      },
    });
    renderApp("/admin", { loggedInAs: admin });
    const table = await screen.findByRole("table", { name: "Application users" });
    expect(within(table).queryByRole("group", { name: "Actions for Synthetic SysAdmin" })).not.toBeInTheDocument();
    expect(within(table).getByText("You")).toBeInTheDocument();
    const user = userEvent.setup();
    const actions = within(table).getByRole("group", { name: "Actions for Synthetic Employee" });
    await user.click(within(actions).getByRole("button", { name: "Disable" }));
    const dialog = screen.getByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Disable account" });
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByRole("textbox"), "Security investigation");
    await user.click(confirm);
    await waitFor(() => expect(body).toEqual({ is_active: false, reason: "Security investigation" }));
    expect(await screen.findByText("Synthetic Employee disabled.")).toBeInTheDocument();
  });

  it("does not offer identity roles to an operator account", async () => {
    let body: unknown = null;
    mockApi({
      "GET /auth/me": () => admin,
      "GET /admin/users": page,
      "PATCH /admin/users/9": (_u, init) => {
        body = JSON.parse(String(init?.body));
        return { ...users[2], role: "System Administrator" };
      },
    });
    renderApp("/admin", { loggedInAs: admin });
    const user = userEvent.setup();
    const actions = await screen.findByRole("group", { name: "Actions for Ops Analyst" });
    await user.click(within(actions).getByRole("button", { name: "Change role" }));
    const dialog = screen.getByRole("dialog", { name: "Change role for Ops Analyst" });
    const options = within(dialog).getAllByRole("option").map((o) => o.textContent);
    expect(options).toEqual(["System Administrator", "IAM Analyst (current)"]);
    await user.selectOptions(within(dialog).getByLabelText("Role"), "System Administrator");
    await user.type(within(dialog).getByLabelText("Reason (required)"), "Cover for leave");
    await user.click(within(dialog).getByRole("button", { name: "Change role" }));
    await waitFor(() => expect(body).toEqual({ role: "System Administrator", reason: "Cover for leave" }));
    expect(await screen.findByText("Ops Analyst is now System Administrator.")).toBeInTheDocument();
  });

  it("shows a reset password once", async () => {
    mockApi({
      "GET /auth/me": () => admin,
      "GET /admin/users": page,
      "POST /admin/users/4/reset-password": () => ({ temporary_password: "Tmp-abcdefgh12345" }),
    });
    renderApp("/admin", { loggedInAs: admin });
    const user = userEvent.setup();
    const actions = await screen.findByRole("group", { name: "Actions for Synthetic Employee" });
    await user.click(within(actions).getByRole("button", { name: "Reset password" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByRole("textbox"), "Verified by phone");
    await user.click(within(dialog).getByRole("button", { name: "Reset password" }));
    const shown = await screen.findByRole("dialog", { name: "Temporary password" });
    expect(within(shown).getByLabelText("Temporary password")).toHaveTextContent("Tmp-abcdefgh12345");
    await user.click(within(shown).getByRole("button", { name: "Done" }));
    expect(screen.queryByText("Tmp-abcdefgh12345")).not.toBeInTheDocument();
  });
});

describe("applications catalogue", () => {
  const catalogue = [
    {
      id: 1,
      name: "LedgerFlow",
      application_type: "Finance",
      description: null,
      is_active: true,
      connector_status: "online",
      groups: [
        { id: 11, name: "LedgerFlow - Viewer", description: null, risk_level: "low", holders: 40, entitlements: [{ name: "ent:ledger:read", risk_level: "low" }] },
        { id: 12, name: "LedgerFlow - Approver", description: "Approves payments", risk_level: "high", holders: 3, entitlements: [{ name: "ent:ledger:approve", risk_level: "high" }] },
      ],
    },
    { id: 2, name: "PulseHR", application_type: "HR", description: null, is_active: true, connector_status: "offline", groups: [{ id: 21, name: "PulseHR - User", description: null, risk_level: "low", holders: 90, entitlements: [] }] },
  ];

  it("lists groups by risk with holders and filters by search and risk", async () => {
    mockApi({ "GET /auth/me": () => analyst, "GET /rbac/applications": () => catalogue });
    renderApp("/applications", { loggedInAs: analyst });
    expect(await screen.findByText("2 applications · 3 access groups · 133 active assignments")).toBeInTheDocument();
    const ledger = screen.getByRole("table", { name: "LedgerFlow access groups" });
    const rows = within(ledger).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("LedgerFlow - Approver");
    expect(rows[0]).toHaveTextContent("ent:ledger:approve");
    expect(rows[0]).toHaveTextContent("3");
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Group risk"), "high");
    expect(screen.queryByRole("table", { name: "PulseHR access groups" })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Group risk"), "");
    await user.type(screen.getByLabelText("Search"), "pulse");
    expect(screen.getByRole("table", { name: "PulseHR access groups" })).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "LedgerFlow access groups" })).not.toBeInTheDocument();
    await user.clear(screen.getByLabelText("Search"));
    await user.type(screen.getByLabelText("Search"), "nothing-like-this");
    expect(screen.getByText("No access groups match these filters.")).toBeInTheDocument();
  });

  it("is not in an employee's navigation and the page is refused", async () => {
    mockApi({ "GET /auth/me": () => employeeUser });
    renderApp("/applications", { loggedInAs: employeeUser });
    expect(await screen.findByText(/do not have permission/)).toBeInTheDocument();
    expect(within(screen.getByRole("navigation", { name: "Main" })).queryByText("Applications")).not.toBeInTheDocument();
  });
});

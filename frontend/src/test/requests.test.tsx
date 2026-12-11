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

const summary = {
  id: 12,
  employee_id: 8,
  employee_name: "Maya Kim",
  employee_number: "SYN-1008",
  group_id: 10,
  group_name: "CloudVault - Administrator",
  application_name: "CloudVault",
  risk_level: "high",
  privileged: true,
  request_type: "grant",
  status: "pending",
  current_stage: "manager",
  required_stages: 2,
  justification: "Needs admin for the migration project.",
  requested_by_name: "Synthetic Employee",
  created_at: "2026-12-09T10:00:00Z",
  updated_at: null,
  provisioned_at: null,
};

const detail = (over = {}) => ({
  ...summary,
  approvals: [],
  provisioning_error: null,
  policy_checks: null,
  workflow_id: null,
  can_decide: false,
  can_cancel: false,
  can_provision: false,
  ...over,
});

const page = (items: object[]) => ({ items, total: items.length, limit: 25, offset: 0 });

describe("Access requests", () => {
  it("shows employees only their own requests with the approval stage", async () => {
    mockApi({
      "GET /auth/me": () => employeeUser,
      "GET /access-requests": () => page([summary]),
    });
    renderApp("/requests", { loggedInAs: employeeUser });
    expect(await screen.findByText("Maya Kim")).toBeInTheDocument();
    expect(screen.getByText("Manager approval (1 of 2)")).toBeInTheDocument();
    const tabs = screen.getAllByRole("tab").map((t) => t.textContent);
    expect(tabs).toEqual(["My requests", "Roles"]);
  });

  it("warns that privileged access needs two approvals when requesting", async () => {
    const spy = mockApi({
      "GET /auth/me": () => employeeUser,
      "GET /access-requests": () => page([]),
      "GET /rbac/groups": () => [
        { group_id: 10, group_name: "CloudVault - Administrator", application: "CloudVault", risk_level: "high", description: null },
      ],
      "POST /access-requests": () => detail(),
      "GET /access-requests/12": () => detail({ can_cancel: true }),
    });
    renderApp("/requests", { loggedInAs: employeeUser });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /New request/ }));
    await user.selectOptions(await screen.findByLabelText("Access group"), "10");
    expect(screen.getByRole("note")).toHaveTextContent(/separate IAM approval/);
    await user.type(screen.getByLabelText("Business justification"), "Migration project admin work");
    await user.click(screen.getByRole("button", { name: "Submit request" }));
    await waitFor(() => {
      const call = spy.mock.calls.find(([u, i]) => String(u).endsWith("/access-requests") && i?.method === "POST");
      expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({ group_id: 10, request_type: "grant", employee_id: 8 });
    });
    expect(await screen.findByText("Request #12 submitted.")).toBeInTheDocument();
  });

  it("lets a manager approve the manager stage; IAM approval is still required", async () => {
    let decided = false;
    let body: unknown = null;
    mockApi({
      "GET /auth/me": () => manager,
      "GET /access-requests/12": () => detail({ can_decide: true }),
      "POST /access-requests/12/decision": (_u, init) => {
        decided = true;
        body = JSON.parse(String(init?.body));
        return detail({
          current_stage: "iam",
          approvals: [{ stage: "manager", decision: "approved", comments: "Approved", approver_name: "Synthetic Manager", decided_at: "2026-12-10T10:00:00Z" }],
        });
      },
    });
    renderApp("/requests/12", { loggedInAs: manager });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Approve/ }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(/separate IAM approval is still needed/);
    // An approval comment is optional and is sent with the decision.
    await user.type(within(dialog).getByLabelText("Comment (optional)"), "Needed for quarter-end close");
    await user.click(within(dialog).getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(decided).toBe(true));
    expect(body).toMatchObject({ decision: "approved", comments: "Needed for quarter-end close" });
    expect(await screen.findByText("Request is now pending (iam stage).")).toBeInTheDocument();
    expect(screen.getByLabelText("Submitted: done")).toBeInTheDocument();
    expect(screen.getByLabelText("Manager approval: done")).toHaveTextContent(/Approved by Synthetic Manager on/);
    expect(screen.getByLabelText("IAM approval: in progress")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Provision/ })).not.toBeInTheDocument();
  });

  it("requires a comment to reject", async () => {
    mockApi({
      "GET /auth/me": () => manager,
      "GET /access-requests/12": () => detail({ can_decide: true }),
    });
    renderApp("/requests/12", { loggedInAs: manager });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Reject/ }));
    expect(within(screen.getByRole("dialog")).getByRole("button", { name: "Reject" })).toBeDisabled();
  });

  it("shows failed policy checks when provisioning is blocked", async () => {
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /access-requests/12": () => detail({ status: "approved", current_stage: null, can_provision: true }),
      "POST /access-requests/12/provision": () =>
        detail({
          status: "policy_blocked",
          current_stage: null,
          provisioning_error: "No segregation-of-duties conflict: Payments vs Approvals",
          policy_checks: [
            { check: "Request is approved", passed: true, detail: "approved" },
            { check: "No segregation-of-duties conflict", passed: false, detail: "Payments vs Approvals" },
          ],
        }),
    });
    renderApp("/requests/12", { loggedInAs: analyst });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Provision/ }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Provision" }));
    expect(await screen.findByText("Request is now policy blocked.")).toBeInTheDocument();
    expect(screen.getByLabelText("Provisioning: stopped")).toHaveTextContent(/Payments vs Approvals/);
    expect(screen.getByLabelText("failed")).toBeInTheDocument();
  });
});

describe("Effective access", () => {
  it("explains each membership and flags excess and SoD conflicts", async () => {
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /employees/8/access": () => [],
      "GET /employees/8/requests": () => [],
      "GET /employees/8/tickets": () => [],
      "GET /employees/8": () => ({
        id: 8, employee_number: "SYN-1008", name: "Maya Kim", email: "maya@identia.local", job_title: "Specialist",
        department_id: 2, manager_id: 2, employment_status: "active", ad_username: "syn_maya",
        ad_account_locked: false, ad_account_enabled: true, department_name: "Finance", manager_name: "Elena Rostova",
        direct_report_count: 0, created_at: "2026-12-01T00:00:00Z",
      }),
      "GET /rbac/roles": () => [],
      "GET /rbac/employees/8/effective-access": () => ({
        employee_id: 8, employee_name: "Maya Kim", department: "Finance",
        department_roles: ["All Staff Baseline", "Finance Analyst"], assigned_roles: [],
        actual: [
          { group_id: 5, group_name: "LedgerFlow - Standard User", application: "LedgerFlow", risk_level: "low", basis: "role", roles: ["Finance Analyst"], entitlements: ["Post journals"] },
          { group_id: 11, group_name: "CodeForge - Administrator", application: "CodeForge", risk_level: "high", basis: "unexplained", roles: [], entitlements: ["Merge to main"] },
        ],
        missing: [{ group_id: 15, group_name: "DataPulse BI - Standard User", application: "DataPulse BI", risk_level: "low", roles: ["Finance Analyst"] }],
        excess: [{ group_id: 11, group_name: "CodeForge - Administrator", application: "CodeForge", risk_level: "high", basis: "unexplained", roles: [], entitlements: ["Merge to main"] }],
        sod_conflicts: [{ rule: "Payments vs Approvals", severity: "high", entitlements: ["Create payment", "Approve payment"] }],
      }),
    });
    renderApp("/identities/8", { loggedInAs: analyst });
    await userEvent.click(await screen.findByRole("tab", { name: "Effective access" }));
    expect(await screen.findByText("1 missing · 1 excess · 1 SoD conflicts")).toBeInTheDocument();
    expect(screen.getByText("Unexplained")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Payments vs Approvals");
    expect(screen.getByText(/DataPulse BI — DataPulse BI - Standard User/)).toBeInTheDocument();
  });
});

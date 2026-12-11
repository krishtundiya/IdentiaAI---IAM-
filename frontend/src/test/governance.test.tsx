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

const item = {
  id: 41,
  campaign_id: 7,
  employee_id: 30,
  employee_name: "Aarav Rivera",
  employee_number: "SYN-1021",
  department: "Finance",
  employment_status: "active",
  group_id: 6,
  group_name: "LedgerFlow - Administrator",
  application: "LedgerFlow",
  risk_level: "high",
  basis: "unexplained",
  reviewer_user_id: 3,
  reviewer_name: "Synthetic Manager",
  decision: "pending",
  comments: null,
  decided_at: null,
  decided_by_name: null,
  access_request_id: null,
  remediation_status: null,
  sod_rules: ["Payment Creation vs Payment Approval"],
  can_decide: true,
};

const campaign = {
  id: 7,
  name: "Q4 2026 Privileged Access Review",
  description: null,
  status: "active",
  start_date: "2026-12-01",
  due_date: "2026-12-31",
  scope_type: "privileged",
  scope_id: null,
  scope_label: "Privileged (high/critical) access",
  reviewer_strategy: "manager",
  created_by_name: "Synthetic IAM Analyst",
  created_at: "2026-12-01T00:00:00Z",
  completed_at: null,
  overdue: false,
  total: 7,
  pending: 4,
  investigate: 1,
  retain: 1,
  revoke: 1,
  completed: 2,
  percent_complete: 28.6,
  revocations: { fulfilled: 0, awaiting_provisioning: 1, policy_blocked: 0 },
};

const conflict = {
  id: 3,
  status: "open",
  status_note: null,
  detected_at: "2026-12-10T00:00:00Z",
  last_seen_at: "2026-12-10T00:00:00Z",
  resolved_at: null,
  updated_by_name: null,
  rule_id: 1,
  rule_name: "Payment Creation vs Payment Approval",
  severity: "critical",
  entitlement_a: "ent:finance:payment_create",
  entitlement_b: "ent:finance:payment_approve",
  employee_id: 30,
  employee_name: "Aarav Rivera",
  employee_number: "SYN-1021",
  department: "Finance",
  employment_status: "active",
  via_a: [{ group_id: 5, group_name: "LedgerFlow - Standard User", application: "LedgerFlow" }],
  via_b: [{ group_id: 6, group_name: "LedgerFlow - Administrator", application: "LedgerFlow" }],
  explanation:
    "Aarav Rivera holds ent:finance:payment_create (via LedgerFlow - Standard User) and ent:finance:payment_approve (via LedgerFlow - Administrator).",
  remediation: "Remove LedgerFlow - Administrator unless the person is a designated payment approver.",
};
const disclaimer = "Rules are demonstrative policies configured in this simulator; not a regulatory compliance determination.";

describe("Access governance", () => {
  it("hides governance from employees", async () => {
    mockApi({ "GET /auth/me": () => employeeUser });
    renderApp("/governance", { loggedInAs: employeeUser });
    expect(await screen.findByText(/do not have permission/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Certifications & SoD|Access reviews/ })).not.toBeInTheDocument();
  });

  it("lets a reviewer revoke with a mandatory comment and explains the removal process", async () => {
    let body: unknown = null;
    mockApi({
      "GET /auth/me": () => manager,
      "GET /certifications/my-items": () => [{ ...item, campaign_name: campaign.name, due_date: campaign.due_date }],
      "POST /certifications/7/items/41/decision": (_u, init) => {
        body = JSON.parse(String(init?.body));
        return { ...item, decision: "revoke", comments: "Not an approver", access_request_id: 88, remediation_status: "approved", can_decide: false };
      },
    });
    renderApp("/governance", { loggedInAs: manager });
    const row = await screen.findByRole("row", { name: /Aarav Rivera, LedgerFlow - Administrator/ });
    expect(within(row).getByText(/SoD: Payment Creation vs Payment Approval/)).toBeInTheDocument();
    expect(within(row).getByText("Unexplained")).toBeInTheDocument();
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["My reviews", "Campaigns"]);
    const user = userEvent.setup();
    await user.click(within(row).getByRole("button", { name: /Revoke/ }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(/policy-checked process/);
    const confirm = within(dialog).getByRole("button", { name: "Revoke" });
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByRole("textbox"), "Not an approver");
    await user.click(confirm);
    await waitFor(() => expect(body).toEqual({ decision: "revoke", comments: "Not an approver" }));
    expect(await screen.findByText(/Recorded "revoke" for Aarav Rivera/)).toBeInTheDocument();
  });

  it("shows campaign progress, reviewer progress and staff actions", async () => {
    let remediated = false;
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /certifications/7/items": () => [
        { ...item, can_decide: false },
        { ...item, id: 42, decision: "revoke", comments: "Not needed", access_request_id: 88, remediation_status: "approved", can_decide: false },
      ],
      "GET /certifications/7": () => ({
        ...campaign,
        can_manage: true,
        reviewers: [{ reviewer_user_id: 3, reviewer_name: "Synthetic Manager", total: 4, completed: 1 }],
      }),
      "POST /certifications/7/remediate": () => {
        remediated = true;
        return { fulfilled: 1 };
      },
    });
    renderApp("/governance/campaigns/7", { loggedInAs: analyst });
    expect(await screen.findByText("2 of 7 decided (28.6%)")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Campaign progress" })).toHaveAttribute("aria-valuenow", "28.6");
    expect(screen.getByRole("progressbar", { name: "Synthetic Manager progress" })).toHaveAttribute("aria-valuenow", "25");
    expect(screen.getByRole("button", { name: /Export CSV/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Removal request #88" })).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /Remove revoked access \(1\)/ }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Remove access" }));
    await waitFor(() => expect(remediated).toBe(true));
    expect(await screen.findByText("Removal run finished: 1 fulfilled.")).toBeInTheDocument();
  });

  it("keeps the item filter in the address and asks for every item under All", async () => {
    const urls: string[] = [];
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /certifications/7/items": (u) => {
        urls.push(String(u));
        return [{ ...item, can_decide: false }];
      },
      "GET /certifications/7": () => ({ ...campaign, can_manage: true, reviewers: [] }),
    });
    renderApp("/governance/campaigns/7?items=all", { loggedInAs: analyst });
    expect(await screen.findByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(urls.length).toBeGreaterThan(0));
    expect(urls.every((u) => !u.includes("decision="))).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Revoked" }));
    await waitFor(() => expect(urls.some((u) => u.includes("decision=revoke"))).toBe(true));
    expect(screen.getByRole("region", { name: "Campaign totals" })).toHaveTextContent(/Pending/);
  });

  it("explains SoD conflicts; only admins can accept risk", async () => {
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /certifications/my-items": () => [],
      "GET /sod/conflicts": () => ({ disclaimer, items: [conflict] }),
    });
    renderApp("/governance", { loggedInAs: analyst });
    await userEvent.click(await screen.findByRole("tab", { name: "SoD conflicts" }));
    const card = await screen.findByRole("listitem", { name: /Payment Creation vs Payment Approval — Aarav Rivera/ });
    expect(card).toHaveTextContent(/via LedgerFlow - Administrator/);
    expect(card).toHaveTextContent(/Recommended remediation: Remove LedgerFlow - Administrator/);
    expect(screen.getByText(disclaimer)).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Investigate" })).toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: "Accept risk" })).not.toBeInTheDocument();
  });

  it("lets an admin define a two-entitlement rule", async () => {
    let body: unknown = null;
    mockApi({
      "GET /auth/me": () => admin,
      "GET /certifications/my-items": () => [],
      "GET /sod/rules": () => [],
      "GET /sod/entitlements": () => [
        { id: 1, name: "ent:directory:write", risk_level: "high", description: null, groups: ["IdentiaCore Directory - Administrator"] },
        { id: 2, name: "ent:cloud:admin_iam", risk_level: "high", description: null, groups: ["CloudVault - Administrator"] },
      ],
      "POST /sod/rules": (_u, init) => {
        body = JSON.parse(String(init?.body));
        return { id: 9 };
      },
    });
    renderApp("/governance", { loggedInAs: admin });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "SoD rules" }));
    await user.click(await screen.findByRole("button", { name: /New rule/ }));
    const form = screen.getByRole("form", { name: "New SoD rule" });
    await user.type(within(form).getByLabelText("Rule name"), "Directory vs cloud admin");
    await user.selectOptions(within(form).getByLabelText("Entitlement A"), "1");
    await user.selectOptions(within(form).getByLabelText("Entitlement B"), "2");
    expect(form).toHaveTextContent("Flags anyone holding ent:directory:write and ent:cloud:admin_iam");
    await user.click(within(form).getByRole("button", { name: "Create rule" }));
    await waitFor(() =>
      expect(body).toMatchObject({ name: "Directory vs cloud admin", entitlement_a_id: 1, entitlement_b_id: 2, severity: "high" }),
    );
  });
});

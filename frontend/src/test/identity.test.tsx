import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { analyst, mockApi, renderApp } from "./helpers";

const employee = {
  id: 8, employee_number: "SYN-1008", name: "Maya Alvarez", email: "maya@identia.local", job_title: "Information Security Specialist",
  department_id: 2, manager_id: 3, employment_status: "active", ad_username: "syn_maya_1008", ad_account_locked: false,
  ad_account_enabled: true, department_name: "Information Security", manager_name: "Elena Rostova", direct_report_count: 0,
  created_at: "2026-12-01T00:00:00Z",
};
const membership = (id: number, app: string, group: string, risk: string) => ({
  membership_id: id, group_id: id, group_name: group, application_id: id, application_name: app, risk_level: risk, status: "active", assigned_at: "2026-12-01T00:00:00Z",
});

function mockProfile() {
  return mockApi({
    "GET /auth/me": () => analyst,
    "GET /employees/8/access": () => [membership(1, "ServiceBridge", "ServiceBridge - Standard User", "low"), membership(2, "CloudVault", "CloudVault - Administrator", "high")],
    "GET /employees/8/requests": () => [
      { id: 4, group_id: 9, group_name: "LedgerFlow - Administrator", application_name: "LedgerFlow", request_type: "grant", justification: "Quarter-end close", status: "pending", current_stage: "iam", created_at: "2026-12-05T00:00:00Z" },
    ],
    "GET /employees/8/tickets": () => [{ id: 1, ticket_number: "INC-SYN-1001", category: "account_lockout", priority: "high", status: "open", created_at: "2026-12-05T00:00:00Z" }],
    "GET /employees/8/history": () => [{ id: 1, action: "employee_updated", actor_user_id: 2, actor_name: "Synthetic IAM Analyst", created_at: "2026-12-06T10:00:00Z", details: { job_title: "Lead" } }],
    "GET /analytics/identities/8": () => ({ employee_id: 8, score: 40, level: "medium" }),
    "GET /employees/8": () => employee,
  });
}

describe("identity profile", () => {
  it("summarises the identity from its real access, requests and tickets", async () => {
    mockProfile();
    renderApp("/identities/8", { loggedInAs: analyst });
    expect(await screen.findByRole("heading", { level: 1, name: "Maya Alvarez" })).toBeInTheDocument();
    const glance = screen.getByRole("region", { name: "At a glance" });
    expect(await within(glance).findByText("2 active groups")).toBeInTheDocument();
    const tile = (label: string) => within(glance).getByText(label).parentElement!.parentElement!;
    expect(tile("Elevated access")).toHaveTextContent("1");
    expect(tile("Pending requests")).toHaveTextContent("1");
    expect(tile("Open tickets")).toHaveTextContent("1");
    expect(await within(glance).findByText("medium")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Elena Rostova" })).toHaveAttribute("href", "/identities/3");
  });

  it("sorts access, names requested groups and shows who changed the record", async () => {
    mockProfile();
    renderApp("/identities/8", { loggedInAs: analyst });
    const user = userEvent.setup();
    const sortApp = await screen.findByRole("button", { name: "Application" });
    await screen.findByText("CloudVault");
    await user.click(sortApp);
    expect(sortApp.closest("th")).toHaveAttribute("aria-sort", "ascending");
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("CloudVault");

    await user.click(screen.getByRole("tab", { name: "Requests" }));
    expect(await screen.findByText("LedgerFlow - Administrator")).toBeInTheDocument();
    expect(screen.getByText("Waiting on IAM team")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "History" }));
    expect(await screen.findByText(/by Synthetic IAM Analyst/)).toBeInTheDocument();
    expect(screen.getByText("Job title")).toBeInTheDocument();
  });
});

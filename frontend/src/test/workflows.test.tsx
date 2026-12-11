import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { analyst, employeeUser, mockApi, renderApp } from "./helpers";

const summary = {
  id: 5, workflow_type: "leaver", status: "failed", employee_id: 30, employee_name: "Ava Patel",
  employee_number: "SYN-1030", initiated_by_name: "Synthetic IAM Analyst", reason: "Contract ended",
  created_at: "2026-12-10T10:00:00Z", updated_at: null, completed_at: null, steps_total: 5, steps_done: 3, failed_steps: 1,
};
const step = (id: number, name: string, status: string, extra = {}) => ({
  id, step_order: id, step_name: name, step_type: "revoke", status, attempts: 1, error_message: null,
  group_id: null, access_request_id: null, result: null, can_retry: false, started_at: null, completed_at: null, ...extra,
});
const detail = {
  ...summary,
  params: {},
  report: { outcome: { granted: [], revoked: ["ServiceBridge - Standard User"], already_in_place: [], failed: [{ step: "CareChart Sim - Standard User", error: "Simulated connector for CareChart Sim is offline." }], not_provisioned: [] } },
  steps: [
    step(1, "Record termination", "completed", { step_type: "terminate" }),
    step(2, "Revoke ServiceBridge - Standard User", "completed", { result: { outcome: "revoked" } }),
    step(3, "Revoke CareChart Sim - Standard User", "failed", { error_message: "Simulated connector for CareChart Sim is offline.", can_retry: true }),
    step(4, "Generate offboarding report", "pending", { step_type: "complete" }),
  ],
};
const connectors = [{ application_id: 4, name: "CareChart Sim", status: "online" }];

describe("JML workflows", () => {
  it("lists workflows and shows failures", async () => {
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /workflows/connectors": () => connectors,
      "GET /workflows": () => ({ items: [summary], total: 1, limit: 25, offset: 0 }),
    });
    renderApp("/workflows", { loggedInAs: analyst });
    expect(await screen.findByText("Ava Patel")).toBeInTheDocument();
    expect(screen.getByText(/1 failed/)).toBeInTheDocument();
    // Analysts can see connectors but only admins can switch them.
    expect(screen.getByRole("button", { name: "CareChart Sim: online" })).toBeDisabled();
  });

  it("retries a failed step and shows the new state", async () => {
    let retried = false;
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /workflows/5": () => detail,
      "POST /workflows/5/steps/3/retry": () => {
        retried = true;
        return {
          ...detail, status: "completed", failed_steps: 0, steps_done: 4,
          steps: detail.steps.map((s) => ({ ...s, status: "completed", can_retry: false, error_message: null })),
        };
      },
    });
    renderApp("/workflows/5", { loggedInAs: analyst });
    const failedStep = await screen.findByRole("listitem", { name: "Step 3: Revoke CareChart Sim - Standard User" });
    expect(within(failedStep).getAllByText(/offline/).length).toBeGreaterThan(0);
    expect(screen.getByText("Offboarding report")).toBeInTheDocument();
    await userEvent.click(within(failedStep).getByRole("button", { name: /Retry/ }));
    await waitFor(() => expect(retried).toBe(true));
    expect(await screen.findByText(/Workflow is now completed/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Retry/ })).not.toBeInTheDocument();
  });

  it("links an approval step to the access request it waits on", async () => {
    const joiner = {
      ...detail, workflow_type: "joiner", status: "awaiting_approval",
      steps: [
        step(1, "Receive new identity", "completed", { step_type: "receive" }),
        step(2, "Approval: CloudVault - Administrator", "awaiting_approval", { step_type: "approval", access_request_id: 7 }),
      ],
    };
    mockApi({ "GET /auth/me": () => analyst, "GET /workflows/5": () => joiner });
    renderApp("/workflows/5", { loggedInAs: analyst });
    const approval = await screen.findByRole("listitem", { name: "Step 2: Approval: CloudVault - Administrator" });
    expect(within(approval).getByRole("link", { name: "Access request #7" })).toHaveAttribute("href", "/requests/7");
  });

  it("previews the mover access difference before starting", async () => {
    const spy = mockApi({
      "GET /auth/me": () => analyst,
      "GET /workflows/connectors": () => connectors,
      "GET /workflows": () => ({ items: [], total: 0, limit: 25, offset: 0 }),
      "GET /departments": () => [{ id: 3, name: "Finance", description: null }],
      "GET /employees": () => ({ items: [{ id: 30, name: "Ava Patel", employee_number: "SYN-1030" }], total: 1, limit: 8, offset: 0 }),
      "POST /workflows/mover/preview": () => ({
        retain: [{ group_id: 1, group_name: "IdentiaCore Directory - Standard User", application: "IdentiaCore Directory", risk_level: "low" }],
        remove: [{ group_id: 13, group_name: "CodeForge - Standard User", application: "CodeForge", risk_level: "low" }],
        request: [{ group_id: 5, group_name: "LedgerFlow - Standard User", application: "LedgerFlow", risk_level: "low" }],
        review: [],
        target_roles: ["All Staff Baseline", "Finance Analyst"],
      }),
    });
    renderApp("/workflows", { loggedInAs: analyst });
    await userEvent.click(await screen.findByRole("button", { name: "New mover" }));
    const form = screen.getByRole("form", { name: "Mover" });
    expect(within(form).getByRole("button", { name: /Start mover/ })).toBeDisabled();
    await userEvent.type(within(form).getByLabelText("Employee"), "Ava");
    await userEvent.click(await within(form).findByText(/Ava Patel/));
    await userEvent.selectOptions(within(form).getByLabelText("New department"), "3");
    await userEvent.click(within(form).getByRole("button", { name: /Preview access difference/ }));
    expect(await within(form).findByText("CodeForge - Standard User")).toBeInTheDocument();
    expect(within(form).getByText("Remove (1)")).toBeInTheDocument();
    expect(within(form).getByText(/Finance Analyst/)).toBeInTheDocument();
    expect(within(form).getByRole("button", { name: /Start mover/ })).toBeEnabled();
    expect(spy.mock.calls.some(([u, i]) => String(u).includes("/workflows/mover") && i?.method === "POST" && !String(u).includes("preview"))).toBe(false);
  });

  it("is not available to employees", async () => {
    mockApi({ "GET /auth/me": () => employeeUser });
    renderApp("/workflows", { loggedInAs: employeeUser });
    await waitFor(() => expect(screen.queryByRole("heading", { name: "Joiner · mover · leaver" })).not.toBeInTheDocument());
  });
});

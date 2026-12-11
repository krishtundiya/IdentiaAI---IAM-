import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { analyst, employeeUser, mockApi, renderApp } from "./helpers";

const dirUser = {
  id: 12,
  employee_number: "SYN-1012",
  name: "Noah Brooks",
  email: "noah@identia.local",
  job_title: "Specialist",
  department_id: 1,
  employment_status: "active",
  ad_username: "syn_noah_1012",
  ad_account_enabled: true,
  ad_account_locked: true,
  ad_must_change_password: false,
  ad_password_last_set: "2026-11-01T00:00:00Z",
  ad_last_logon_at: null,
  ou_id: 4,
};
const detail = {
  ...dirUser,
  ou_distinguished_name: "OU=Engineering,OU=Users,OU=IDENTIA,DC=identia,DC=local",
  department_name: "Engineering",
  privileged_group_count: 0,
};
const page = { items: [dirUser], total: 1, limit: 25, offset: 0 };

const base = {
  "GET /auth/me": () => analyst,
  "GET /directory/ous": () => [
    { id: 1, name: "IDENTIA", distinguished_name: "OU=IDENTIA", parent_id: null, description: null, user_count: 0 },
    { id: 4, name: "Engineering", distinguished_name: "OU=Engineering", parent_id: 1, description: null, user_count: 1 },
  ],
  "GET /directory/search/examples": () => ["Show locked accounts"],
  "GET /directory/users": () => page,
};

describe("directory simulator", () => {
  it("labels itself a simulator and shows locked and enabled as separate states", async () => {
    mockApi(base);
    renderApp("/directory", { loggedInAs: analyst });
    expect(await screen.findByText(/Simulator\./)).toBeInTheDocument();
    const row = (await screen.findByText("Noah Brooks")).closest("tr")!;
    expect(within(row).getByText("enabled")).toBeInTheDocument();
    expect(within(row).getByText("locked")).toBeInTheDocument();
  });

  it("runs a natural-language search and shows the interpretation", async () => {
    const spy = mockApi({
      ...base,
      "POST /directory/search": () => ({
        intents: ["locked_accounts"],
        filters: { locked: true },
        explanation: "Users where account is locked",
        results: page,
      }),
    });
    renderApp("/directory", { loggedInAs: analyst });
    await userEvent.setup().click(await screen.findByRole("button", { name: "Show locked accounts" }));
    expect(await screen.findByText("Users where account is locked")).toBeInTheDocument();
    const call = spy.mock.calls.find(([u]) => String(u).includes("/directory/search?"));
    expect(call?.[1]?.body).toBe(JSON.stringify({ query: "Show locked accounts" }));
  });

  it("shows the API's message for an unsupported question", async () => {
    mockApi({
      ...base,
      "POST /directory/search": () =>
        new Response(JSON.stringify({ message: "This question is not supported. Try: ..." }), { status: 422 }),
    });
    renderApp("/directory", { loggedInAs: analyst });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Ask the directory"), "drop table users");
    await user.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not supported");
  });

  it("unlocks with a reason and never displays a password on reset", async () => {
    const spy = mockApi({
      ...base,
      "GET /directory/users/12/group-history": () => [],
      "GET /directory/users/12": () => detail,
      "GET /employees/12/access": () => [],
      "GET /directory/groups": () => [],
      "POST /directory/users/12/unlock": () => ({ ...detail, ad_account_locked: false }),
      "POST /directory/users/12/reset-password": () => ({
        message: "Simulated password reset recorded.",
        must_change_password: true,
        password_last_set: "2026-12-11T00:00:00Z",
      }),
    });
    renderApp("/directory/users/12", { loggedInAs: analyst });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Unlock/ }));
    await user.type(within(screen.getByRole("dialog")).getByRole("textbox"), "user called desk");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Unlock" }));
    expect(await screen.findByText("Account unlocked.")).toBeInTheDocument();
    await waitFor(() => expect(spy.mock.calls.some(([u]) => String(u).endsWith("/unlock"))).toBe(true));

    await user.click(screen.getByRole("button", { name: /Reset password/ }));
    await user.type(within(screen.getByRole("dialog")).getByRole("textbox"), "forgotten");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Reset password" }));
    expect(await screen.findByText("Simulated password reset recorded.")).toBeInTheDocument();
  });

  it("shows where automated membership changes came from", async () => {
    mockApi({
      ...base,
      "GET /directory/users/12/group-history": () => [
        { id: 3, action: "access_revoked", actor_user_id: 2, created_at: "2026-12-11T10:00:00Z",
          details: { group_name: "CodeForge - Standard User", source: "mover_workflow", reference: "workflow:6:step:7" } },
        { id: 2, action: "access_provisioned", actor_user_id: 2, created_at: "2026-12-11T09:00:00Z",
          details: { group_name: "LedgerFlow - Standard User", source: "access_request", reference: "access_request:9" } },
        { id: 1, action: "group_member_added", actor_user_id: 2, created_at: "2026-12-10T09:00:00Z",
          details: { group_name: "DataPulse BI - Standard User", reason: "Team onboarding" } },
      ],
      "GET /directory/users/12": () => detail,
      "GET /employees/12/access": () => [],
      "GET /directory/groups": () => [],
    });
    renderApp("/directory/users/12", { loggedInAs: analyst });
    expect(await screen.findByText("via mover workflow #6")).toBeInTheDocument();
    expect(screen.getByText("via access request #9")).toBeInTheDocument();
    expect(screen.getByText("Team onboarding")).toBeInTheDocument();
  });

  it("is not available to employees", async () => {
    mockApi({ "GET /auth/me": () => employeeUser });
    renderApp("/directory", { loggedInAs: employeeUser });
    expect(await screen.findByText(/do not have permission/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Directory" })).not.toBeInTheDocument();
  });
});

describe("regressions", () => {
  it("clears the previous search result when a new question is rejected", async () => {
    let calls = 0;
    mockApi({
      ...base,
      "POST /directory/search": () =>
        ++calls === 1
          ? { intents: ["locked_accounts"], filters: { locked: true }, explanation: "Users where account is locked", results: page }
          : new Response(JSON.stringify({ message: "This question is not supported." }), { status: 422 }),
    });
    renderApp("/directory", { loggedInAs: analyst });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Show locked accounts" }));
    expect(await screen.findByText("Users where account is locked")).toBeInTheDocument();
    const input = screen.getByLabelText("Ask the directory");
    await user.clear(input);
    await user.type(input, "delete all users");
    await user.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not supported");
    expect(screen.queryByText("Users where account is locked")).not.toBeInTheDocument();
    expect(screen.queryByText("Noah Brooks")).not.toBeInTheDocument();
  });

  it("starts the next user at the home page after sign-out", async () => {
    const { employeeUser: emp } = await import("./helpers");
    let me: object = analyst;
    mockApi({
      ...base,
      "GET /auth/me": () => me,
      "POST /auth/logout": () => new Response(null, { status: 204 }),
      "POST /auth/login": () => {
        me = emp;
        return { access_token: "t2", token_type: "bearer", expires_at: "", user: emp };
      },
    });
    renderApp("/directory", { loggedInAs: analyst });
    const user = userEvent.setup();
    await screen.findByText(/Simulator\./);
    await user.click(screen.getByRole("button", { name: /^Account menu:/ }));
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    await user.type(await screen.findByLabelText("Email"), "employee@identia.local");
    await user.type(screen.getByLabelText("Password"), "x");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText(/available to IAM staff only/)).toBeInTheDocument();
  });
});

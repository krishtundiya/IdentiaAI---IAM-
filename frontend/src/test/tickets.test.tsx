import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { analyst, employeeUser, mockApi, renderApp } from "./helpers";

const meta = {
  categories: ["Account Unlock", "Password Reset", "Other IAM Incident"],
  priorities: ["low", "medium", "high", "critical"],
  statuses: ["open", "in_progress", "pending_info", "escalated", "resolved", "closed"],
  escalation_teams: ["Directory Services", "Security Operations"],
  assignees: [{ id: 2, full_name: "Synthetic IAM Analyst", role: "IAM Analyst" }],
  ai_provider: "mock",
};
const summary = {
  id: 7,
  ticket_number: "IAM-100007",
  employee_id: 10,
  short_description: "Locked out after password change",
  category: "Account Unlock",
  priority: "high",
  status: "open",
  assigned_to_user_id: null,
  escalated_to_team: null,
  created_at: "2026-12-01T09:00:00Z",
  updated_at: null,
};
const detail = {
  ...summary,
  description: "SYN-1010 is locked out after a password change.",
  employee_name: "Ava Patel",
  employee_number: "SYN-1010",
  reported_by_user_id: 4,
  reported_by_name: "Synthetic Employee",
  assigned_to_name: null,
  escalation_count: 0,
  resolution_notes: null,
  closure_notes: null,
  resolved_at: null,
  closed_at: null,
  allowed_transitions: ["in_progress", "pending_info", "resolved"],
  comments: [
    { id: 1, author_user_id: 2, author_name: "Synthetic IAM Analyst", body: "Checking DC logs", is_internal: true, created_at: "2026-12-01T09:05:00Z" },
  ],
  events: [{ id: 1, actor_user_id: 4, event_type: "created", from_value: null, to_value: "open", note: null, created_at: "2026-12-01T09:00:00Z" }],
};
const aiResult = {
  id: 3,
  provider: "mock",
  model_name: "deterministic-rules-v1",
  created_at: "2026-12-01T09:10:00Z",
  needs_human_review: false,
  fallback_reason: null,
  label: "AI suggestion — recommendation only; an analyst must review and decide.",
  analysis: {
    category: "Account Unlock",
    affected_application: null,
    extracted_identifiers: { employee_numbers: ["SYN-1010"], emails: [], usernames: [] },
    missing_information: [],
    recommended_priority: "high",
    troubleshooting_steps: ["Confirm identity", "Check lockout source"],
    sop_references: [{ chunk_id: 1, document_id: 1, title: "Account Unlock SOP" }],
    escalation_team: "None",
    suggested_resolution_note: "Unlocked after verification.",
    confidence: 0.88,
    rationale: "Matched lockout keywords.",
  },
  feedback: null,
};

describe("IAM tickets", () => {
  it("lists tickets with filters and opens a ticket", async () => {
    const spy = mockApi({
      "GET /auth/me": () => analyst,
      "GET /tickets/meta": () => meta,
      "GET /tickets": () => ({ items: [summary], total: 1, limit: 25, offset: 0 }),
    });
    renderApp("/tickets", { loggedInAs: analyst });
    expect(await screen.findByText("IAM-100007")).toBeInTheDocument();
    expect(screen.getByText("Assigned to me")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Category"), "Account Unlock");
    await waitFor(() =>
      expect(spy.mock.calls.some(([u]) => String(u).includes("category=Account+Unlock"))).toBe(true),
    );
  });

  it("lets an employee raise a ticket without staff-only controls", async () => {
    const spy = mockApi({
      "GET /auth/me": () => employeeUser,
      "GET /tickets/meta": () => ({ ...meta, assignees: [] }),
      "GET /tickets": () => ({ items: [], total: 0, limit: 25, offset: 0 }),
      "POST /tickets": () => new Response(JSON.stringify(detail), { status: 201 }),
      "GET /tickets/7": () => ({ ...detail, comments: [], allowed_transitions: [] }),
    });
    renderApp("/tickets", { loggedInAs: employeeUser });
    expect(await screen.findByText("No tickets match these filters.")).toBeInTheDocument();
    expect(screen.queryByText("Assigned to me")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /New ticket/ }));
    const form = screen.getByRole("form", { name: "New ticket" });
    const [shortInput] = within(form).getAllByRole("textbox");
    await userEvent.type(shortInput, "Locked out of laptop");
    await userEvent.type(within(form).getAllByRole("textbox")[1], "I am locked out after a password change.");
    await userEvent.click(within(form).getByRole("button", { name: "Create ticket" }));
    expect(await screen.findByText(/IAM-100007/)).toBeInTheDocument();
    const post = spy.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(post![1]!.body)).employee_id).toBeUndefined();
    expect(screen.queryByText("AI ticket analysis")).not.toBeInTheDocument();
    expect(screen.queryByText("Resolve")).not.toBeInTheDocument();
  });

  it("shows AI analysis as a labelled suggestion and records analyst feedback", async () => {
    let feedbackBody: Record<string, unknown> | null = null;
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /tickets/meta": () => meta,
      "GET /tickets/7/ai-results": () => (feedbackBody ? [{ ...aiResult, feedback: { decision: "accepted", notes: null, edited_fields: {}, applied_to_ticket: true, analyst_user_id: 2, created_at: "2026-12-01T09:12:00Z" } }] : [aiResult]),
      "GET /tickets/7": () => detail,
      "POST /tickets/7/ai-results/3/feedback": (_u, init) => {
        feedbackBody = JSON.parse(String(init!.body));
        return aiResult;
      },
    });
    renderApp("/tickets/7", { loggedInAs: analyst });
    const card = await screen.findByRole("article", { name: "AI suggestion" });
    expect(within(card).getByText(/recommendation only/)).toBeInTheDocument();
    expect(within(card).getByText("88%")).toBeInTheDocument();
    expect(within(card).getByText("Account Unlock SOP")).toBeInTheDocument();
    expect(screen.getByText("Internal work note")).toBeInTheDocument();
    await userEvent.click(within(card).getByLabelText(/Apply category and priority/));
    await userEvent.click(within(card).getByRole("button", { name: /Accept/ }));
    await waitFor(() => expect(feedbackBody).toEqual({ decision: "accepted", apply_to_ticket: true }));
    expect(await screen.findByText(/applied to ticket/)).toBeInTheDocument();
  });

  it("requires resolution notes when resolving", async () => {
    let statusBody: Record<string, unknown> | null = null;
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /tickets/meta": () => meta,
      "GET /tickets/7/ai-results": () => [],
      "GET /tickets/7": () => detail,
      "POST /tickets/7/status": (_u, init) => {
        statusBody = JSON.parse(String(init!.body));
        return { ...detail, status: "resolved", allowed_transitions: ["closed", "in_progress"], resolution_notes: "Unlocked the account." };
      },
    });
    renderApp("/tickets/7", { loggedInAs: analyst });
    await userEvent.click(await screen.findByRole("button", { name: "Resolve" }));
    const form = screen.getByRole("form", { name: "Change status" });
    const notes = within(form).getByLabelText(/Resolution notes \(required\)/);
    expect(notes).toBeRequired();
    await userEvent.type(notes, "Unlocked the account.");
    await userEvent.click(within(form).getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(statusBody).toEqual({ status: "resolved", resolution_notes: "Unlocked the account." }));
    expect(await screen.findByText("Status changed to resolved.")).toBeInTheDocument();
  });
});

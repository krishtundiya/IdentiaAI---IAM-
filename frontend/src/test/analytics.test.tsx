import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { analyst, employeeUser, mockApi, renderApp } from "./helpers";

const disclaimer = "Scores come from documented, deterministic rules over synthetic data.";

const finding = {
  id: 12,
  employee_id: 40,
  employee_name: "Oliver Patel",
  employee_number: "SYN-1040",
  rule_id: "FAILED_LOGINS",
  rule_name: "Repeated failed sign-ins",
  category: "Authentication",
  severity: "high",
  points: 30,
  summary: "7 failed sign-ins within 24 hours from 203.0.113.9.",
  evidence: [{ source: "sign_in_events", id: 901, outcome: "failure", location: "Unknown (Synthetic)" }],
  rule_description: "5 or more failed sign-ins within 24 hours.",
  recommendation: "Check the source IPs and contact the user.",
  status: "open",
  status_note: null,
  first_detected_at: "2026-12-10T00:00:00Z",
  last_seen_at: "2026-12-10T00:00:00Z",
  resolved_at: null,
  updated_by_name: null,
};

const identity = {
  employee_id: 40,
  employee_name: "Oliver Patel",
  employee_number: "SYN-1040",
  department: "Engineering",
  employment_status: "active",
  score: 75,
  level: "critical",
  top_severity: "high",
  rule_ids: ["FAILED_LOGINS", "IMPOSSIBLE_TRAVEL"],
  categories: ["Authentication", "Unusual sign-in"],
  open_findings: 2,
};

const detail = {
  employee_id: 40,
  employee_name: "Oliver Patel",
  employee_number: "SYN-1040",
  department: "Engineering",
  employment_status: "active",
  score: 75,
  level: "critical",
  raw_points: 75,
  breakdown: [
    { rule_id: "FAILED_LOGINS", rule_name: "Repeated failed sign-ins", points: 30 },
    { rule_id: "IMPOSSIBLE_TRAVEL", rule_name: "Impossible travel", points: 45 },
  ],
  findings: [finding],
  disclaimer,
};

describe("Security analytics", () => {
  it("is hidden from employees", async () => {
    mockApi({ "GET /auth/me": () => employeeUser });
    renderApp("/analytics", { loggedInAs: employeeUser });
    expect(await screen.findByText(/do not have permission/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Security Analytics" })).not.toBeInTheDocument();
  });

  it("shows the overview with levels and the highest-risk identities", async () => {
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /analytics/overview": () => ({
        as_of: "2026-12-10T12:00:00Z",
        identities_flagged: 30,
        identities_total: 107,
        by_level: { critical: 1, high: 2, medium: 10, low: 17 },
        by_category: { Authentication: 1 },
        by_rule: { FAILED_LOGINS: 1 },
        by_status: { open: 30 },
        top_identities: [identity],
        disclaimer,
      }),
    });
    renderApp("/analytics", { loggedInAs: analyst });
    expect(await screen.findByText("Highest-risk identities")).toBeInTheDocument();
    const row = screen.getByRole("row", { name: /Oliver Patel/ });
    expect(within(row).getByText("75")).toBeInTheDocument();
    expect(within(row).getByText("critical")).toBeInTheDocument();
    expect(screen.getByText(/deterministic rules/)).toBeInTheDocument();
  });

  it("dismisses a finding only with a note and shows evidence", async () => {
    let body: unknown = null;
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /analytics/overview": () => ({
        as_of: "2026-12-10T12:00:00Z", identities_flagged: 0, identities_total: 0, by_level: {},
        by_category: {}, by_rule: {}, by_status: {}, top_identities: [], disclaimer,
      }),
      "GET /analytics/findings": () => [finding],
      "POST /analytics/findings/12/status": (_u, init) => {
        body = JSON.parse(String(init?.body));
        return { ...finding, status: "dismissed", status_note: "Pen test" };
      },
    });
    renderApp("/analytics", { loggedInAs: analyst });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Findings" }));
    const card = await screen.findByRole("listitem", { name: /Repeated failed sign-ins — Oliver Patel/ });
    expect(within(card).getByText(/Recommended investigation/)).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: /Show evidence \(1\)/ }));
    expect(within(card).getByText(/sign_in_events #901/)).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Dismiss" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(/score does not change/);
    const save = within(dialog).getByRole("button", { name: "Save" });
    expect(save).toBeDisabled();
    await user.type(within(dialog).getByRole("textbox"), "Pen test");
    await user.click(save);
    await waitFor(() => expect(body).toEqual({ status: "dismissed", note: "Pen test" }));
  });

  it("shows the score breakdown and an AI explanation that keeps the rule score", async () => {
    mockApi({
      "GET /auth/me": () => analyst,
      "GET /analytics/identities/40": () => detail,
      "POST /analytics/identities/40/summary": () => ({
        employee_id: 40,
        summary: "Oliver Patel was flagged by the rules below. Main reason: repeated failed sign-ins.",
        cited_rules: ["FAILED_LOGINS"],
        provider: "mock",
        model_name: null,
        fallback_reason: null,
        score: 75,
        level: "critical",
        disclaimer,
      }),
    });
    renderApp("/analytics/identities/40", { loggedInAs: analyst });
    expect(await screen.findByLabelText("Risk score")).toHaveTextContent("75");
    expect(screen.getByText("+45")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /Explain with AI/ }));
    const summary = await screen.findByLabelText("AI summary");
    expect(summary).toHaveTextContent(/Main reason: repeated failed sign-ins/);
    expect(summary).toHaveTextContent(/Rule score: 75 \(critical\)/);
  });
});

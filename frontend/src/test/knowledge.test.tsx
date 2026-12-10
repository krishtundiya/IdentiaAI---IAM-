import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { analyst, employeeUser, mockApi, renderApp } from "./helpers";

const adminUser = { ...analyst, id: 1, email: "admin@identia.local", full_name: "Synthetic Admin", role: "System Administrator" };

const meta = {
  examples: ["What is the Joiner process?"],
  categories: ["Active Directory", "Identity Lifecycle"],
  can_manage: false,
  can_read_internal: false,
  ai_provider: "mock",
  max_upload_mb: 5,
  allowed_types: [".pdf", ".docx"],
};
const answer = {
  question: "What is the Joiner process?",
  answer: "Based on the knowledge base:\n- The Joiner process creates a digital identity. [1]",
  insufficient_evidence: false,
  provider: "mock",
  model_name: "deterministic-rules-v1",
  fallback_reason: null,
  label: "AI-generated from the documents listed below. Check the cited sources.",
  sources: [
    { n: 1, chunk_id: 4, document_id: 1, title: "SOP-JML-01: Joiner Process", category: "Identity Lifecycle", page_number: 2, section: "Purpose", excerpt: "The Joiner process creates a digital identity.", score: 3.2, cited: true },
    { n: 2, chunk_id: 9, document_id: 2, title: "SOP-JML-02: Leaver Process", category: "Identity Lifecycle", page_number: null, section: "Trigger", excerpt: "…", score: 1.1, cited: false },
  ],
};
const doc = {
  id: 1, title: "SOP-JML-01: Joiner Process", category: "Identity Lifecycle", description: null,
  audience: "all", source_type: "synthetic_sop", file_type: "text", original_filename: null,
  file_size: null, page_count: null, chunk_count: 3, uploaded_by_name: null, created_at: "2026-12-01T00:00:00Z",
};

describe("knowledge assistant", () => {
  it("shows a grounded answer with cited sources and their location", async () => {
    let asked = "";
    mockApi({
      "GET /auth/me": () => employeeUser,
      "GET /knowledge/meta": () => meta,
      "POST /knowledge/ask": (_u, init) => {
        asked = JSON.parse(String(init!.body)).question;
        return answer;
      },
    });
    renderApp("/knowledge", { loggedInAs: employeeUser });
    await userEvent.click(await screen.findByRole("button", { name: "What is the Joiner process?" }));
    const section = await screen.findByRole("region", { name: "Answer" });
    expect(asked).toBe("What is the Joiner process?");
    expect(within(section).getByText(/AI-generated from the documents/)).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "[1]" })).toHaveAttribute("href", "#source-1");
    expect(within(section).getByText(/page 2, section “Purpose”/)).toBeInTheDocument();
    expect(within(section).getByText(/Also retrieved but not used \(1\)/)).toBeInTheDocument();
  });

  it("says plainly when the documents do not contain the answer", async () => {
    mockApi({
      "GET /auth/me": () => employeeUser,
      "GET /knowledge/meta": () => meta,
      "POST /knowledge/ask": () => ({
        ...answer,
        answer: "The knowledge base does not contain enough evidence to answer this question.",
        insufficient_evidence: true,
        provider: "none",
        sources: [],
      }),
    });
    renderApp("/knowledge", { loggedInAs: employeeUser });
    await userEvent.type(await screen.findByLabelText(/Ask a question/), "What is the capital of France?");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText(/does not contain enough evidence/)).toBeInTheDocument();
    expect(screen.queryByText("Cited sources")).not.toBeInTheDocument();
  });

  it("hides upload and delete from non-admins", async () => {
    mockApi({
      "GET /auth/me": () => employeeUser,
      "GET /knowledge/meta": () => meta,
      "GET /knowledge/documents": () => [doc],
    });
    renderApp("/knowledge", { loggedInAs: employeeUser });
    await userEvent.click(await screen.findByRole("tab", { name: "Documents" }));
    expect(await screen.findByText("SOP-JML-01: Joiner Process")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Upload document" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Delete/ })).not.toBeInTheDocument();
  });

  it("lets an admin upload a file as multipart and delete with confirmation", async () => {
    let uploaded: FormData | null = null;
    let deleted = false;
    const spy = mockApi({
      "GET /auth/me": () => adminUser,
      "GET /knowledge/meta": () => ({ ...meta, can_manage: true, can_read_internal: true }),
      "GET /knowledge/documents": () => [doc],
      "POST /knowledge/documents": (_u, init) => {
        uploaded = init!.body as FormData;
        return new Response(JSON.stringify({ ...doc, id: 5, title: "SOP-MFA-01", chunk_count: 2 }), { status: 201 });
      },
      "DELETE /knowledge/documents/1": () => {
        deleted = true;
        return new Response(null, { status: 204 });
      },
    });
    renderApp("/knowledge", { loggedInAs: adminUser });
    await userEvent.click(await screen.findByRole("tab", { name: "Documents" }));
    const form = await screen.findByRole("form", { name: "Upload document" });
    const file = new File(["%PDF-1.4"], "mfa.pdf", { type: "application/pdf" });
    await userEvent.upload(within(form).getByLabelText("File"), file);
    await userEvent.type(within(form).getByLabelText("Title"), "SOP-MFA-01");
    await userEvent.type(within(form).getByLabelText("Category"), "Authentication");
    await userEvent.selectOptions(within(form).getByLabelText("Who can read it"), "staff");
    await userEvent.click(within(form).getByRole("button", { name: /Upload/ }));
    expect(await screen.findByText(/Uploaded “SOP-MFA-01” \(2 chunks\)/)).toBeInTheDocument();
    expect(uploaded!.get("audience")).toBe("staff");
    expect((uploaded!.get("file") as File).name).toBe("mfa.pdf");
    const post = spy.mock.calls.find(([, init]) => init?.method === "POST");
    expect(new Headers(post![1]!.headers).get("Content-Type")).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Delete SOP-JML-01: Joiner Process" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Remove" }));
    await waitFor(() => expect(deleted).toBe(true));
  });
});

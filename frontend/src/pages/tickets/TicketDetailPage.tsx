import { FormEvent, ReactNode, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertTriangle, Bot, Check, Pencil, X } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { AIResult, FeedbackInput, TicketDetail, TicketMeta } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  Loading,
  SuccessBanner,
} from "../../components/ui";
import { formatDateTime, humanize } from "../../lib/format";

const STATUS_LABEL: Record<string, string> = {
  in_progress: "Start work",
  pending_info: "Request information",
  resolved: "Resolve",
  closed: "Close",
};

function when(value: string | null) {
  return value ? formatDateTime(value) : "—";
}

function StatusForm({
  ticket,
  onDone,
}: {
  ticket: TicketDetail;
  onDone: (t: TicketDetail, msg: string) => void;
}) {
  const [target, setTarget] = useState<string | null>(null);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  if (ticket.allowed_transitions.length === 0) return null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!target) return;
    setError(null);
    try {
      const body =
        target === "resolved"
          ? { status: target, resolution_notes: notes }
          : target === "closed"
            ? { status: target, closure_notes: notes || undefined }
            : { status: target, note: notes || undefined };
      const t = await api.ticketStatus(ticket.id, body);
      setTarget(null);
      setNotes("");
      onDone(t, `Status changed to ${target.replace(/_/g, " ")}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Status change failed");
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {ticket.allowed_transitions.map((s) => (
          <button
            key={s}
            className={target === s ? "btn-primary" : "btn-secondary"}
            onClick={() => setTarget(s)}
            type="button"
          >
            {s === "in_progress" && ticket.status === "resolved" ? "Reopen" : (STATUS_LABEL[s] ?? s)}
          </button>
        ))}
      </div>
      {target && (
        <form onSubmit={submit} className="space-y-2" aria-label="Change status">
          <label className="block text-sm">
            <span className="font-medium text-slate-700">
              {target === "resolved" ? "Resolution notes (required)" : target === "closed" ? "Closure notes" : "Note"}
            </span>
            <textarea
              className="input mt-1"
              rows={3}
              required={target === "resolved"}
              minLength={target === "resolved" ? 10 : undefined}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </label>
          {error && <ErrorBanner message={error} />}
          <div className="flex gap-2">
            <button type="submit" className="btn-primary">Confirm</button>
            <button type="button" className="btn-secondary" onClick={() => setTarget(null)}>Cancel</button>
          </div>
        </form>
      )}
    </div>
  );
}

function AssignEscalate({
  ticket,
  meta,
  onDone,
}: {
  ticket: TicketDetail;
  meta: TicketMeta;
  onDone: (t: TicketDetail, msg: string) => void;
}) {
  const [team, setTeam] = useState(meta.escalation_teams[0] ?? "");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const closed = ticket.status === "closed";

  async function run(fn: () => Promise<TicketDetail>, msg: string) {
    setError(null);
    try {
      onDone(await fn(), msg);
      setReason("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
  }

  return (
    <div className="grid gap-4">
      <label className="text-sm">
        <span className="font-medium text-slate-700">Assigned to</span>
        <select
          className="input mt-1"
          disabled={closed}
          value={ticket.assigned_to_user_id ?? ""}
          onChange={(e) =>
            run(
              () => api.ticketAssign(ticket.id, e.target.value ? Number(e.target.value) : null),
              "Assignment updated.",
            )
          }
        >
          <option value="">Unassigned</option>
          {meta.assignees.map((a) => (
            <option key={a.id} value={a.id}>
              {a.full_name} ({a.role})
            </option>
          ))}
        </select>
      </label>
      <form
        className="space-y-2 text-sm"
        aria-label="Escalate"
        onSubmit={(e) => {
          e.preventDefault();
          run(() => api.ticketEscalate(ticket.id, team, reason), `Escalated to ${team}.`);
        }}
      >
        <span className="font-medium text-slate-700">Escalate</span>
        <div className="flex gap-2">
          <select aria-label="Escalation team" className="input" value={team} disabled={closed} onChange={(e) => setTeam(e.target.value)}>
            {meta.escalation_teams.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </div>
        <input
          aria-label="Escalation reason"
          className="input"
          placeholder="Reason (min. 5 characters)"
          minLength={5}
          required
          disabled={closed}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        <button className="btn-secondary" type="submit" disabled={closed}>Escalate</button>
      </form>
      {error && (
        <div>
          <ErrorBanner message={error} />
        </div>
      )}
    </div>
  );
}

function Conversation({
  ticket,
  staff,
  onDone,
}: {
  ticket: TicketDetail;
  staff: boolean;
  onDone: (t: TicketDetail, msg: string) => void;
}) {
  const [body, setBody] = useState("");
  const [internal, setInternal] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      onDone(await api.ticketComment(ticket.id, body, internal), internal ? "Work note added." : "Comment added.");
      setBody("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add comment");
    }
  }

  return (
    <div className="space-y-4">
      {ticket.comments.length === 0 && <EmptyState message="No comments yet." />}
      <ul className="space-y-3">
        {ticket.comments.map((c) => (
          <li
            key={c.id}
            className={`rounded-md border p-3 text-sm ${c.is_internal ? "border-amber-200 bg-amber-50" : "border-slate-200"}`}
          >
            <div className="mb-1 flex items-center justify-between text-xs text-slate-500">
              <span>
                {c.author_name ?? "System"}
                {c.is_internal && <strong className="ml-2 text-amber-800">Internal work note</strong>}
              </span>
              <span>{when(c.created_at)}</span>
            </div>
            <p className="whitespace-pre-wrap text-slate-800">{c.body}</p>
          </li>
        ))}
      </ul>
      {ticket.status !== "closed" && (
        <form onSubmit={submit} className="space-y-2" aria-label="Add comment">
          <textarea
            aria-label="Comment"
            className="input"
            rows={3}
            required
            maxLength={4000}
            value={body}
            onChange={(e) => setBody(e.target.value)}
          />
          {error && <ErrorBanner message={error} />}
          <div className="flex items-center justify-between">
            {staff ? (
              <label className="inline-flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={internal} onChange={(e) => setInternal(e.target.checked)} />
                Internal work note (hidden from requester)
              </label>
            ) : (
              <span />
            )}
            <button type="submit" className="btn-primary">Add</button>
          </div>
        </form>
      )}
    </div>
  );
}

function FeedbackForm({
  ticketId,
  result,
  meta,
  onDone,
}: {
  ticketId: number;
  result: AIResult;
  meta: TicketMeta;
  onDone: (msg: string) => void;
}) {
  const a = result.analysis;
  const [mode, setMode] = useState<"edited" | "rejected" | null>(null);
  const [edit, setEdit] = useState({ category: a.category, priority: a.recommended_priority, note: a.suggested_resolution_note });
  const [notes, setNotes] = useState("");
  const [apply, setApply] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send(data: FeedbackInput) {
    setError(null);
    try {
      await api.ticketFeedback(ticketId, result.id, data);
      onDone(`Suggestion ${data.decision}.${data.apply_to_ticket ? " Category and priority applied to the ticket." : ""}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save feedback");
    }
  }

  return (
    <div className="mt-4 space-y-3 border-t border-slate-200 pt-4">
      <label className="inline-flex items-center gap-2 text-sm text-slate-700">
        <input type="checkbox" checked={apply} disabled={mode === "rejected"} onChange={(e) => setApply(e.target.checked)} />
        Apply category and priority to the ticket
      </label>
      <div className="flex flex-wrap gap-2">
        <button className="btn-primary" onClick={() => send({ decision: "accepted", apply_to_ticket: apply })}>
          <Check className="h-4 w-4" /> Accept
        </button>
        <button className="btn-secondary" onClick={() => setMode("edited")}>
          <Pencil className="h-4 w-4" /> Edit
        </button>
        <button className="btn-secondary" onClick={() => { setMode("rejected"); setApply(false); }}>
          <X className="h-4 w-4" /> Reject
        </button>
      </div>
      {mode && (
        <form
          className="space-y-2"
          aria-label="AI feedback"
          onSubmit={(e) => {
            e.preventDefault();
            send(
              mode === "edited"
                ? {
                    decision: "edited",
                    notes: notes || undefined,
                    apply_to_ticket: apply,
                    edited_category: edit.category !== a.category ? edit.category : undefined,
                    edited_priority: edit.priority !== a.recommended_priority ? edit.priority : undefined,
                    edited_resolution_note:
                      edit.note !== a.suggested_resolution_note ? edit.note : undefined,
                  }
                : { decision: "rejected", notes: notes || undefined },
            );
          }}
        >
          {mode === "edited" && (
            <div className="grid gap-2 md:grid-cols-2">
              <select aria-label="Edited category" className="input" value={edit.category} onChange={(e) => setEdit({ ...edit, category: e.target.value })}>
                {meta.categories.map((c) => <option key={c}>{c}</option>)}
              </select>
              <select aria-label="Edited priority" className="input" value={edit.priority} onChange={(e) => setEdit({ ...edit, priority: e.target.value })}>
                {meta.priorities.map((p) => <option key={p}>{p}</option>)}
              </select>
              <textarea aria-label="Edited resolution note" className="input md:col-span-2" rows={2} value={edit.note} onChange={(e) => setEdit({ ...edit, note: e.target.value })} />
            </div>
          )}
          <input aria-label="Feedback notes" className="input" placeholder="Notes (optional)" value={notes} onChange={(e) => setNotes(e.target.value)} />
          <button type="submit" className="btn-primary">
            {mode === "edited" ? "Save edited suggestion" : "Confirm rejection"}
          </button>
        </form>
      )}
      {error && <ErrorBanner message={error} />}
    </div>
  );
}

function AIResultCard({
  ticketId,
  result,
  meta,
  onDone,
}: {
  ticketId: number;
  result: AIResult;
  meta: TicketMeta;
  onDone: (msg: string) => void;
}) {
  const a = result.analysis;
  const ids = [
    ...a.extracted_identifiers.employee_numbers,
    ...a.extracted_identifiers.usernames,
    ...a.extracted_identifiers.emails,
  ];
  return (
    <article className="rounded-md border border-violet-200 bg-violet-50/40 p-4 text-sm" aria-label="AI suggestion">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium text-violet-900">{result.label}</p>
        <span className="text-xs text-slate-500">
          {result.provider} · {result.model_name ?? "—"} · {when(result.created_at)}
        </span>
      </div>
      {result.fallback_reason && (
        <p className="mb-2 text-xs text-amber-800">Fell back to the offline mock provider: {result.fallback_reason}</p>
      )}
      {result.needs_human_review && (
        <p className="mb-3 flex items-center gap-1 font-medium text-amber-800">
          <AlertTriangle className="h-4 w-4" /> Low confidence: needs careful human review.
        </p>
      )}
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div><dt className="text-xs text-slate-500">Suggested category</dt><dd>{a.category}</dd></div>
        <div><dt className="text-xs text-slate-500">Suggested priority</dt><dd><Badge value={a.recommended_priority} /></dd></div>
        <div><dt className="text-xs text-slate-500">Escalation team</dt><dd>{a.escalation_team}</dd></div>
        <div><dt className="text-xs text-slate-500">Confidence</dt><dd>{Math.round(a.confidence * 100)}%</dd></div>
        <div><dt className="text-xs text-slate-500">Affected application</dt><dd>{a.affected_application ?? "—"}</dd></div>
        <div className="sm:col-span-3"><dt className="text-xs text-slate-500">Identifiers found</dt><dd className="font-mono text-xs">{ids.length ? ids.join(", ") : "—"}</dd></div>
      </dl>
      {a.missing_information.length > 0 && (
        <div className="mt-3">
          <h3 className="text-xs font-semibold text-slate-600">Missing information</h3>
          <ul className="list-disc pl-5">{a.missing_information.map((m) => <li key={m}>{m}</li>)}</ul>
        </div>
      )}
      <div className="mt-3">
        <h3 className="text-xs font-semibold text-slate-600">Troubleshooting steps</h3>
        <ol className="list-decimal pl-5">{a.troubleshooting_steps.map((s) => <li key={s}>{s}</li>)}</ol>
      </div>
      {a.sop_references.length > 0 && (
        <div className="mt-3">
          <h3 className="text-xs font-semibold text-slate-600">Related SOPs</h3>
          <ul className="list-disc pl-5">{a.sop_references.map((r) => <li key={r.chunk_id}>{r.title}</li>)}</ul>
        </div>
      )}
      <div className="mt-3">
        <h3 className="text-xs font-semibold text-slate-600">Suggested resolution note</h3>
        <p className="whitespace-pre-wrap">{a.suggested_resolution_note}</p>
      </div>
      <p className="mt-2 text-xs text-slate-500">Rationale: {a.rationale}</p>
      {result.feedback ? (
        <p className="mt-4 border-t border-slate-200 pt-3">
          Analyst decision: <Badge value={result.feedback.decision} />
          {result.feedback.applied_to_ticket && " · applied to ticket"}
          {result.feedback.notes && ` · “${result.feedback.notes}”`}
        </p>
      ) : (
        <FeedbackForm ticketId={ticketId} result={result} meta={meta} onDone={onDone} />
      )}
    </article>
  );
}

function AIPanel({ ticket, meta, onChange }: { ticket: TicketDetail; meta: TicketMeta; onChange: (msg: string) => void }) {
  const results = useApi(() => api.ticketAIResults(ticket.id), [ticket.id]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function analyze() {
    setBusy(true);
    setError(null);
    try {
      await api.ticketAnalyze(ticket.id);
      results.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="AI ticket analysis">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-600">
          Provider: <strong>{meta.ai_provider}</strong>. The assistant only suggests; it never changes access or closes tickets.
        </p>
        <button className="btn-primary" onClick={analyze} disabled={busy}>
          <Bot className="h-4 w-4" /> {busy ? "Analysing…" : "Analyse with AI"}
        </button>
      </div>
      {error && <ErrorBanner message={error} />}
      {results.loading && !results.data && <Loading />}
      {results.data && results.data.length === 0 && <EmptyState message="No AI analysis yet." />}
      <div className="space-y-4">
        {results.data?.map((r) => (
          <AIResultCard
            key={r.id}
            ticketId={ticket.id}
            result={r}
            meta={meta}
            onDone={(msg) => {
              results.reload();
              onChange(msg);
            }}
          />
        ))}
      </div>
    </Card>
  );
}

export function TicketDetailPage() {
  const id = Number(useParams().id);
  const { can } = useAuth();
  const staff = can("ticket:process");
  const ticket = useApi(() => api.ticket(id), [id]);
  const meta = useApi(() => api.ticketMeta(), []);
  const [override, setOverride] = useState<TicketDetail | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  if (ticket.loading && !ticket.data) return <Loading />;
  if (ticket.error) return <ErrorBanner message={ticket.error} />;
  const t = override && override.id === id ? override : ticket.data!;

  const update = (next: TicketDetail, msg: string) => {
    setOverride(next);
    setMessage(msg);
  };

  const fact = (label: string, value: ReactNode) => (
    <div className="flex flex-wrap justify-between gap-x-4 gap-y-1 py-2">
      <dt className="text-sm text-slate-600">{label}</dt>
      <dd className="text-right text-sm font-medium text-slate-900">{value}</dd>
    </div>
  );

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5">
        <div className="min-w-0">
          <p className="font-mono text-sm text-slate-600">{t.ticket_number}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">{t.short_description ?? humanize(t.category)}</h1>
          <p className="mt-1 text-sm text-slate-600">
            For{" "}
            {can("employee:read_all") ? (
              <Link className="font-medium text-sky-700 hover:underline" to={`/identities/${t.employee_id}`}>
                {t.employee_name}
              </Link>
            ) : (
              <span className="font-medium text-slate-900">{t.employee_name}</span>
            )}{" "}
            ({t.employee_number}){t.reported_by_name ? ` · reported by ${t.reported_by_name}` : ""}
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Badge value={t.status} />
            <Badge value={t.priority} />
            <span className="inline-flex items-center rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">{humanize(t.category)}</span>
          </div>
        </div>
        <Link to="/tickets" className="btn-secondary">
          All tickets
        </Link>
      </section>
      {message && <SuccessBanner message={message} />}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="min-w-0 space-y-6 lg:col-span-2">
          <Card title="Description">
            <p className="whitespace-pre-wrap text-sm text-slate-800">{t.description}</p>
            {t.resolution_notes && (
              <>
                <h3 className="mt-4 text-sm font-semibold text-slate-700">Resolution notes</h3>
                <p className="mt-1 whitespace-pre-wrap text-sm text-slate-800">{t.resolution_notes}</p>
              </>
            )}
            {t.closure_notes && (
              <>
                <h3 className="mt-4 text-sm font-semibold text-slate-700">Closure notes</h3>
                <p className="mt-1 whitespace-pre-wrap text-sm text-slate-800">{t.closure_notes}</p>
              </>
            )}
          </Card>

          {staff && meta.data && (
            <AIPanel
              ticket={t}
              meta={meta.data}
              onChange={(msg) => {
                setOverride(null);
                setMessage(msg);
                ticket.reload();
              }}
            />
          )}

          <Card title="Conversation">
            <Conversation ticket={t} staff={staff} onDone={update} />
          </Card>

          <Card title="Activity">
            {t.events.length === 0 ? (
              <p className="text-sm text-slate-600">No activity yet.</p>
            ) : (
              <ol className="relative space-y-3 border-l border-slate-200 pl-5 text-sm">
                {t.events.map((e) => (
                  <li key={e.id} className="relative">
                    <span aria-hidden className="absolute -left-[1.6rem] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-sky-600" />
                    <div className="flex flex-wrap items-baseline gap-x-2">
                      <span className="font-medium text-slate-900">{humanize(e.event_type)}</span>
                      {(e.from_value || e.to_value) && (
                        <span className="text-slate-700">
                          {e.from_value ?? "—"} → {e.to_value ?? "—"}
                        </span>
                      )}
                      <time dateTime={e.created_at} className="text-xs text-slate-600">
                        {when(e.created_at)}
                      </time>
                    </div>
                    {e.note && <p className="mt-0.5 text-slate-600">{e.note}</p>}
                  </li>
                ))}
              </ol>
            )}
          </Card>
        </div>

        <aside aria-label="Ticket details" className="space-y-6">
          <Card title="Details">
            <dl className="-mt-2 divide-y divide-slate-100">
              {fact("Status", <Badge value={t.status} />)}
              {fact("Priority", <Badge value={t.priority} />)}
              {fact("Category", humanize(t.category))}
              {fact("Assigned to", t.assigned_to_name ?? "Unassigned")}
              {fact("Escalated to", t.escalated_to_team ? `${t.escalated_to_team} (×${t.escalation_count})` : "—")}
              {fact("Created", when(t.created_at))}
              {fact("Resolved", when(t.resolved_at))}
              {fact("Closed", when(t.closed_at))}
            </dl>
          </Card>
          {staff && (
            <Card title="Update status">
              <StatusForm ticket={t} onDone={update} />
            </Card>
          )}
          {staff && meta.data && (
            <Card title="Assignment and escalation">
              <AssignEscalate ticket={t} meta={meta.data} onDone={update} />
            </Card>
          )}
        </aside>
      </div>
    </div>
  );
}

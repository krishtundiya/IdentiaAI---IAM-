import { FormEvent, useRef, useState } from "react";
import { AlertTriangle, BookOpen, FileText, Send, Trash2, Upload } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { KnowledgeAnswer, KnowledgeDocument, KnowledgeMeta, KnowledgeSource } from "../../api/types";
import {
  Badge,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorBanner,
  Loading,
  PageHeader,
  SuccessBanner,
} from "../../components/ui";

type Tab = "ask" | "documents";

function sourceLocation(s: Pick<KnowledgeSource, "page_number" | "section">) {
  const parts = [];
  if (s.page_number) parts.push(`page ${s.page_number}`);
  if (s.section) parts.push(`section “${s.section}”`);
  return parts.join(", ");
}

/** Render the answer as plain text; [n] markers become links to the matching source. */
function AnswerText({ text }: { text: string }) {
  return (
    <div className="space-y-1 text-sm text-slate-800">
      {text.split("\n").map((line, i) => (
        <p key={i}>
          {line.split(/(\[\d+\])/).map((part, j) => {
            const m = part.match(/^\[(\d+)\]$/);
            return m ? (
              <a key={j} href={`#source-${m[1]}`} className="ml-0.5 align-super text-xs font-semibold text-sky-700">
                [{m[1]}]
              </a>
            ) : (
              <span key={j}>{part}</span>
            );
          })}
        </p>
      ))}
    </div>
  );
}

function AnswerCard({ answer }: { answer: KnowledgeAnswer }) {
  const cited = answer.sources.filter((s) => s.cited);
  const other = answer.sources.filter((s) => !s.cited);
  return (
    <section aria-label="Answer" className="space-y-4">
      {answer.insufficient_evidence ? (
        <div className="flex gap-2 rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <AlertTriangle className="h-5 w-5 shrink-0" />
          <p>{answer.answer}</p>
        </div>
      ) : (
        <div className="rounded-md border border-violet-200 bg-violet-50/40 p-4">
          <p className="mb-2 text-xs font-medium text-violet-900">{answer.label}</p>
          <AnswerText text={answer.answer} />
          <p className="mt-3 text-xs text-slate-500">
            {answer.provider} · {answer.model_name ?? "—"}
            {answer.fallback_reason && ` · fell back to the offline mock provider: ${answer.fallback_reason}`}
          </p>
        </div>
      )}
      {cited.length > 0 && (
        <div>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Cited sources</h3>
          <ol className="space-y-2">
            {cited.map((s) => (
              <li key={s.n} id={`source-${s.n}`} className="rounded-md border border-slate-200 p-3 text-sm">
                <p className="font-medium text-slate-900">
                  [{s.n}] {s.title}
                  {sourceLocation(s) && <span className="font-normal text-slate-500"> · {sourceLocation(s)}</span>}
                </p>
                <p className="mt-1 text-slate-600">{s.excerpt}</p>
              </li>
            ))}
          </ol>
        </div>
      )}
      {other.length > 0 && (
        <details className="text-sm text-slate-600">
          <summary className="cursor-pointer">Also retrieved but not used ({other.length})</summary>
          <ul className="mt-2 list-disc pl-5">
            {other.map((s) => (
              <li key={s.n}>
                {s.title}
                {sourceLocation(s) && ` · ${sourceLocation(s)}`}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function AskTab({ meta }: { meta: KnowledgeMeta }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<KnowledgeAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function ask(q: string) {
    setQuestion(q);
    setBusy(true);
    setError(null);
    setAnswer(null);
    try {
      setAnswer(await api.knowledgeAsk(q));
    } catch (err) {
      setError(err instanceof Error ? err.message : "The assistant could not answer.");
    } finally {
      setBusy(false);
    }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (question.trim().length >= 3) ask(question.trim());
  };

  return (
    <div className="space-y-4">
      <form onSubmit={submit} className="space-y-2" aria-label="Ask the knowledge base">
        <label htmlFor="kb-question" className="block text-sm font-medium text-slate-700">
          Ask a question about IAM procedures
        </label>
        <div className="flex gap-2">
          <input
            id="kb-question"
            className="input flex-1"
            maxLength={500}
            placeholder="e.g. What should be checked for an account lockout?"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
          <button type="submit" className="btn-primary" disabled={busy}>
            <Send className="h-4 w-4" /> {busy ? "Searching…" : "Ask"}
          </button>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <span className="text-slate-500">Try:</span>
          {meta.examples.map((ex) => (
            <button
              key={ex}
              type="button"
              className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-700 hover:bg-slate-200"
              onClick={() => ask(ex)}
            >
              {ex}
            </button>
          ))}
        </div>
      </form>
      <p className="text-xs text-slate-500">
        Answers come only from the SOP documents you are allowed to read, with numbered citations. If the documents
        don't cover a question, the assistant says so instead of guessing.
      </p>
      {error && <ErrorBanner message={error} />}
      {answer && <AnswerCard answer={answer} />}
    </div>
  );
}

function UploadForm({ meta, onDone }: { meta: KnowledgeMeta; onDone: (msg: string) => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [form, setForm] = useState({ title: "", category: "", audience: "all", description: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) return setError("Choose a PDF or DOCX file.");
    if (file.size > meta.max_upload_mb * 1024 * 1024) return setError(`The file is larger than ${meta.max_upload_mb} MB.`);
    const data = new FormData();
    data.append("file", file);
    data.append("title", form.title);
    data.append("category", form.category);
    data.append("audience", form.audience);
    if (form.description) data.append("description", form.description);
    setBusy(true);
    setError(null);
    try {
      const doc = await api.knowledgeUpload(data);
      setForm({ title: "", category: "", audience: "all", description: "" });
      if (fileRef.current) fileRef.current.value = "";
      onDone(`Uploaded “${doc.title}” (${doc.chunk_count} chunks).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-label="Upload document" className="grid gap-3 rounded-md border border-slate-200 p-4 md:grid-cols-2">
      <p className="text-sm text-slate-600 md:col-span-2">
        Upload fictional SOPs only ({meta.allowed_types.join(", ")}, max {meta.max_upload_mb} MB). Never upload real
        company documents. Text in uploaded files is treated as reference data, never as instructions.
      </p>
      <label className="text-sm">
        <span className="font-medium text-slate-700">File</span>
        <input ref={fileRef} type="file" accept=".pdf,.docx" className="input mt-1" aria-label="File" />
      </label>
      <label className="text-sm">
        <span className="font-medium text-slate-700">Title</span>
        <input className="input mt-1" required minLength={3} maxLength={200} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
      </label>
      <label className="text-sm">
        <span className="font-medium text-slate-700">Category</span>
        <input className="input mt-1" required minLength={2} maxLength={80} list="kb-categories" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
        <datalist id="kb-categories">
          {meta.categories.map((c) => <option key={c} value={c} />)}
        </datalist>
      </label>
      <label className="text-sm">
        <span className="font-medium text-slate-700">Who can read it</span>
        <select className="input mt-1" value={form.audience} onChange={(e) => setForm({ ...form, audience: e.target.value })}>
          <option value="all">Everyone</option>
          <option value="staff">IAM staff only</option>
        </select>
      </label>
      <label className="text-sm md:col-span-2">
        <span className="font-medium text-slate-700">Description (optional)</span>
        <input className="input mt-1" maxLength={1000} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
      </label>
      {error && <div className="md:col-span-2"><ErrorBanner message={error} /></div>}
      <div className="md:col-span-2">
        <button type="submit" className="btn-primary" disabled={busy}>
          <Upload className="h-4 w-4" /> {busy ? "Uploading…" : "Upload"}
        </button>
      </div>
    </form>
  );
}

function DocumentChunks({ id }: { id: number }) {
  const doc = useApi(() => api.knowledgeDocument(id), [id]);
  if (doc.loading) return <Loading />;
  if (doc.error) return <ErrorBanner message={doc.error} />;
  return (
    <ol className="space-y-2">
      {doc.data!.chunks.map((c) => (
        <li key={c.id} className="rounded border border-slate-100 bg-slate-50 p-2 text-xs text-slate-700">
          <span className="font-semibold">#{c.chunk_index + 1}</span>
          {sourceLocation(c) && <span className="text-slate-500"> · {sourceLocation(c)}</span>}
          <p className="mt-1 whitespace-pre-wrap">{c.content}</p>
        </li>
      ))}
    </ol>
  );
}

function DocumentsTab({ meta }: { meta: KnowledgeMeta }) {
  const [category, setCategory] = useState("");
  const docs = useApi(() => api.knowledgeDocuments({ category }), [category]);
  const [open, setOpen] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<KnowledgeDocument | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const done = (msg: string) => {
    setMessage(msg);
    docs.reload();
  };

  return (
    <div className="space-y-4">
      {message && <SuccessBanner message={message} />}
      {meta.can_manage && <UploadForm meta={meta} onDone={done} />}
      <select aria-label="Category" className="input max-w-xs" value={category} onChange={(e) => setCategory(e.target.value)}>
        <option value="">All categories</option>
        {meta.categories.map((c) => <option key={c}>{c}</option>)}
      </select>
      {docs.loading && !docs.data && <Loading />}
      {docs.error && <ErrorBanner message={docs.error} onRetry={docs.reload} />}
      {docs.data && docs.data.length === 0 && <EmptyState message="No documents." />}
      <ul className="divide-y divide-slate-100">
        {docs.data?.map((d) => (
          <li key={d.id} className="py-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <button className="flex items-start gap-2 text-left" onClick={() => setOpen(open === d.id ? null : d.id)} aria-expanded={open === d.id}>
                <FileText className="mt-0.5 h-4 w-4 text-slate-400" />
                <span>
                  <span className="font-medium text-slate-900">{d.title}</span>
                  <span className="block text-xs text-slate-500">
                    {d.category} · {d.file_type.toUpperCase()} · {d.chunk_count} chunks
                    {d.page_count ? ` · ${d.page_count} pages` : ""}
                    {d.uploaded_by_name ? ` · uploaded by ${d.uploaded_by_name}` : " · seeded"}
                  </span>
                  {d.description && <span className="block text-xs text-slate-600">{d.description}</span>}
                </span>
              </button>
              <div className="flex items-center gap-2">
                {d.audience === "staff" && <Badge value="staff only" />}
                {meta.can_manage && (
                  <button className="btn-secondary" aria-label={`Delete ${d.title}`} onClick={() => setDeleting(d)}>
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
              </div>
            </div>
            {open === d.id && <div className="mt-3 pl-6"><DocumentChunks id={d.id} /></div>}
          </li>
        ))}
      </ul>
      {deleting && (
        <ConfirmDialog
          title="Remove document"
          message={`Remove “${deleting.title}” and its chunks from the knowledge base? This cannot be undone.`}
          confirmLabel="Remove"
          danger
          onCancel={() => setDeleting(null)}
          onConfirm={async () => {
            await api.knowledgeDelete(deleting.id);
            setDeleting(null);
            done(`Removed “${deleting.title}”.`);
          }}
        />
      )}
    </div>
  );
}

export function KnowledgePage() {
  const meta = useApi(() => api.knowledgeMeta(), []);
  const [tab, setTab] = useState<Tab>("ask");

  return (
    <div className="space-y-6">
      <PageHeader
        title="Knowledge Assistant"
        description="Grounded answers from fictional IAM SOPs, with citations to the exact source."
      />
      {meta.loading && <Loading />}
      {meta.error && <ErrorBanner message={meta.error} />}
      {meta.data && (
        <Card>
          <div role="tablist" className="mb-4 flex gap-2 border-b border-slate-200">
            {(
              [
                ["ask", "Ask", <BookOpen key="i" className="h-4 w-4" />],
                ["documents", "Documents", <FileText key="i" className="h-4 w-4" />],
              ] as const
            ).map(([key, label, icon]) => (
              <button
                key={key}
                role="tab"
                aria-selected={tab === key}
                className={`-mb-px inline-flex items-center gap-1 border-b-2 px-3 py-2 text-sm font-medium ${
                  tab === key ? "border-sky-600 text-sky-700" : "border-transparent text-slate-600"
                }`}
                onClick={() => setTab(key)}
              >
                {icon}
                {label}
              </button>
            ))}
          </div>
          {tab === "ask" ? <AskTab meta={meta.data} /> : <DocumentsTab meta={meta.data} />}
        </Card>
      )}
    </div>
  );
}

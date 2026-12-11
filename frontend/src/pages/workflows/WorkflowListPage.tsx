import { FormEvent, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Play, Plug, PlugZap } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { AccessDifference, GroupRef } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Card, EmptyState, ErrorBanner, Loading, PageHeader, Pagination } from "../../components/ui";
import { ManagerPicker } from "../identities/ManagerPicker";
import { formatDate } from "../../lib/format";

const LIMIT = 25;
type Kind = "joiner" | "mover" | "leaver";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="text-sm">
      <span className="font-medium text-slate-700">{label}</span>
      <div className="mt-1">{children}</div>
    </label>
  );
}

function useSubmit() {
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(fn: () => Promise<{ id: number }>) {
    setBusy(true);
    setError(null);
    try {
      const wf = await fn();
      navigate(`/workflows/${wf.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start the workflow");
      setBusy(false);
    }
  }
  return { error, busy, submit };
}

function JoinerForm() {
  const departments = useApi(() => api.departments(), []);
  const groups = useApi(() => api.directoryGroups(), []);
  const { error, busy, submit } = useSubmit();
  const [f, setF] = useState({
    employee_number: "", name: "", email: "", job_title: "", department_id: "", ad_username: "",
    start_date: "", reason: "",
  });
  const [managerId, setManagerId] = useState<number | null>(null);
  const [extra, setExtra] = useState<number[]>([]);
  const set = (k: keyof typeof f, v: string) => setF((x) => ({ ...x, [k]: v }));

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    submit(() =>
      api.startJoiner({ ...f, department_id: Number(f.department_id), manager_id: managerId, additional_group_ids: extra }),
    );
  };

  return (
    <form onSubmit={onSubmit} aria-label="Joiner" className="grid gap-3 md:grid-cols-2">
      <Field label="Employee number"><input className="input" required value={f.employee_number} onChange={(e) => set("employee_number", e.target.value)} /></Field>
      <Field label="Full name"><input className="input" required value={f.name} onChange={(e) => set("name", e.target.value)} /></Field>
      <Field label="Email"><input className="input" type="email" required value={f.email} onChange={(e) => set("email", e.target.value)} /></Field>
      <Field label="AD username"><input className="input" required pattern="[A-Za-z0-9._\-]+" value={f.ad_username} onChange={(e) => set("ad_username", e.target.value)} /></Field>
      <Field label="Job title"><input className="input" required value={f.job_title} onChange={(e) => set("job_title", e.target.value)} /></Field>
      <Field label="Department">
        <select className="input" required value={f.department_id} onChange={(e) => set("department_id", e.target.value)}>
          <option value="">Select…</option>
          {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
      </Field>
      <Field label="Manager"><ManagerPicker value={managerId} onChange={setManagerId} /></Field>
      <Field label="Start date"><input className="input" type="date" required value={f.start_date} onChange={(e) => set("start_date", e.target.value)} /></Field>
      <Field label="Additional access (needs approval)">
        <select
          multiple
          className="input h-28"
          aria-label="Additional access"
          value={extra.map(String)}
          onChange={(e) => setExtra(Array.from(e.target.selectedOptions, (o) => Number(o.value)))}
        >
          {groups.data?.map((g) => (
            <option key={g.id} value={g.id}>{g.name}{g.privileged ? " (privileged)" : ""}</option>
          ))}
        </select>
      </Field>
      <Field label="Reason"><textarea className="input" rows={4} required minLength={5} value={f.reason} onChange={(e) => set("reason", e.target.value)} /></Field>
      <p className="text-xs text-slate-500 md:col-span-2">
        Birthright access comes from the department's role mapping. Additional access creates an access request and
        waits for approval; it is never provisioned if rejected.
      </p>
      {error && <div className="md:col-span-2"><ErrorBanner message={error} /></div>}
      <div className="md:col-span-2"><button className="btn-primary" disabled={busy}><Play className="h-4 w-4" /> Start joiner</button></div>
    </form>
  );
}

function DiffList({ title, items, tone }: { title: string; items: GroupRef[]; tone: string }) {
  return (
    <div className={`rounded-md border p-3 ${tone}`}>
      <h4 className="text-xs font-semibold uppercase tracking-wider">{title} ({items.length})</h4>
      {items.length === 0 ? (
        <p className="mt-1 text-xs text-slate-500">None</p>
      ) : (
        <ul className="mt-1 space-y-0.5 text-sm">
          {items.map((g) => (
            <li key={g.group_id}>{g.group_name}{["high", "critical"].includes(g.risk_level) && <span className="ml-1 text-xs font-medium text-rose-700">(privileged)</span>}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function DifferenceView({ diff }: { diff: AccessDifference }) {
  return (
    <div className="space-y-2">
      <p className="text-sm text-slate-600">Target roles: {diff.target_roles.join(", ") || "none"}</p>
      <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-4">
        <DiffList title="Retain" items={diff.retain} tone="border-slate-200" />
        <DiffList title="Remove" items={diff.remove} tone="border-rose-200 bg-rose-50/40" />
        <DiffList title="Request" items={diff.request} tone="border-emerald-200 bg-emerald-50/40" />
        <DiffList title="Review (kept)" items={diff.review} tone="border-amber-200 bg-amber-50/40" />
      </div>
    </div>
  );
}

function MoverForm() {
  const departments = useApi(() => api.departments(), []);
  const { error, busy, submit } = useSubmit();
  const [employeeId, setEmployeeId] = useState<number | null>(null);
  const [managerId, setManagerId] = useState<number | null>(null);
  const [f, setF] = useState({ department_id: "", job_title: "", reason: "" });
  const [diff, setDiff] = useState<AccessDifference | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const body = () => ({
    employee_id: employeeId!,
    department_id: Number(f.department_id),
    job_title: f.job_title || undefined,
    manager_id: managerId,
    reason: f.reason,
  });

  async function preview() {
    setPreviewError(null);
    try {
      setDiff(await api.moverPreview({ ...body(), reason: f.reason || "preview only" }));
    } catch (e) {
      setPreviewError(e instanceof Error ? e.message : "Preview failed");
    }
  }

  return (
    <form
      aria-label="Mover"
      className="grid gap-3 md:grid-cols-2"
      onSubmit={(e) => {
        e.preventDefault();
        submit(() => api.startMover(body()));
      }}
    >
      <Field label="Employee"><ManagerPicker label="Employee" value={employeeId} onChange={(id) => { setEmployeeId(id); setDiff(null); }} /></Field>
      <Field label="New department">
        <select className="input" required value={f.department_id} onChange={(e) => { setF({ ...f, department_id: e.target.value }); setDiff(null); }}>
          <option value="">Select…</option>
          {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
      </Field>
      <Field label="New job title (optional)"><input className="input" value={f.job_title} onChange={(e) => setF({ ...f, job_title: e.target.value })} /></Field>
      <Field label="New manager"><ManagerPicker value={managerId} excludeId={employeeId ?? undefined} onChange={setManagerId} /></Field>
      <div className="md:col-span-2"><Field label="Reason"><textarea className="input" rows={2} required minLength={5} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></Field></div>
      <div className="md:col-span-2 flex gap-2">
        <button type="button" className="btn-secondary" disabled={!employeeId || !f.department_id} onClick={preview}>Preview access difference</button>
        <button className="btn-primary" disabled={busy || !diff}><Play className="h-4 w-4" /> Start mover</button>
      </div>
      {previewError && <div className="md:col-span-2"><ErrorBanner message={previewError} /></div>}
      {diff && <div className="md:col-span-2"><DifferenceView diff={diff} /></div>}
      {error && <div className="md:col-span-2"><ErrorBanner message={error} /></div>}
    </form>
  );
}

function LeaverForm() {
  const { error, busy, submit } = useSubmit();
  const [employeeId, setEmployeeId] = useState<number | null>(null);
  const [f, setF] = useState({ termination_date: "", reason: "" });
  return (
    <form
      aria-label="Leaver"
      className="grid gap-3 md:grid-cols-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (employeeId) submit(() => api.startLeaver({ employee_id: employeeId, ...f }));
      }}
    >
      <Field label="Employee"><ManagerPicker label="Employee" value={employeeId} onChange={setEmployeeId} /></Field>
      <Field label="Termination date"><input className="input" type="date" required value={f.termination_date} onChange={(e) => setF({ ...f, termination_date: e.target.value })} /></Field>
      <div className="md:col-span-2"><Field label="Reason"><textarea className="input" rows={2} required minLength={5} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></Field></div>
      <p className="text-xs text-slate-500 md:col-span-2">
        Terminates the identity, disables the directory account and revokes all access. The identity and its audit
        history are kept.
      </p>
      {error && <div className="md:col-span-2"><ErrorBanner message={error} /></div>}
      <div className="md:col-span-2"><button className="btn-danger" disabled={busy || !employeeId}><Play className="h-4 w-4" /> Start leaver</button></div>
    </form>
  );
}

function Connectors() {
  const { can } = useAuth();
  const list = useApi(() => api.connectors(), []);
  const [error, setError] = useState<string | null>(null);
  const admin = can("simulation:control");
  return (
    <Card title="Simulated provisioning connectors">
      <p className="mb-3 text-sm text-slate-600">
        Offline connectors make grant and revoke steps fail, to show failure handling and retries.
        {admin ? "" : " Only a System Administrator can change them."}
      </p>
      {error && <ErrorBanner message={error} />}
      <div className="flex flex-wrap gap-2">
        {list.data?.map((c) => (
          <button
            key={c.application_id}
            disabled={!admin}
            className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset ${
              c.status === "online" ? "bg-emerald-50 text-emerald-700 ring-emerald-600/20" : "bg-rose-50 text-rose-700 ring-rose-600/20"
            }`}
            onClick={async () => {
              setError(null);
              try {
                await api.setConnector(c.application_id, c.status === "online" ? "offline" : "online");
                list.reload();
              } catch (e) {
                setError(e instanceof Error ? e.message : "Change failed");
              }
            }}
          >
            {c.status === "online" ? <PlugZap className="h-3 w-3" aria-hidden /> : <Plug className="h-3 w-3" aria-hidden />}
            {c.name}: {c.status}
            {admin && <span className="sr-only">, select to switch {c.status === "online" ? "offline" : "online"}</span>}
          </button>
        ))}
      </div>
    </Card>
  );
}

export function WorkflowListPage() {
  const [kind, setKind] = useState<Kind | null>(null);
  // Dashboard and notification links open this page pre-filtered (?status=failed).
  const [params] = useSearchParams();
  const [filters, setFilters] = useState({ workflow_type: params.get("type") ?? "", status: params.get("status") ?? "" });
  const [offset, setOffset] = useState(0);
  const list = useApi(() => api.workflows({ ...filters, limit: LIMIT, offset }), [filters, offset]);
  const navigate = useNavigate();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Joiner · mover · leaver"
        description="Joiner, Mover and Leaver automation over the simulated directory. Each step is recorded and audited."
        actions={(["joiner", "mover", "leaver"] as Kind[]).map((k) => (
          <button key={k} className={kind === k ? "btn-primary" : "btn-secondary"} onClick={() => setKind(kind === k ? null : k)}>
            New {k}
          </button>
        ))}
      />
      {kind && (
        <Card title={`Start ${kind} workflow`}>
          {kind === "joiner" && <JoinerForm />}
          {kind === "mover" && <MoverForm />}
          {kind === "leaver" && <LeaverForm />}
        </Card>
      )}
      <Connectors />
      <Card>
        <div className="mb-4 flex flex-wrap gap-3">
          <select aria-label="Type" className="input max-w-xs" value={filters.workflow_type} onChange={(e) => { setFilters({ ...filters, workflow_type: e.target.value }); setOffset(0); }}>
            <option value="">All types</option>
            <option value="joiner">Joiner</option>
            <option value="mover">Mover</option>
            <option value="leaver">Leaver</option>
          </select>
          <select aria-label="Status" className="input max-w-xs" value={filters.status} onChange={(e) => { setFilters({ ...filters, status: e.target.value }); setOffset(0); }}>
            <option value="">All statuses</option>
            {["in_progress", "awaiting_approval", "failed", "completed", "cancelled"].map((s) => (
              <option key={s} value={s}>{s.replace(/_/g, " ")}</option>
            ))}
          </select>
        </div>
        {list.loading && !list.data && <Loading />}
        {list.error && <ErrorBanner message={list.error} onRetry={list.reload} />}
        {list.data && list.data.items.length === 0 && <EmptyState message="No workflows match these filters." />}
        {list.data && list.data.items.length > 0 && (
          <>
            <div className="overflow-x-auto" tabIndex={0}>
              <table className="min-w-full divide-y divide-slate-200">
                <thead>
                  <tr>
                    <th scope="col" className="th">#</th>
                    <th scope="col" className="th">Type</th>
                    <th scope="col" className="th">Identity</th>
                    <th scope="col" className="th">Status</th>
                    <th scope="col" className="th">Progress</th>
                    <th scope="col" className="th hidden md:table-cell">Started by</th>
                    <th scope="col" className="th hidden lg:table-cell">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {list.data.items.map((w) => (
                    <tr key={w.id} className="cursor-pointer hover:bg-slate-50" onClick={() => navigate(`/workflows/${w.id}`)}>
                      <td className="td"><Link to={`/workflows/${w.id}`} onClick={(e) => e.stopPropagation()}>#{w.id}</Link></td>
                      <td className="td capitalize">{w.workflow_type}</td>
                      <td className="td font-medium text-slate-900">{w.employee_name} <span className="text-xs text-slate-500">{w.employee_number}</span></td>
                      <td className="td"><Badge value={w.status} /></td>
                      <td className="td text-sm">{w.steps_done}/{w.steps_total}{w.failed_steps > 0 && <span className="ml-1 text-rose-700">· {w.failed_steps} failed</span>}</td>
                      <td className="td hidden md:table-cell">{w.initiated_by_name ?? "—"}</td>
                      <td className="td hidden lg:table-cell">{formatDate(w.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination total={list.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
          </>
        )}
      </Card>
    </div>
  );
}

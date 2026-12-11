import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { AuditEntry, AuditFilters, ReportFilters, ReportInfo } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Card, EmptyState, ErrorBanner, Loading, PageHeader, Pagination } from "../../components/ui";
import { TabPanel, Tabs } from "../../components/Tabs";
import { useUrlState } from "../../lib/useUrlState";
import { formatDateTime } from "../../lib/format";

const PAGE = 50;

function fmt(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}T/.test(value)) return formatDateTime(value);
  return String(value);
}

function ExportButton({ onExport }: { onExport: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="flex items-center gap-2">
      <button
        className="btn-secondary"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          setError(null);
          try {
            await onExport();
          } catch (e) {
            setError(e instanceof Error ? e.message : "Export failed");
          } finally {
            setBusy(false);
          }
        }}
      >
        <Download className="h-4 w-4" /> {busy ? "Exporting..." : "Export CSV"}
      </button>
      {error && <span className="text-xs text-rose-700">{error}</span>}
    </div>
  );
}

// --- Reports ----------------------------------------------------------------------------------

function ReportView({ info }: { info: ReportInfo }) {
  const [filters, setFilters] = useState<ReportFilters>({});
  const [offset, setOffset] = useState(0);
  const departments = useApi(() => (info.filters.includes("department_id") ? api.departments() : Promise.resolve([])), [info.id]);
  const { data, error, loading, reload } = useApi(
    () => api.report(info.id, filters, PAGE, offset),
    [info.id, JSON.stringify(filters), offset],
  );
  const set = (k: keyof ReportFilters, v: string) => {
    setOffset(0);
    setFilters((f) => ({ ...f, [k]: v || undefined }));
  };
  return (
    <div className="space-y-3">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">{info.title}</h2>
        <p className="text-sm text-slate-600">{info.description}</p>
        {info.notes.map((n) => (
          <p key={n} className="text-xs text-slate-500">
            {n}
          </p>
        ))}
        <p className="text-xs text-slate-500">Scope: {info.scope}</p>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        {info.filters.includes("department_id") && (
          <select className="input w-auto" aria-label="Department" value={filters.department_id ?? ""} onChange={(e) => set("department_id", e.target.value)}>
            <option value="">All departments</option>
            {departments.data?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        )}
        {info.filters.includes("status") && (
          <select className="input w-auto" aria-label="Status" value={filters.status ?? ""} onChange={(e) => set("status", e.target.value)}>
            <option value="">Any status</option>
            {info.status_options.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        )}
        {info.filters.includes("date_from") && (
          <>
            <label className="text-xs text-slate-600">
              {info.date_label ?? "Date"} from
              <input type="date" className="input mt-1" aria-label="From" value={filters.date_from ?? ""} onChange={(e) => set("date_from", e.target.value)} />
            </label>
            <label className="text-xs text-slate-600">
              to
              <input type="date" className="input mt-1" aria-label="To" value={filters.date_to ?? ""} onChange={(e) => set("date_to", e.target.value)} />
            </label>
          </>
        )}
        <div className="ml-auto">
          <ExportButton onExport={() => api.exportReport(info.id, filters)} />
        </div>
      </div>
      {loading && !data ? (
        <Loading />
      ) : error ? (
        <ErrorBanner message={error} onRetry={reload} />
      ) : !data?.rows.length ? (
        <EmptyState message="No rows match these filters." />
      ) : (
        <>
          <div className="overflow-x-auto" tabIndex={0}>
            <table className="min-w-full divide-y divide-slate-200" aria-label={`${info.title} report`}>
              <thead>
                <tr>
                  {data.columns.map((c) => (
                    <th scope="col" key={c.key} className="th whitespace-nowrap">
                      {c.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.rows.map((r, i) => (
                  <tr key={i}>
                    {data.columns.map((c) => (
                      <td key={c.key} className="td text-xs">
                        {fmt(r[c.key])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination total={data.total} limit={PAGE} offset={offset} onChange={setOffset} />
          <p className="text-xs text-slate-500">Generated {formatDateTime(data.generated_at)} from live data.</p>
        </>
      )}
    </div>
  );
}

function Reports() {
  const { data, error, loading, reload } = useApi(() => api.reports(), []);
  const [selected, setSelected] = useState<string | null>(null);
  useEffect(() => {
    if (data?.length && !selected) setSelected(data[0].id);
  }, [data, selected]);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  const info = data?.find((r) => r.id === selected);
  return (
    <div className="grid gap-6 lg:grid-cols-[16rem_1fr]">
      <nav aria-label="Reports" className="space-y-1">
        {data?.map((r) => (
          <button
            key={r.id}
            onClick={() => setSelected(r.id)}
            aria-current={r.id === selected}
            className={`block w-full rounded-md px-3 py-2 text-left text-sm ${
              r.id === selected ? "bg-sky-50 font-medium text-sky-800" : "text-slate-700 hover:bg-slate-50"
            }`}
          >
            {r.title}
          </button>
        ))}
      </nav>
      <div className="min-w-0">{info && <ReportView key={info.id} info={info} />}</div>
    </div>
  );
}

// --- Audit log --------------------------------------------------------------------------------

function StateBlock({ title, value }: { title: string; value: unknown }) {
  if (value === null || value === undefined) return null;
  return (
    <div>
      <div className="text-xs font-semibold uppercase text-slate-500">{title}</div>
      <pre className="mt-1 max-h-48 overflow-auto rounded bg-slate-50 p-2 text-xs">{JSON.stringify(value, null, 2)}</pre>
    </div>
  );
}

function HistoryList({ title, items, onOpen }: { title: string; items: AuditEntry[]; onOpen: (id: number) => void }) {
  if (!items.length) return null;
  return (
    <div>
      <div className="text-xs font-semibold uppercase text-slate-500">{title}</div>
      <ul className="mt-1 space-y-1 text-xs">
        {items.map((h) => (
          <li key={h.id}>
            <button className="text-sky-700 hover:underline" onClick={() => onOpen(h.id)}>
              #{h.id} {h.action}
            </button>{" "}
            <span className="text-slate-500">
              {formatDateTime(h.created_at)} · {h.actor_name ?? "—"}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function AuditDetail({ id, onOpen, onClose }: { id: number; onOpen: (id: number) => void; onClose: () => void }) {
  const { data, error, loading } = useApi(() => api.auditLog(id), [id]);
  return (
    <Card title={`Audit entry #${id}`}>
      {loading && !data ? (
        <Loading />
      ) : error ? (
        <ErrorBanner message={error} />
      ) : data ? (
        <div className="space-y-3 text-sm" aria-label="Audit entry detail">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono font-medium">{data.action}</span>
            <Badge value={data.result} />
            <button className="btn-secondary ml-auto px-2 py-1 text-xs" onClick={onClose}>
              Close
            </button>
          </div>
          <dl className="grid grid-cols-[8rem_1fr] gap-x-3 gap-y-1 text-xs">
            <dt className="text-slate-500">When</dt>
            <dd>{formatDateTime(data.created_at)}</dd>
            <dt className="text-slate-500">Actor</dt>
            <dd>{data.actor_name ? `${data.actor_name} (${data.actor_email}, ${data.actor_role})` : "system"}</dd>
            <dt className="text-slate-500">Target</dt>
            <dd>
              {data.target_type} {data.target_id}
            </dd>
            <dt className="text-slate-500">Identity</dt>
            <dd>{data.employee_name ? `${data.employee_name} (${data.employee_number})` : "—"}</dd>
            <dt className="text-slate-500">Related</dt>
            <dd>{data.related_type ? `${data.related_type} ${data.related_id}` : "—"}</dd>
          </dl>
          <StateBlock title="Previous state" value={data.before} />
          <StateBlock title="New state" value={data.after} />
          <StateBlock title="Details" value={data.details} />
          <HistoryList title={`Other entries for ${data.target_type} ${data.target_id}`} items={data.entity_history} onOpen={onOpen} />
          <HistoryList title={`Other entries for ${data.related_type} ${data.related_id}`} items={data.related_history} onOpen={onOpen} />
        </div>
      ) : null}
    </Card>
  );
}

function AuditLog() {
  const [draft, setDraft] = useState<AuditFilters>({});
  const [filters, setFilters] = useState<AuditFilters>({});
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<number | null>(null);
  const facets = useApi(() => api.auditFacets(), []);
  const { data, error, loading, reload } = useApi(
    () => api.auditLogs(filters, PAGE, offset),
    [JSON.stringify(filters), offset],
  );
  const set = (k: keyof AuditFilters, v: string) => setDraft((f) => ({ ...f, [k]: v || undefined }));
  return (
    <div className="space-y-4">
      <p className="text-xs text-slate-500">
        Audit entries are append-only: they cannot be edited or deleted through the application, and the database
        rejects changes.
      </p>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setOffset(0);
          setFilters(draft);
        }}
      >
        <input className="input w-56" placeholder="Search action, target id, details" aria-label="Search" value={draft.q ?? ""} onChange={(e) => set("q", e.target.value)} />
        <select className="input w-auto" aria-label="Action" value={draft.action ?? ""} onChange={(e) => set("action", e.target.value)}>
          <option value="">Any action</option>
          {facets.data?.actions.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
        <select className="input w-auto" aria-label="Actor" value={draft.actor_user_id ?? ""} onChange={(e) => set("actor_user_id", e.target.value)}>
          <option value="">Any actor</option>
          {facets.data?.actors.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
        <select className="input w-auto" aria-label="Target type" value={draft.target_type ?? ""} onChange={(e) => set("target_type", e.target.value)}>
          <option value="">Any target</option>
          {facets.data?.target_types.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
        <input className="input w-28" placeholder="Target id" aria-label="Target id" value={draft.target_id ?? ""} onChange={(e) => set("target_id", e.target.value)} />
        <select className="input w-auto" aria-label="Result" value={draft.result ?? ""} onChange={(e) => set("result", e.target.value)}>
          <option value="">Any result</option>
          <option value="success">success</option>
          <option value="failure">failure</option>
          <option value="denied">denied</option>
        </select>
        <label className="text-xs text-slate-600">
          From
          <input type="date" className="input mt-1" aria-label="From" value={draft.date_from ?? ""} onChange={(e) => set("date_from", e.target.value)} />
        </label>
        <label className="text-xs text-slate-600">
          To
          <input type="date" className="input mt-1" aria-label="To" value={draft.date_to ?? ""} onChange={(e) => set("date_to", e.target.value)} />
        </label>
        <button className="btn-primary" type="submit">
          Search
        </button>
        <button
          className="btn-secondary"
          type="button"
          onClick={() => {
            setDraft({});
            setFilters({});
            setOffset(0);
          }}
        >
          Clear
        </button>
        <div className="ml-auto">
          <ExportButton onExport={() => api.exportAuditLogs(filters)} />
        </div>
      </form>
      {open !== null && <AuditDetail id={open} onOpen={setOpen} onClose={() => setOpen(null)} />}
      {loading && !data ? (
        <Loading />
      ) : error ? (
        <ErrorBanner message={error} onRetry={reload} />
      ) : !data?.items.length ? (
        <EmptyState message="No audit entries match." />
      ) : (
        <>
          <table className="min-w-full divide-y divide-slate-200" aria-label="Audit log">
            <thead>
              <tr>
                <th scope="col" className="th">When</th>
                <th scope="col" className="th">Actor</th>
                <th scope="col" className="th">Action</th>
                <th scope="col" className="th">Result</th>
                <th scope="col" className="th">Target</th>
                <th scope="col" className="th">Identity</th>
                <th scope="col" className="th">Related</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.items.map((e) => (
                <tr key={e.id}>
                  <td className="td whitespace-nowrap text-xs">{formatDateTime(e.created_at)}</td>
                  <td className="td text-xs">{e.actor_name ?? "system"}</td>
                  <td className="td">
                    <button className="font-mono text-xs text-sky-700 hover:underline" onClick={() => setOpen(e.id)}>
                      {e.action}
                    </button>
                  </td>
                  <td className="td">
                    <Badge value={e.result} />
                  </td>
                  <td className="td text-xs">
                    {e.target_type} {e.target_id}
                  </td>
                  <td className="td text-xs">{e.employee_name ?? "—"}</td>
                  <td className="td text-xs">{e.related_type ? `${e.related_type} ${e.related_id}` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination total={data.total} limit={PAGE} offset={offset} onChange={setOffset} />
        </>
      )}
    </div>
  );
}

export function AuditReportsPage() {
  const { can } = useAuth();
  const auditor = can("audit:view");
  const [tab, setTab] = useUrlState<"reports" | "audit">("tab", "reports", ["reports", "audit"]);
  return (
    <div className="space-y-6">
      <PageHeader
        title={can("report:view_all") ? "Audit & reports" : "Reports"}
        description={
          can("report:view_all")
            ? "Operational reports with CSV export, and the append-only audit trail."
            : "Reports about your team. Exports contain only identities you are allowed to see."
        }
      />
      <Card>
        {auditor && (
          <div className="mb-4 border-b border-slate-200">
            <Tabs label="Audit and reports views" idPrefix="audit" value={tab} onChange={setTab} tabs={[{ id: "reports" as const, label: "Reports" }, { id: "audit" as const, label: "Audit log" }]} />
          </div>
        )}
        {auditor ? (
          <TabPanel idPrefix="audit" value={tab}>
            {tab === "reports" ? <Reports /> : <AuditLog />}
          </TabPanel>
        ) : (
          <Reports />
        )}
      </Card>
    </div>
  );
}

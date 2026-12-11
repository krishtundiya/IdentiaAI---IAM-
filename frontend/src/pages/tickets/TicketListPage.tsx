import { FormEvent, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import { useOpenNewFromUrl } from "../../lib/useUrlState";
import type { TicketMeta } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  Loading,
  PageHeader,
  Pagination,
} from "../../components/ui";
import { formatDate } from "../../lib/format";

const LIMIT = 25;

function NewTicketForm({ meta, onCancel }: { meta: TicketMeta; onCancel: () => void }) {
  const navigate = useNavigate();
  const { can } = useAuth();
  const staff = can("ticket:process");
  const [form, setForm] = useState({
    employee_id: "",
    short_description: "",
    description: "",
    category: "Other IAM Incident",
    priority: "medium",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form, v: string) => setForm((f) => ({ ...f, [k]: v }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const created = await api.createTicket({
        short_description: form.short_description,
        description: form.description,
        category: form.category,
        priority: form.priority,
        employee_id: form.employee_id ? Number(form.employee_id) : undefined,
      });
      navigate(`/tickets/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create ticket");
      setBusy(false);
    }
  }

  return (
    <Card title="New IAM ticket">
      <form onSubmit={submit} className="grid gap-4 md:grid-cols-2" aria-label="New ticket">
        <label className="text-sm md:col-span-2">
          <span className="font-medium text-slate-700">Short description</span>
          <input
            className="input mt-1"
            required
            minLength={5}
            maxLength={200}
            value={form.short_description}
            onChange={(e) => set("short_description", e.target.value)}
          />
        </label>
        <label className="text-sm md:col-span-2">
          <span className="font-medium text-slate-700">Description</span>
          <textarea
            className="input mt-1"
            rows={4}
            required
            minLength={10}
            maxLength={4000}
            value={form.description}
            onChange={(e) => set("description", e.target.value)}
          />
        </label>
        <label className="text-sm">
          <span className="font-medium text-slate-700">Category</span>
          <select className="input mt-1" value={form.category} onChange={(e) => set("category", e.target.value)}>
            {meta.categories.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="font-medium text-slate-700">Priority</span>
          <select className="input mt-1" value={form.priority} onChange={(e) => set("priority", e.target.value)}>
            {meta.priorities.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="font-medium text-slate-700">
            Affected identity ID {staff ? "(required for staff)" : "(leave blank for yourself)"}
          </span>
          <input
            className="input mt-1"
            type="number"
            min={1}
            required={staff}
            value={form.employee_id}
            onChange={(e) => set("employee_id", e.target.value)}
          />
        </label>
        {error && (
          <div className="md:col-span-2">
            <ErrorBanner message={error} />
          </div>
        )}
        <div className="flex justify-end gap-2 md:col-span-2">
          <button type="button" className="btn-secondary" onClick={onCancel}>
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={busy}>
            Create ticket
          </button>
        </div>
      </form>
    </Card>
  );
}

export function TicketListPage() {
  const { can } = useAuth();
  const staff = can("ticket:process");
  const meta = useApi(() => api.ticketMeta(), []);
  // Dashboard and notification links open this page pre-filtered (?status=open, ?open_only=1).
  const [params] = useSearchParams();
  const [filters, setFilters] = useState({
    search: "",
    status: params.get("status") ?? "",
    category: "",
    priority: "",
    open_only: params.get("open_only") === "1",
    assigned_to_me: false,
  });
  const [searchInput, setSearchInput] = useState("");
  const [offset, setOffset] = useState(0);
  const [openNew, clearNew] = useOpenNewFromUrl();
  const [creatingState, setCreatingState] = useState(false);
  const creating = creatingState || openNew;
  const setCreating = (value: boolean) => {
    setCreatingState(value);
    if (!value) clearNew();
  };
  const list = useApi(
    () => api.tickets({ ...filters, limit: LIMIT, offset }),
    [filters, offset],
  );
  const navigate = useNavigate();

  const setFilter = (k: keyof typeof filters, v: string | boolean) => {
    setFilters((f) => ({ ...f, [k]: v }));
    setOffset(0);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={staff ? "Tickets" : "My help tickets"}
        description={
          staff
            ? "Synthetic IAM tickets. AI analysis gives suggestions only; analysts make every decision."
            : "Raise and follow your IAM requests."
        }
        actions={
          !creating && (
            <button className="btn-primary" onClick={() => setCreating(true)}>
              <Plus className="h-4 w-4" /> New ticket
            </button>
          )
        }
      />

      {creating && meta.data && <NewTicketForm meta={meta.data} onCancel={() => setCreating(false)} />}

      <Card>
        <div className="mb-4 grid gap-3 md:grid-cols-5">
          <form
            className="relative md:col-span-2"
            onSubmit={(e) => {
              e.preventDefault();
              setFilter("search", searchInput.trim());
            }}
          >
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              aria-label="Search tickets"
              className="input pl-9"
              placeholder="Search number or text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </form>
          <select aria-label="Status" className="input" value={filters.status} onChange={(e) => setFilter("status", e.target.value)}>
            <option value="">All statuses</option>
            {meta.data?.statuses.map((s) => (
              <option key={s} value={s}>
                {s.replace(/_/g, " ")}
              </option>
            ))}
          </select>
          <select aria-label="Category" className="input" value={filters.category} onChange={(e) => setFilter("category", e.target.value)}>
            <option value="">All categories</option>
            {meta.data?.categories.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
          <select aria-label="Priority" className="input" value={filters.priority} onChange={(e) => setFilter("priority", e.target.value)}>
            <option value="">All priorities</option>
            {meta.data?.priorities.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </div>
        <div className="mb-3 flex flex-wrap gap-4 text-sm text-slate-700">
          <label className="inline-flex items-center gap-2">
            <input type="checkbox" checked={filters.open_only} onChange={(e) => setFilter("open_only", e.target.checked)} />
            Open only
          </label>
          {staff && (
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={filters.assigned_to_me}
                onChange={(e) => setFilter("assigned_to_me", e.target.checked)}
              />
              Assigned to me
            </label>
          )}
        </div>

        {list.loading && <Loading />}
        {list.error && <ErrorBanner message={list.error} onRetry={list.reload} />}
        {list.data && list.data.items.length === 0 && <EmptyState message="No tickets match these filters." />}
        {list.data && list.data.items.length > 0 && (
          <>
            <div className="overflow-x-auto" tabIndex={0}>
              <table className="min-w-full divide-y divide-slate-200">
                <thead>
                  <tr>
                    <th scope="col" className="th">Number</th>
                    <th scope="col" className="th">Summary</th>
                    <th scope="col" className="th hidden md:table-cell">Category</th>
                    <th scope="col" className="th">Priority</th>
                    <th scope="col" className="th">Status</th>
                    <th scope="col" className="th hidden lg:table-cell">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {list.data.items.map((t) => (
                    <tr key={t.id} className="cursor-pointer hover:bg-slate-50" onClick={() => navigate(`/tickets/${t.id}`)}>
                      <td className="td font-mono text-xs">
                        <Link to={`/tickets/${t.id}`} onClick={(e) => e.stopPropagation()}>
                          {t.ticket_number}
                        </Link>
                      </td>
                      <td className="td font-medium text-slate-900">{t.short_description ?? "—"}</td>
                      <td className="td hidden md:table-cell">{t.category}</td>
                      <td className="td"><Badge value={t.priority} /></td>
                      <td className="td"><Badge value={t.status} /></td>
                      <td className="td hidden lg:table-cell">{formatDate(t.created_at)}</td>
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

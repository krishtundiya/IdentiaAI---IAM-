import { ReactNode, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { Activity, AppWindow, ClipboardList, KeyRound, LifeBuoy, Pencil, Power, PowerOff } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { GroupMembership, HistoryEntry, RequestSummary, TicketSummary } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, ConfirmDialog, EmptyState, ErrorBanner, Loading, SuccessBanner } from "../../components/ui";
import { TabPanel, Tabs } from "../../components/Tabs";
import { SortableHeader, useSort } from "../../components/table";
import { formatDate, formatDateTime, humanize } from "../../lib/format";
import { useUrlState } from "../../lib/useUrlState";
import { EffectiveAccessTab } from "./EffectiveAccessTab";

type Tab = "access" | "effective" | "requests" | "tickets" | "history";
const TAB_TITLES: Record<Tab, string> = {
  access: "Applications & groups",
  effective: "Effective access",
  requests: "Requests",
  tickets: "Tickets",
  history: "History",
};

const ELEVATED = new Set(["high", "critical", "privileged"]);
const OPEN_TICKETS = new Set(["open", "in_progress", "escalated"]);

interface Loaded<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
}

function SectionState<T>({ state, empty, children }: { state: Loaded<T[]>; empty: string; children: (rows: T[]) => ReactNode }) {
  if (state.loading && !state.data) return <Loading />;
  if (state.error) return <ErrorBanner message={state.error} />;
  if (!state.data?.length) return <EmptyState message={empty} />;
  return <>{children(state.data)}</>;
}

function AccessTab({ state }: { state: Loaded<GroupMembership[]> }) {
  const { rows, sort, toggle } = useSort(state.data ?? [], {
    application: (m) => m.application_name,
    group: (m) => m.group_name,
    risk: (m) => ["low", "medium", "high", "critical", "privileged"].indexOf(m.risk_level),
    assigned: (m) => m.assigned_at,
  });
  return (
    <SectionState state={state} empty="No group memberships.">
      {() => (
        <div className="overflow-x-auto" tabIndex={0}>
          <table className="min-w-full divide-y divide-slate-200">
            <thead>
              <tr>
                <SortableHeader label="Application" column="application" sort={sort} onToggle={toggle} />
                <SortableHeader label="Group" column="group" sort={sort} onToggle={toggle} />
                <SortableHeader label="Risk" column="risk" sort={sort} onToggle={toggle} />
                <th scope="col" className="th">Status</th>
                <SortableHeader label="Assigned" column="assigned" sort={sort} onToggle={toggle} />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((m) => (
                <tr key={m.membership_id}>
                  <td className="td font-medium text-slate-900">{m.application_name}</td>
                  <td className="td">{m.group_name}</td>
                  <td className="td"><Badge value={m.risk_level} /></td>
                  <td className="td"><Badge value={m.status} /></td>
                  <td className="td whitespace-nowrap">{formatDate(m.assigned_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </SectionState>
  );
}

function RequestsTab({ state }: { state: Loaded<RequestSummary[]> }) {
  return (
    <SectionState state={state} empty="No access requests.">
      {(rows) => (
        <div className="overflow-x-auto" tabIndex={0}>
          <table className="min-w-full divide-y divide-slate-200">
            <thead>
              <tr>
                <th scope="col" className="th">Request</th>
                <th scope="col" className="th">Access</th>
                <th scope="col" className="th">Type</th>
                <th scope="col" className="th">Status</th>
                <th scope="col" className="th">Raised</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="td">
                    <Link className="font-medium text-sky-700 hover:underline" to={`/requests/${r.id}`}>
                      #{r.id}
                    </Link>
                  </td>
                  <td className="td">
                    <span className="block font-medium text-slate-900">{r.group_name}</span>
                    <span className="block max-w-md truncate text-xs text-slate-600" title={r.justification}>
                      {r.justification}
                    </span>
                  </td>
                  <td className="td">{r.request_type === "revoke" ? "Removal" : "Access"}</td>
                  <td className="td">
                    <Badge value={r.status} />
                    {r.status === "pending" && r.current_stage && (
                      <span className="mt-1 block text-xs text-slate-600">Waiting on {r.current_stage === "iam" ? "IAM team" : "manager"}</span>
                    )}
                  </td>
                  <td className="td whitespace-nowrap">{formatDate(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </SectionState>
  );
}

function TicketsTab({ state }: { state: Loaded<TicketSummary[]> }) {
  return (
    <SectionState state={state} empty="No tickets.">
      {(rows) => (
        <div className="overflow-x-auto" tabIndex={0}>
          <table className="min-w-full divide-y divide-slate-200">
            <thead>
              <tr>
                <th scope="col" className="th">Ticket</th>
                <th scope="col" className="th">Category</th>
                <th scope="col" className="th">Priority</th>
                <th scope="col" className="th">Status</th>
                <th scope="col" className="th">Raised</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((t) => (
                <tr key={t.id}>
                  <td className="td">
                    <Link className="font-mono text-sm font-medium text-sky-700 hover:underline" to={`/tickets/${t.id}`}>
                      {t.ticket_number}
                    </Link>
                  </td>
                  <td className="td">{humanize(t.category)}</td>
                  <td className="td"><Badge value={t.priority} /></td>
                  <td className="td"><Badge value={t.status} /></td>
                  <td className="td whitespace-nowrap">{formatDate(t.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </SectionState>
  );
}

function detailValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function HistoryTab({ id }: { id: number }) {
  const state = useApi(() => api.employeeHistory(id), [id]);
  return (
    <SectionState<HistoryEntry> state={state} empty="No recorded changes yet.">
      {(rows) => (
        <ol className="relative space-y-4 border-l border-slate-200 pl-5">
          {rows.map((h) => (
            <li key={h.id} className="relative">
              <span aria-hidden className="absolute -left-[1.6rem] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-sky-600" />
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="text-sm font-medium text-slate-900">{humanize(h.action)}</span>
                <time dateTime={h.created_at} className="text-xs text-slate-600">
                  {formatDateTime(h.created_at)}
                </time>
                <span className="text-xs text-slate-600">by {h.actor_name ?? (h.actor_user_id ? `user #${h.actor_user_id}` : "system")}</span>
              </div>
              {Object.keys(h.details).length > 0 && (
                <dl className="mt-2 grid gap-x-4 gap-y-1 rounded-md bg-slate-50 p-3 text-xs sm:grid-cols-[10rem_1fr]">
                  {Object.entries(h.details).map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="text-slate-600">{humanize(k)}</dt>
                      <dd className="break-words text-slate-900">{detailValue(v)}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </li>
          ))}
        </ol>
      )}
    </SectionState>
  );
}

function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap justify-between gap-x-4 gap-y-1 py-2">
      <dt className="text-sm text-slate-600">{label}</dt>
      <dd className="text-right text-sm font-medium text-slate-900">{children}</dd>
    </div>
  );
}

function Glance({ label, value, icon, hint }: { label: string; value: ReactNode; icon: ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between text-slate-600">
        <span className="text-sm font-medium">{label}</span>
        <span aria-hidden>{icon}</span>
      </div>
      <div className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{value}</div>
      {hint && <div className="text-xs text-slate-600">{hint}</div>}
    </div>
  );
}

function RiskGlance({ id }: { id: number }) {
  const risk = useApi(() => api.riskIdentity(id), [id]);
  const value = risk.data ? (
    <span className="flex items-center gap-2">
      {risk.data.score}
      <Badge value={risk.data.level} />
    </span>
  ) : (
    "—"
  );
  return (
    <Link to={`/analytics/identities/${id}`} className="block rounded-xl transition-colors hover:bg-slate-50">
      <Glance label="Risk score" value={value} icon={<Activity className="h-4 w-4" />} hint="Rule-based · open evidence" />
    </Link>
  );
}

export function IdentityDetailPage() {
  const id = Number(useParams().id);
  const { can } = useAuth();
  const location = useLocation();
  const flash = (location.state as { flash?: string } | null)?.flash;
  const { data: emp, error, loading, reload } = useApi(() => api.employee(id), [id]);
  const access = useApi(() => api.employeeAccess(id), [id]);
  const requests = useApi(() => api.employeeRequests(id), [id]);
  const tickets = useApi(() => api.employeeTickets(id), [id]);
  const tabs: Tab[] = can("employee:read_all")
    ? ["access", "effective", "requests", "tickets", "history"]
    : ["access", "effective", "requests", "tickets"];
  const [tab, setTab] = useUrlState<Tab>("tab", "access", tabs);
  const [confirm, setConfirm] = useState<"activate" | "deactivate" | null>(null);
  const [message, setMessage] = useState<string | null>(flash ?? null);

  if (loading && !emp) return <Loading />;
  if (error) return <ErrorBanner message={error} />;
  if (!emp) return null;

  const isActive = emp.employment_status === "active";
  const activeAccess = access.data?.filter((m) => m.status === "active");
  const apps = activeAccess ? new Set(activeAccess.map((m) => m.application_id)).size : null;
  const elevated = activeAccess?.filter((m) => ELEVATED.has(m.risk_level)).length ?? null;
  const pending = requests.data?.filter((r) => r.status === "pending").length ?? null;
  const openTickets = tickets.data?.filter((t) => OPEN_TICKETS.has(t.status)).length ?? null;
  const show = (n: number | null) => (n === null ? "—" : n);

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex min-w-0 items-center gap-4">
          <span aria-hidden className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-sky-100 text-lg font-semibold text-sky-900">
            {initials(emp.name)}
          </span>
          <div className="min-w-0">
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{emp.name}</h1>
            <p className="text-sm text-slate-600">
              {emp.job_title} · {emp.department_name}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              <Badge value={emp.employment_status} />
              <Badge value={emp.ad_account_enabled ? "enabled" : "disabled"} />
              {emp.ad_account_locked && <Badge value="locked" />}
              <span className="font-mono text-xs text-slate-600">
                {emp.employee_number} · {emp.ad_username}
              </span>
            </div>
          </div>
        </div>
        {can("employee:write") && (
          <div className="flex flex-wrap gap-2">
            <Link to={`/identities/${id}/edit`} className="btn-secondary">
              <Pencil className="h-4 w-4" aria-hidden /> Edit
            </Link>
            {isActive ? (
              <button className="btn-danger" onClick={() => setConfirm("deactivate")}>
                <PowerOff className="h-4 w-4" aria-hidden /> Deactivate
              </button>
            ) : (
              <button className="btn-primary" onClick={() => setConfirm("activate")}>
                <Power className="h-4 w-4" aria-hidden /> Activate
              </button>
            )}
          </div>
        )}
      </section>

      {message && <SuccessBanner message={message} />}

      <section aria-label="At a glance" className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-5">
        <Glance label="Applications" value={show(apps)} icon={<AppWindow className="h-4 w-4" />} hint={activeAccess ? `${activeAccess.length} active groups` : undefined} />
        <Glance label="Elevated access" value={show(elevated)} icon={<KeyRound className="h-4 w-4" />} hint="High, critical or privileged" />
        <Glance label="Pending requests" value={show(pending)} icon={<ClipboardList className="h-4 w-4" />} />
        <Glance label="Open tickets" value={show(openTickets)} icon={<LifeBuoy className="h-4 w-4" />} />
        {can("security:analytics") && <RiskGlance id={id} />}
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-5 lg:col-span-2">
          <div className="mb-4 border-b border-slate-200">
            <Tabs label="Identity profile sections" idPrefix="identity" value={tab} onChange={setTab} tabs={tabs.map((t) => ({ id: t, label: TAB_TITLES[t] }))} />
          </div>
          <TabPanel idPrefix="identity" value={tab}>
            {tab === "access" && <AccessTab state={access} />}
            {tab === "effective" && <EffectiveAccessTab id={id} />}
            {tab === "requests" && <RequestsTab state={requests} />}
            {tab === "tickets" && <TicketsTab state={tickets} />}
            {tab === "history" && <HistoryTab id={id} key={emp.employment_status} />}
          </TabPanel>
        </section>

        <aside aria-label="Identity details" className="space-y-6">
          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-base font-semibold text-slate-900">Employment</h2>
            <dl className="mt-2 divide-y divide-slate-100">
              <Fact label="Employee number">{emp.employee_number}</Fact>
              <Fact label="Email">
                <span className="break-all">{emp.email}</span>
              </Fact>
              <Fact label="Department">{emp.department_name}</Fact>
              <Fact label="Manager">
                {emp.manager_id && emp.manager_name ? (
                  can("employee:read_all") ? (
                    <Link className="text-sky-700 hover:underline" to={`/identities/${emp.manager_id}`}>
                      {emp.manager_name}
                    </Link>
                  ) : (
                    emp.manager_name
                  )
                ) : (
                  "—"
                )}
              </Fact>
              <Fact label="Direct reports">{emp.direct_report_count}</Fact>
              <Fact label="Record created">{formatDate(emp.created_at)}</Fact>
            </dl>
          </section>
          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-slate-900">Directory account</h2>
              {can("directory:manage") && (
                <Link className="text-sm font-medium text-sky-700 hover:underline" to={`/directory/users/${id}`}>
                  Manage
                </Link>
              )}
            </div>
            <dl className="mt-2 divide-y divide-slate-100">
              <Fact label="Username">
                <span className="font-mono">{emp.ad_username}</span>
              </Fact>
              <Fact label="Sign-in">
                <Badge value={emp.ad_account_enabled ? "enabled" : "disabled"} />
              </Fact>
              <Fact label="Lockout">{emp.ad_account_locked ? <Badge value="locked" /> : "Not locked"}</Fact>
            </dl>
          </section>
        </aside>
      </div>

      {confirm && (
        <ConfirmDialog
          title={confirm === "deactivate" ? "Deactivate identity?" : "Activate identity?"}
          message={
            confirm === "deactivate"
              ? `${emp.name} will be marked inactive. The record, access history and audit trail are kept.`
              : `${emp.name} will be marked active again.`
          }
          confirmLabel={confirm === "deactivate" ? "Deactivate" : "Activate"}
          danger={confirm === "deactivate"}
          requireReason
          onCancel={() => setConfirm(null)}
          onConfirm={async (reason) => {
            if (confirm === "deactivate") await api.deactivateEmployee(id, reason);
            else await api.activateEmployee(id, reason);
            setConfirm(null);
            setMessage(confirm === "deactivate" ? "Identity deactivated." : "Identity activated.");
            reload();
          }}
        />
      )}
    </div>
  );
}

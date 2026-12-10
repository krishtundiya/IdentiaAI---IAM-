import { useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { Pencil, Power, PowerOff } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import { useAuth } from "../../auth/AuthContext";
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
import { EffectiveAccessTab } from "./EffectiveAccessTab";

type Tab = "access" | "effective" | "requests" | "tickets" | "history";

function AccessTab({ id }: { id: number }) {
  const { data, error, loading } = useApi(() => api.employeeAccess(id), [id]);
  if (loading) return <Loading />;
  if (error) return <ErrorBanner message={error} />;
  if (!data?.length) return <EmptyState message="No group memberships." />;
  const apps = Array.from(new Set(data.map((m) => m.application_name)));
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">
        Applications: <strong>{apps.join(", ")}</strong>
      </p>
      <table className="min-w-full divide-y divide-slate-200">
        <thead>
          <tr>
            <th className="th">Application</th>
            <th className="th">Group</th>
            <th className="th">Risk</th>
            <th className="th">Status</th>
            <th className="th">Assigned</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {data.map((m) => (
            <tr key={m.membership_id}>
              <td className="td">{m.application_name}</td>
              <td className="td">{m.group_name}</td>
              <td className="td"><Badge value={m.risk_level} /></td>
              <td className="td"><Badge value={m.status} /></td>
              <td className="td">{new Date(m.assigned_at).toLocaleDateString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RequestsTab({ id }: { id: number }) {
  const { data, error, loading } = useApi(() => api.employeeRequests(id), [id]);
  if (loading) return <Loading />;
  if (error) return <ErrorBanner message={error} />;
  if (!data?.length) return <EmptyState message="No access requests." />;
  return (
    <ul className="divide-y divide-slate-100 text-sm">
      {data.map((r) => (
        <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
          <span>
            <Link className="font-medium text-sky-700 hover:underline" to={`/requests/${r.id}`}>
              Request #{r.id}
            </Link>{" "}
            · group {r.group_id} — <span className="text-slate-600">{r.justification}</span>
          </span>
          <Badge value={r.status} />
        </li>
      ))}
    </ul>
  );
}

function TicketsTab({ id }: { id: number }) {
  const { data, error, loading } = useApi(() => api.employeeTickets(id), [id]);
  if (loading) return <Loading />;
  if (error) return <ErrorBanner message={error} />;
  if (!data?.length) return <EmptyState message="No tickets." />;
  return (
    <ul className="divide-y divide-slate-100 text-sm">
      {data.map((t) => (
        <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
          <span>
            <span className="font-mono text-xs">{t.ticket_number}</span> · {t.category}
          </span>
          <span className="flex gap-2">
            <Badge value={t.priority} />
            <Badge value={t.status} />
          </span>
        </li>
      ))}
    </ul>
  );
}

function HistoryTab({ id }: { id: number }) {
  const { data, error, loading } = useApi(() => api.employeeHistory(id), [id]);
  if (loading) return <Loading />;
  if (error) return <ErrorBanner message={error} />;
  if (!data?.length) return <EmptyState message="No recorded changes yet." />;
  return (
    <ol className="space-y-3 text-sm">
      {data.map((h) => (
        <li key={h.id} className="rounded-md border border-slate-100 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Badge value={h.action} />
            <time className="text-xs text-slate-500">{new Date(h.created_at).toLocaleString()}</time>
          </div>
          <pre className="mt-2 overflow-x-auto whitespace-pre-wrap text-xs text-slate-600">
            {JSON.stringify(h.details, null, 2)}
          </pre>
          <div className="text-xs text-slate-500">by user #{h.actor_user_id ?? "system"}</div>
        </li>
      ))}
    </ol>
  );
}

export function IdentityDetailPage() {
  const id = Number(useParams().id);
  const { can } = useAuth();
  const location = useLocation();
  const flash = (location.state as { flash?: string } | null)?.flash;
  const { data: emp, error, loading, reload } = useApi(() => api.employee(id), [id]);
  const [tab, setTab] = useState<Tab>("access");
  const [confirm, setConfirm] = useState<"activate" | "deactivate" | null>(null);
  const [message, setMessage] = useState<string | null>(flash ?? null);

  if (loading && !emp) return <Loading />;
  if (error) return <ErrorBanner message={error} />;
  if (!emp) return null;

  const tabs: Tab[] = can("employee:read_all")
    ? ["access", "effective", "requests", "tickets", "history"]
    : ["access", "effective", "requests", "tickets"];
  const isActive = emp.employment_status === "active";

  return (
    <div className="space-y-6">
      <PageHeader
        title={emp.name}
        description={`${emp.job_title} · ${emp.department_name}`}
        actions={
          can("employee:write") && (
            <>
              <Link to={`/identities/${id}/edit`} className="btn-secondary">
                <Pencil className="h-4 w-4" /> Edit
              </Link>
              {isActive ? (
                <button className="btn-danger" onClick={() => setConfirm("deactivate")}>
                  <PowerOff className="h-4 w-4" /> Deactivate
                </button>
              ) : (
                <button className="btn-primary" onClick={() => setConfirm("activate")}>
                  <Power className="h-4 w-4" /> Activate
                </button>
              )}
            </>
          )
        }
      />
      {message && <SuccessBanner message={message} />}
      <Card>
        <dl className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Employee #", emp.employee_number],
            ["Email", emp.email],
            ["AD username", emp.ad_username],
            ["Manager", emp.manager_name ?? "—"],
            ["Direct reports", String(emp.direct_report_count)],
            ["Created", new Date(emp.created_at).toLocaleDateString()],
          ].map(([k, v]) => (
            <div key={k}>
              <dt className="text-xs text-slate-500">{k}</dt>
              <dd className="font-medium text-slate-900">{v}</dd>
            </div>
          ))}
          <div>
            <dt className="text-xs text-slate-500">Status</dt>
            <dd><Badge value={emp.employment_status} /></dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Directory account</dt>
            <dd className="flex gap-1">
              <Badge value={emp.ad_account_enabled ? "enabled" : "disabled"} />
              {emp.ad_account_locked && <Badge value="locked" />}
              {can("directory:manage") && (
                <Link className="ml-1 text-xs font-medium text-sky-700 hover:underline" to={`/directory/users/${id}`}>
                  Manage
                </Link>
              )}
            </dd>
          </div>
        </dl>
      </Card>
      <Card>
        <div role="tablist" className="mb-4 flex gap-1 border-b border-slate-200">
          {tabs.map((t) => (
            <button
              key={t}
              role="tab"
              aria-selected={tab === t}
              onClick={() => setTab(t)}
              className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium capitalize ${
                tab === t
                  ? "border-sky-600 text-sky-700"
                  : "border-transparent text-slate-500 hover:text-slate-700"
              }`}
            >
              {t === "access" ? "Applications & groups" : t === "effective" ? "Effective access" : t}
            </button>
          ))}
        </div>
        {tab === "access" && <AccessTab id={id} />}
        {tab === "effective" && <EffectiveAccessTab id={id} />}
        {tab === "requests" && <RequestsTab id={id} />}
        {tab === "tickets" && <TicketsTab id={id} />}
        {tab === "history" && <HistoryTab id={id} key={emp.employment_status} />}
      </Card>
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

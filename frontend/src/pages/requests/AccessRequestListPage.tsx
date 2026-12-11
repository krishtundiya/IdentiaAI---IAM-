import { FormEvent, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { AccessRequestSummary } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Card, EmptyState, ErrorBanner, Loading, PageHeader, Pagination } from "../../components/ui";
import { ManagerPicker } from "../identities/ManagerPicker";
import { TabPanel, Tabs } from "../../components/Tabs";
import { useOpenNewFromUrl, useUrlState } from "../../lib/useUrlState";
import { formatDate } from "../../lib/format";

const LIMIT = 25;
type Tab = "mine" | "approvals" | "all" | "roles" | "excess";

const TAB_LABELS: Record<Tab, string> = {
  mine: "My requests",
  approvals: "Awaiting my approval",
  all: "All requests",
  roles: "Roles",
  excess: "Excessive access",
};

function stageText(r: Pick<AccessRequestSummary, "status" | "current_stage" | "required_stages">) {
  if (r.status !== "pending") return null;
  const step = r.current_stage === "iam" ? 2 : 1;
  const who = r.current_stage === "iam" ? "IAM approval" : "Manager approval";
  return `${who} (${step} of ${r.required_stages})`;
}

function RequestTable({ scope, status }: { scope: "mine" | "approvals" | "all"; status: string }) {
  const [offset, setOffset] = useState(0);
  const { data, error, loading, reload } = useApi(
    () => api.accessRequests({ scope, status: status || undefined, limit: LIMIT, offset }),
    [scope, status, offset],
  );
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data?.items.length)
    return <EmptyState message={scope === "approvals" ? "Nothing is waiting for your decision." : "No access requests."} />;
  return (
    <>
      <div className="overflow-x-auto" tabIndex={0}>
        <table className="min-w-full divide-y divide-slate-200">
          <thead>
            <tr>
              <th scope="col" className="th">#</th>
              <th scope="col" className="th">Identity</th>
              <th scope="col" className="th">Access</th>
              <th scope="col" className="th">Type</th>
              <th scope="col" className="th">Risk</th>
              <th scope="col" className="th">Status</th>
              <th scope="col" className="th">Raised</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.items.map((r) => (
              <tr key={r.id}>
                <td className="td">
                  <Link className="font-medium text-sky-700 hover:underline" to={`/requests/${r.id}`}>
                    #{r.id}
                  </Link>
                </td>
                <td className="td">
                  {r.employee_name}
                  <div className="text-xs text-slate-500">{r.employee_number}</div>
                </td>
                <td className="td">
                  {r.group_name}
                  <div className="text-xs text-slate-500">{r.application_name}</div>
                </td>
                <td className="td capitalize">{r.request_type}</td>
                <td className="td">
                  <Badge value={r.risk_level} />
                </td>
                <td className="td">
                  <Badge value={r.status} />
                  {stageText(r) && <div className="mt-1 text-xs text-slate-500">{stageText(r)}</div>}
                </td>
                <td className="td text-xs text-slate-600">
                  {formatDate(r.created_at)}
                  {r.requested_by_name && <div>by {r.requested_by_name}</div>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pagination total={data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
    </>
  );
}

function NewRequestForm({ onClose }: { onClose: () => void }) {
  const { user, can } = useAuth();
  const navigate = useNavigate();
  const groups = useApi(() => api.requestableGroups(), []);
  const forOthers = can("request:approve");
  const [employeeId, setEmployeeId] = useState<number | null>(user?.employee_id ?? null);
  const [groupId, setGroupId] = useState<number | "">("");
  const [type, setType] = useState<"grant" | "revoke">("grant");
  const [justification, setJustification] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const chosen = groups.data?.find((g) => g.group_id === groupId);
  const privileged = chosen && ["high", "critical"].includes(chosen.risk_level.toLowerCase());

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!groupId) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.createAccessRequest({
        employee_id: employeeId ?? undefined,
        group_id: groupId,
        request_type: type,
        justification: justification.trim(),
      });
      navigate(`/requests/${created.id}`, { state: { flash: `Request #${created.id} submitted.` } });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit the request");
      setBusy(false);
    }
  }

  return (
    <Card title="New access request">
      <form className="grid gap-4 md:grid-cols-2" onSubmit={submit} aria-label="New access request">
        {forOthers ? (
          <ManagerPicker
            label="For identity (leave as yourself or pick a report)"
            value={employeeId}
            initialName={user?.employee_id ? user.full_name : null}
            onChange={setEmployeeId}
          />
        ) : (
          <p className="text-sm text-slate-600">
            Requesting for <strong>yourself</strong>.
          </p>
        )}
        <label className="text-sm">
          <span className="font-medium text-slate-700">Request type</span>
          <select className="input mt-1" value={type} onChange={(e) => setType(e.target.value as "grant" | "revoke")}>
            <option value="grant">Grant access</option>
            <option value="revoke">Remove access</option>
          </select>
        </label>
        <label className="text-sm md:col-span-2">
          <span className="font-medium text-slate-700">Access group</span>
          <select
            className="input mt-1"
            value={groupId}
            onChange={(e) => setGroupId(e.target.value ? Number(e.target.value) : "")}
            required
          >
            <option value="">Choose an application group…</option>
            {groups.data?.map((g) => (
              <option key={g.group_id} value={g.group_id}>
                {g.application} — {g.group_name} ({g.risk_level})
              </option>
            ))}
          </select>
        </label>
        {privileged && type === "grant" && (
          <p role="note" className="rounded-md bg-amber-50 p-3 text-sm text-amber-800 md:col-span-2">
            Privileged access: needs manager approval and then a separate IAM approval.
          </p>
        )}
        <label className="text-sm md:col-span-2">
          <span className="font-medium text-slate-700">Business justification</span>
          <textarea
            className="input mt-1"
            rows={3}
            minLength={10}
            required
            value={justification}
            onChange={(e) => setJustification(e.target.value)}
          />
        </label>
        {error && (
          <div className="md:col-span-2">
            <ErrorBanner message={error} />
          </div>
        )}
        <div className="flex gap-2 md:col-span-2">
          <button className="btn-primary" disabled={busy || !groupId || justification.trim().length < 10}>
            Submit request
          </button>
          <button type="button" className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </Card>
  );
}

function RolesTab() {
  const { data, error, loading } = useApi(() => api.roles(), []);
  if (loading) return <Loading />;
  if (error) return <ErrorBanner message={error} />;
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {data?.map((r) => (
        <div key={r.id} className="rounded-md border border-slate-200 p-4">
          <h3 className="font-semibold text-slate-900">{r.name}</h3>
          {r.description && <p className="text-sm text-slate-600">{r.description}</p>}
          <p className="mt-2 text-xs text-slate-500">
            Departments: {r.departments.length ? r.departments.join(", ") : "assigned individually"}
          </p>
          <ul className="mt-2 space-y-1 text-sm">
            {r.groups.map((g) => (
              <li key={g.group_id} className="flex items-center justify-between gap-2">
                <span>
                  {g.application} — {g.group_name}
                </span>
                <Badge value={g.risk_level} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function ExcessTab() {
  const [highOnly, setHighOnly] = useState(false);
  const { data, error, loading } = useApi(() => api.excessiveAccess(highOnly), [highOnly]);
  const people = useMemo(() => new Set(data?.map((r) => r.employee_id)).size, [data]);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-600">
          Memberships not explained by a role or a fulfilled request, and any access still held by
          inactive identities.
        </p>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={highOnly} onChange={(e) => setHighOnly(e.target.checked)} />
          High risk only
        </label>
      </div>
      {loading && !data ? (
        <Loading />
      ) : error ? (
        <ErrorBanner message={error} />
      ) : !data?.length ? (
        <EmptyState message="No excessive access found." />
      ) : (
        <>
          <p className="text-sm font-medium text-slate-700">
            {data.length} memberships across {people} identities
          </p>
          <table className="min-w-full divide-y divide-slate-200">
            <thead>
              <tr>
                <th scope="col" className="th">Identity</th>
                <th scope="col" className="th">Department</th>
                <th scope="col" className="th">Access</th>
                <th scope="col" className="th">Risk</th>
                <th scope="col" className="th">Why flagged</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.map((r) => (
                <tr key={`${r.employee_id}-${r.group_id}`}>
                  <td className="td">
                    <Link className="text-sky-700 hover:underline" to={`/identities/${r.employee_id}`}>
                      {r.employee_name}
                    </Link>
                    <div className="text-xs text-slate-500">
                      {r.employee_number} · <Badge value={r.employment_status} />
                    </div>
                  </td>
                  <td className="td">{r.department ?? "—"}</td>
                  <td className="td">
                    {r.group_name}
                    <div className="text-xs text-slate-500">{r.application}</div>
                  </td>
                  <td className="td">
                    <Badge value={r.risk_level} />
                  </td>
                  <td className="td text-sm">{r.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}

export function AccessRequestListPage() {
  const { can } = useAuth();
  const tabs: Tab[] = [
    "mine",
    ...(can("request:approve") ? (["approvals"] as Tab[]) : []),
    ...(can("request:fulfil") ? (["all"] as Tab[]) : []),
    "roles",
    ...(can("employee:read_all") ? (["excess"] as Tab[]) : []),
  ];
  const [tab, setTab] = useUrlState<Tab>("tab", can("request:approve") ? "approvals" : "mine", tabs);
  const [status, setStatus] = useUrlState<string>("status", "");
  const [openNew, clearNew] = useOpenNewFromUrl();
  const [creatingState, setCreatingState] = useState(false);
  const creating = creatingState || openNew;
  const setCreating = (value: boolean) => {
    setCreatingState(value);
    if (!value) clearNew();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={can("request:approve") ? "Access requests" : "My access requests"}
        description="Request, approve and provision application access. Approval and provisioning are separate steps."
        actions={
          !creating && (
            <button className="btn-primary" onClick={() => setCreating(true)}>
              <Plus className="h-4 w-4" /> New request
            </button>
          )
        }
      />
      {creating && <NewRequestForm onClose={() => setCreating(false)} />}
      <Card>
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3 border-b border-slate-200">
          <Tabs
            label="Access request views"
            idPrefix="requests"
            value={tab}
            onChange={setTab}
            tabs={tabs.map((t) => ({ id: t, label: TAB_LABELS[t] }))}
          />
          {(tab === "mine" || tab === "all") && (
            <label className="mb-2 text-sm">
              <span className="sr-only">Status</span>
              <select className="input" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
                <option value="">All statuses</option>
                {["pending", "approved", "fulfilled", "rejected", "cancelled", "provisioning_failed", "policy_blocked"].map(
                  (s) => (
                    <option key={s} value={s}>
                      {s.replace(/_/g, " ")}
                    </option>
                  ),
                )}
              </select>
            </label>
          )}
        </div>
        <TabPanel idPrefix="requests" value={tab}>
          {(tab === "mine" || tab === "approvals" || tab === "all") && (
            <RequestTable key={tab} scope={tab} status={tab === "approvals" ? "" : status} />
          )}
          {tab === "roles" && <RolesTab />}
          {tab === "excess" && <ExcessTab />}
        </TabPanel>
      </Card>
    </div>
  );
}

import { FormEvent, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { KeyRound, Lock, Power, PowerOff, Unlock, UserMinus } from "lucide-react";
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
import { AccountState, formatDate, SimulatorBanner } from "./common";
import { formatDateTime } from "../../lib/format";

type Action = "enable" | "disable" | "lock" | "unlock" | "reset";

const ACTION_TEXT: Record<Action, { title: string; message: string; label: string; danger?: boolean }> = {
  enable: { title: "Enable account?", message: "The simulated directory account will be enabled.", label: "Enable" },
  disable: {
    title: "Disable account?",
    message: "The user will not be able to sign in. Lock state and group memberships are unchanged.",
    label: "Disable",
    danger: true,
  },
  lock: {
    title: "Lock account?",
    message: "Simulates a lockout (for example to reproduce a ticket). The account stays enabled.",
    label: "Lock",
    danger: true,
  },
  unlock: { title: "Unlock account?", message: "Clears the lockout. This does not enable a disabled account.", label: "Unlock" },
  reset: {
    title: "Reset password (simulated)?",
    message: "Records a reset and forces a change at next logon. No password is generated or shown.",
    label: "Reset password",
  },
};

const DONE: Record<Exclude<Action, "reset">, string> = {
  enable: "Account enabled.",
  disable: "Account disabled.",
  lock: "Account locked (simulated lockout).",
  unlock: "Account unlocked.",
};

function AddGroupForm({ userId, onDone }: { userId: number; onDone: (msg: string) => void }) {
  const groups = useApi(() => api.directoryGroups(), []);
  const [groupId, setGroupId] = useState("");
  const [requestId, setRequestId] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const selected = groups.data?.find((g) => g.id === Number(groupId));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.directoryAddGroup(userId, {
        group_id: Number(groupId),
        reason: reason.trim(),
        ...(selected?.privileged && requestId ? { access_request_id: Number(requestId) } : {}),
      });
      setGroupId("");
      setRequestId("");
      setReason("");
      onDone(`Added to ${selected?.name}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add membership");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-3 border-t border-slate-100 pt-4 md:grid-cols-[1fr_1fr_auto]" aria-label="Add group membership">
      <label className="text-sm">
        <span className="font-medium text-slate-700">Group</span>
        <select className="input mt-1" value={groupId} onChange={(e) => setGroupId(e.target.value)} required>
          <option value="">Select a group…</option>
          {groups.data?.map((g) => (
            <option key={g.id} value={g.id}>
              {g.name}{g.privileged ? " (privileged)" : ""}
            </option>
          ))}
        </select>
      </label>
      <label className="text-sm">
        <span className="font-medium text-slate-700">Reason</span>
        <input className="input mt-1" value={reason} onChange={(e) => setReason(e.target.value)} minLength={3} required />
      </label>
      <div className="flex items-end">
        <button className="btn-primary" disabled={busy || !groupId || reason.trim().length < 3 || (selected?.privileged && !requestId)}>
          Add
        </button>
      </div>
      {selected?.privileged && (
        <label className="text-sm md:col-span-3">
          <span className="font-medium text-slate-700">Approved access request ID (required for privileged groups)</span>
          <input
            className="input mt-1 max-w-xs"
            inputMode="numeric"
            value={requestId}
            onChange={(e) => setRequestId(e.target.value.replace(/\D/g, ""))}
          />
        </label>
      )}
      {error && <div className="md:col-span-3"><ErrorBanner message={error} /></div>}
    </form>
  );
}

const ADDED_ACTIONS = new Set(["group_member_added", "access_provisioned"]);

/** Directory edits carry a reason; automated changes say where they came from. */
function historyNote(details: Record<string, unknown>): string {
  if (details.reason) return String(details.reason);
  const [kind, id] = String(details.reference ?? "").split(":");
  if (kind === "access_request") return `via access request #${id}`;
  if (kind === "workflow") return `via ${String(details.source ?? "").replace("_", " ")} #${id}`;
  return details.source ? `via ${String(details.source).replace("_", " ")}` : "";
}

export function DirectoryUserPage() {
  const id = Number(useParams().id);
  const { can } = useAuth();
  const user = useApi(() => api.directoryUser(id), [id]);
  const memberships = useApi(() => api.employeeAccess(id), [id]);
  const history = useApi(() => api.directoryGroupHistory(id), [id]);
  const [action, setAction] = useState<Action | null>(null);
  const [override, setOverride] = useState(false);
  const [removing, setRemoving] = useState<{ id: number; name: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const refresh = (msg: string) => {
    setMessage(msg);
    user.reload();
    memberships.reload();
    history.reload();
  };

  if (user.loading && !user.data) return <Loading />;
  if (user.error) return <ErrorBanner message={user.error} />;
  const u = user.data!;
  const identityInactive = !["active", "on_leave"].includes(u.employment_status);
  const active = memberships.data?.filter((m) => m.status === "active") ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title={u.ad_username}
        description={`${u.name} · ${u.job_title} · ${u.department_name}`}
        actions={
          <Link to={`/identities/${u.id}`} className="btn-secondary">
            Identity profile
          </Link>
        }
      />
      <SimulatorBanner />
      {message && <SuccessBanner message={message} />}
      <Card title="Account">
        <dl className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
          <div><dt className="text-xs text-slate-500">State</dt><dd><AccountState user={u} /></dd></div>
          <div><dt className="text-xs text-slate-500">Identity status</dt><dd><Badge value={u.employment_status} /></dd></div>
          <div><dt className="text-xs text-slate-500">Distinguished name</dt><dd className="break-all font-mono text-xs">{u.ou_distinguished_name ? `CN=${u.name},${u.ou_distinguished_name}` : "—"}</dd></div>
          <div><dt className="text-xs text-slate-500">Last logon</dt><dd>{formatDate(u.ad_last_logon_at)}</dd></div>
          <div><dt className="text-xs text-slate-500">Password last set</dt><dd>{formatDate(u.ad_password_last_set, "—")}</dd></div>
          <div><dt className="text-xs text-slate-500">Must change password</dt><dd>{u.ad_must_change_password ? "Yes" : "No"}</dd></div>
        </dl>
        <div className="mt-5 flex flex-wrap gap-2">
          {u.ad_account_enabled ? (
            <button className="btn-danger" onClick={() => setAction("disable")}><PowerOff className="h-4 w-4" /> Disable</button>
          ) : (
            <button className="btn-primary" onClick={() => setAction("enable")}><Power className="h-4 w-4" /> Enable</button>
          )}
          {u.ad_account_locked ? (
            <button className="btn-secondary" onClick={() => setAction("unlock")}><Unlock className="h-4 w-4" /> Unlock</button>
          ) : (
            <button className="btn-secondary" onClick={() => setAction("lock")}><Lock className="h-4 w-4" /> Simulate lockout</button>
          )}
          <button className="btn-secondary" onClick={() => setAction("reset")} disabled={!u.ad_account_enabled}>
            <KeyRound className="h-4 w-4" /> Reset password
          </button>
        </div>
        {!u.ad_account_enabled && identityInactive && (
          <p className="mt-3 text-sm text-amber-800">
            This identity is {u.employment_status.replace("_", " ")}. Enabling requires reactivating the identity
            first{can("user:admin") ? ", or an audited administrator override." : "."}
          </p>
        )}
      </Card>

      <Card title="Group memberships">
        {memberships.loading && !memberships.data && <Loading />}
        {memberships.error && <ErrorBanner message={memberships.error} />}
        {memberships.data && active.length === 0 && <EmptyState message="No active group memberships." />}
        {active.length > 0 && (
          <table className="min-w-full divide-y divide-slate-200">
            <thead>
              <tr>
                <th scope="col" className="th">Group</th>
                <th scope="col" className="th">Application</th>
                <th scope="col" className="th">Risk</th>
                <th scope="col" className="th">Since</th>
                <th scope="col" className="th"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {active.map((m) => (
                <tr key={m.membership_id}>
                  <td className="td">{m.group_name}</td>
                  <td className="td">{m.application_name}</td>
                  <td className="td"><Badge value={m.risk_level} /></td>
                  <td className="td">{formatDate(m.assigned_at)}</td>
                  <td className="td text-right">
                    <button className="btn-secondary" onClick={() => setRemoving({ id: m.group_id, name: m.group_name })} aria-label={`Remove from ${m.group_name}`}>
                      <UserMinus className="h-4 w-4" /> Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div className="mt-4">
          <AddGroupForm userId={id} onDone={refresh} />
        </div>
      </Card>

      <Card title="Membership history">
        {history.data?.length === 0 && <EmptyState message="No membership changes recorded." />}
        <ol className="space-y-2 text-sm">
          {history.data?.map((h) => (
            <li key={h.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2">
              <span>
                <Badge value={ADDED_ACTIONS.has(h.action) ? "added" : "removed"} />{" "}
                {String(h.details.group_name ?? "")} — <span className="text-slate-600">{historyNote(h.details)}</span>
              </span>
              <time className="text-xs text-slate-500">{formatDateTime(h.created_at)}</time>
            </li>
          ))}
        </ol>
      </Card>

      {action && (
        <ConfirmDialog
          title={ACTION_TEXT[action].title}
          message={ACTION_TEXT[action].message}
          confirmLabel={ACTION_TEXT[action].label}
          danger={ACTION_TEXT[action].danger}
          requireReason
          extra={
            action === "enable" && identityInactive && can("user:admin") ? (
              <label className="flex items-center gap-2 rounded-md bg-amber-50 p-2 text-sm text-amber-900">
                <input type="checkbox" checked={override} onChange={(e) => setOverride(e.target.checked)} />
                Administrator override: enable although the identity is {u.employment_status}
              </label>
            ) : undefined
          }
          onCancel={() => {
            setAction(null);
            setOverride(false);
          }}
          onConfirm={async (reason) => {
            if (action === "reset") {
              const r = await api.directoryResetPassword(id, reason);
              refresh(r.message);
            } else {
              await api.directoryAction(id, action, reason, action === "enable" && override);
              refresh(DONE[action]);
            }
            setAction(null);
            setOverride(false);
          }}
        />
      )}
      {removing && (
        <ConfirmDialog
          title="Remove group membership?"
          message={`${u.name} will be removed from ${removing.name}. The change is kept in the membership history.`}
          confirmLabel="Remove"
          danger
          requireReason
          onCancel={() => setRemoving(null)}
          onConfirm={async (reason) => {
            await api.directoryRemoveGroup(id, removing.id, reason);
            setRemoving(null);
            refresh(`Removed from ${removing.name}.`);
          }}
        />
      )}
    </div>
  );
}

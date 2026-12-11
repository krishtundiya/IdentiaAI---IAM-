import { useState } from "react";
import { Link } from "react-router-dom";
import { KeyRound, Power, UserCog } from "lucide-react";
import { api } from "../../api/client";
import type { User } from "../../api/types";
import { useApi } from "../../api/useApi";
import { useAuth } from "../../auth/AuthContext";
import { Modal } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { Badge, Card, ConfirmDialog, EmptyState, ErrorBanner, Loading, PageHeader, Pagination } from "../../components/ui";

const PAGE = 25;
const ROLES = ["System Administrator", "IAM Analyst", "Manager", "Employee"] as const;
// Manager and Employee accounts act for a workforce identity; operator accounts do not.
const IDENTITY_ROLES: readonly string[] = ["Manager", "Employee"];

type Action = { kind: "status" | "role" | "reset"; user: User };

/** Who can sign in to IDENTIA AI (application accounts, not the workforce), and their administration. */
export function AdministrationPage() {
  const { user: me } = useAuth();
  const { notify } = useToast();
  const [offset, setOffset] = useState(0);
  const { data, error, loading, reload } = useApi(() => api.adminUsers(PAGE, offset), [offset]);
  const [action, setAction] = useState<Action | null>(null);
  const [temporary, setTemporary] = useState<{ user: User; password: string } | null>(null);

  const done = (message: string) => {
    setAction(null);
    notify(message);
    reload();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Administration"
        description="Application accounts that can sign in to IDENTIA AI. Accounts linked to a workforce identity stop working when that identity is deactivated, terminated or its directory account is disabled."
      />
      <Card title="Application users">
        {loading && !data ? (
          <Loading />
        ) : error ? (
          <ErrorBanner message={error} onRetry={reload} />
        ) : !data?.items.length ? (
          <EmptyState message="No application users." />
        ) : (
          <>
            <div className="overflow-x-auto" tabIndex={0}>
              <table className="min-w-full divide-y divide-slate-200" aria-label="Application users">
                <thead>
                  <tr>
                    <th scope="col" className="th">Name</th>
                    <th scope="col" className="th">Email</th>
                    <th scope="col" className="th">Role</th>
                    <th scope="col" className="th">Linked identity</th>
                    <th scope="col" className="th">Status</th>
                    <th scope="col" className="th">
                      <span className="sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.items.map((u) => (
                    <tr key={u.id}>
                      <td className="td font-medium">{u.full_name}</td>
                      <td className="td text-sm">{u.email}</td>
                      <td className="td text-sm">{u.role}</td>
                      <td className="td text-sm">
                        {u.employee_id ? (
                          <Link className="text-sky-700 hover:underline" to={`/identities/${u.employee_id}`}>
                            Identity #{u.employee_id}
                          </Link>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="td">
                        <Badge value={u.is_active ? "active" : "disabled"} />
                      </td>
                      <td className="td">
                        {u.id === me?.id ? (
                          <span className="text-xs text-slate-600">You</span>
                        ) : (
                          <div className="flex gap-1 whitespace-nowrap" role="group" aria-label={`Actions for ${u.full_name}`}>
                            <button className="btn-secondary px-2 py-1 text-xs" onClick={() => setAction({ kind: "status", user: u })}>
                              <Power className="h-3.5 w-3.5" aria-hidden /> {u.is_active ? "Disable" : "Enable"}
                            </button>
                            <button className="btn-secondary px-2 py-1 text-xs" onClick={() => setAction({ kind: "role", user: u })}>
                              <UserCog className="h-3.5 w-3.5" aria-hidden /> Change role
                            </button>
                            <button className="btn-secondary px-2 py-1 text-xs" onClick={() => setAction({ kind: "reset", user: u })}>
                              <KeyRound className="h-3.5 w-3.5" aria-hidden /> Reset password
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination total={data.total} limit={PAGE} offset={offset} onChange={setOffset} />
          </>
        )}
      </Card>
      <p className="text-xs text-slate-600">
        Every change needs a reason and is written to the audit log. You cannot change your own account here, and at least
        one active System Administrator must remain. Demo accounts are development-only and documented in docs/security.md;
        resetting one replaces its demo password.
      </p>

      {action?.kind === "status" && (
        <ConfirmDialog
          title={action.user.is_active ? `Disable ${action.user.full_name}?` : `Enable ${action.user.full_name}?`}
          message={
            action.user.is_active
              ? "The account is signed out everywhere and cannot sign in until it is enabled again. The workforce identity is not changed."
              : "The account can sign in again, provided its linked identity and directory account are active."
          }
          confirmLabel={action.user.is_active ? "Disable account" : "Enable account"}
          danger={action.user.is_active}
          requireReason
          onConfirm={async (reason) => {
            await api.updateAppUser(action.user.id, { is_active: !action.user.is_active, reason });
            done(`${action.user.full_name} ${action.user.is_active ? "disabled" : "enabled"}.`);
          }}
          onCancel={() => setAction(null)}
        />
      )}
      {action?.kind === "role" && (
        <RoleDialog
          user={action.user}
          onCancel={() => setAction(null)}
          onSaved={(updated) => done(`${updated.full_name} is now ${updated.role}.`)}
        />
      )}
      {action?.kind === "reset" && (
        <ConfirmDialog
          title={`Reset the password for ${action.user.full_name}?`}
          message="A random temporary password replaces the current one and is shown to you once. The account's sessions end. Give the password to the person through a verified channel."
          confirmLabel="Reset password"
          danger
          requireReason
          onConfirm={async (reason) => {
            const out = await api.resetAppUserPassword(action.user.id, reason);
            setAction(null);
            setTemporary({ user: action.user, password: out.temporary_password });
            reload();
          }}
          onCancel={() => setAction(null)}
        />
      )}
      {temporary && <TemporaryPassword {...temporary} onClose={() => setTemporary(null)} />}
    </div>
  );
}

function RoleDialog({ user, onCancel, onSaved }: { user: User; onCancel: () => void; onSaved: (u: User) => void }) {
  const [role, setRole] = useState<string>(user.role);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const allowed = ROLES.filter((r) => user.employee_id || !IDENTITY_ROLES.includes(r));
  const valid = role !== user.role && reason.trim().length >= 3;

  async function save() {
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.updateAppUser(user.id, { role, reason: reason.trim() }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Role change failed");
      setBusy(false);
    }
  }

  return (
    <Modal
      title={`Change role for ${user.full_name}`}
      description="The new role's permissions apply from the person's next action. Access to target systems is not changed."
      onClose={() => !busy && onCancel()}
      footer={
        <>
          <button className="btn-secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <button className="btn-primary" onClick={save} disabled={!valid || busy}>
            {busy ? "Saving..." : "Change role"}
          </button>
        </>
      }
    >
      <div className="mt-4 space-y-3 text-sm">
        <label className="block">
          <span className="font-medium text-slate-700">Role</span>
          <select className="input mt-1" value={role} onChange={(e) => setRole(e.target.value)}>
            {allowed.map((r) => (
              <option key={r} value={r}>
                {r}
                {r === user.role ? " (current)" : ""}
              </option>
            ))}
          </select>
        </label>
        {!user.employee_id && (
          <p className="text-xs text-slate-600">Manager and Employee need a linked workforce identity, so they are not offered here.</p>
        )}
        <label className="block">
          <span className="font-medium text-slate-700">Reason (required)</span>
          <textarea className="input mt-1" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
        {error && (
          <p role="alert" className="rounded-md bg-rose-50 px-3 py-2 text-rose-800">
            {error}
          </p>
        )}
      </div>
    </Modal>
  );
}

function TemporaryPassword({ user, password, onClose }: { user: User; password: string; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <Modal
      title="Temporary password"
      description={`For ${user.full_name} (${user.email}). It is shown only now and is not stored in readable form.`}
      onClose={onClose}
      footer={
        <button className="btn-primary" onClick={onClose}>
          Done
        </button>
      }
    >
      <div className="mt-4 flex items-center gap-2">
        <code className="flex-1 select-all rounded-md bg-slate-100 px-3 py-2 font-mono text-sm text-slate-900" aria-label="Temporary password">
          {password}
        </code>
        <button
          className="btn-secondary"
          onClick={() =>
            navigator.clipboard?.writeText(password).then(
              () => setCopied(true),
              () => setCopied(false),
            )
          }
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <p className="mt-3 text-xs text-slate-600">Ask the person to change it from the account menu after signing in.</p>
    </Modal>
  );
}

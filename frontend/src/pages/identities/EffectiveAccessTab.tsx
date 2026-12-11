import { useState } from "react";
import { Plus, X } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import { useAuth } from "../../auth/AuthContext";
import { Badge, ConfirmDialog, EmptyState, ErrorBanner, Loading } from "../../components/ui";

const BASIS_TEXT = {
  role: "Role",
  approved_request: "Approved request",
  unexplained: "Unexplained",
} as const;

/** Expected access (roles) vs actual access, with the basis for each membership. */
export function EffectiveAccessTab({ id }: { id: number }) {
  const { can } = useAuth();
  const { data, error, loading, reload } = useApi(() => api.effectiveAccess(id), [id]);
  const roles = useApi(() => (can("employee:write") ? api.roles() : Promise.resolve([])), []);
  const [roleId, setRoleId] = useState<number | "">("");
  const [pending, setPending] = useState<{ kind: "assign" | "remove"; roleId: number; name: string } | null>(null);

  if (loading && !data) return <Loading />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data) return null;
  const assignable = (roles.data ?? []).filter(
    (r) => !data.department_roles.includes(r.name) && !data.assigned_roles.some((a) => a.role_id === r.id),
  );

  return (
    <div className="space-y-5 text-sm">
      <div className="grid gap-3 md:grid-cols-3">
        <div className="rounded-md bg-slate-50 p-3">
          <p className="text-xs text-slate-500">Department roles ({data.department ?? "none"})</p>
          <p className="font-medium">{data.department_roles.join(", ") || "—"}</p>
        </div>
        <div className="rounded-md bg-slate-50 p-3">
          <p className="text-xs text-slate-500">Assigned roles</p>
          <ul className="font-medium">
            {data.assigned_roles.length
              ? data.assigned_roles.map((r) => (
                  <li key={r.role_id} className="flex items-center gap-1">
                    {r.name}
                    {can("employee:write") && (
                      <button
                        className="text-slate-400 hover:text-rose-600"
                        aria-label={`Remove role ${r.name}`}
                        onClick={() => setPending({ kind: "remove", roleId: r.role_id, name: r.name })}
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </li>
                ))
              : "—"}
          </ul>
          {can("employee:write") && assignable.length > 0 && (
            <div className="mt-2 flex gap-1">
              <select
                className="input py-1 text-xs"
                aria-label="Role to assign"
                value={roleId}
                onChange={(e) => setRoleId(e.target.value ? Number(e.target.value) : "")}
              >
                <option value="">Assign a role…</option>
                {assignable.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
              <button
                className="btn-secondary px-2 py-1"
                disabled={!roleId}
                aria-label="Assign role"
                onClick={() => {
                  const r = assignable.find((x) => x.id === roleId);
                  if (r) setPending({ kind: "assign", roleId: r.id, name: r.name });
                }}
              >
                <Plus className="h-4 w-4" />
              </button>
            </div>
          )}
        </div>
        <div className="rounded-md bg-slate-50 p-3">
          <p className="text-xs text-slate-500">Findings</p>
          <p className="font-medium">
            {data.missing.length} missing · {data.excess.length} excess · {data.sod_conflicts.length} SoD conflicts
          </p>
        </div>
      </div>

      {data.sod_conflicts.length > 0 && (
        <div role="alert" className="rounded-md bg-rose-50 p-3 text-rose-800">
          <p className="font-semibold">Segregation-of-duties conflicts</p>
          <ul className="list-disc pl-5">
            {data.sod_conflicts.map((c) => (
              <li key={c.rule}>
                {c.rule} ({c.severity}): {c.entitlements.join(" + ")}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <h3 className="mb-2 font-semibold text-slate-700">Actual access</h3>
        {data.actual.length ? (
          <table className="min-w-full divide-y divide-slate-200">
            <thead>
              <tr>
                <th scope="col" className="th">Application</th>
                <th scope="col" className="th">Group</th>
                <th scope="col" className="th">Risk</th>
                <th scope="col" className="th">Basis</th>
                <th scope="col" className="th">Entitlements</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.actual.map((g) => (
                <tr key={g.group_id} className={g.basis === "unexplained" ? "bg-rose-50/50" : undefined}>
                  <td className="td">{g.application}</td>
                  <td className="td">{g.group_name}</td>
                  <td className="td">
                    <Badge value={g.risk_level} />
                  </td>
                  <td className="td">
                    {BASIS_TEXT[g.basis]}
                    {g.roles.length > 0 && <div className="text-xs text-slate-500">{g.roles.join(", ")}</div>}
                  </td>
                  <td className="td text-xs text-slate-600">{g.entitlements.join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <EmptyState message="No active access." />
        )}
      </div>

      {data.missing.length > 0 && (
        <div>
          <h3 className="mb-2 font-semibold text-slate-700">Expected by role but not held</h3>
          <ul className="list-disc pl-5">
            {data.missing.map((g) => (
              <li key={g.group_id}>
                {g.application} — {g.group_name} <span className="text-slate-500">({g.roles.join(", ")})</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {pending && (
        <ConfirmDialog
          title={pending.kind === "assign" ? `Assign role ${pending.name}?` : `Remove role ${pending.name}?`}
          message={
            pending.kind === "assign"
              ? "This changes what access is expected. It does not grant access by itself; missing access is requested separately."
              : "Access granted only through this role will show as excess until it is removed."
          }
          confirmLabel={pending.kind === "assign" ? "Assign" : "Remove"}
          danger={pending.kind === "remove"}
          requireReason
          onConfirm={async (reason) => {
            if (pending.kind === "assign") await api.assignRole(id, pending.roleId, reason);
            else await api.removeRole(id, pending.roleId, reason);
            setPending(null);
            setRoleId("");
            reload();
          }}
          onCancel={() => setPending(null)}
        />
      )}
    </div>
  );
}

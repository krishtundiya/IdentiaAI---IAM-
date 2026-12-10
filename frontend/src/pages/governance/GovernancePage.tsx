import { FormEvent, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { CampaignInput, ReviewItem, SodConflict, SodRule } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Card, ConfirmDialog, EmptyState, ErrorBanner, Loading, PageHeader } from "../../components/ui";
import { ProgressBar, ReviewItemsTable } from "./ReviewItems";

type Tab = "reviews" | "campaigns" | "conflicts" | "rules";
const TAB_LABELS: Record<Tab, string> = {
  reviews: "My reviews",
  campaigns: "Campaigns",
  conflicts: "SoD conflicts",
  rules: "SoD rules",
};

function Field({ label, children, wide = false }: { label: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <label className={`text-sm ${wide ? "md:col-span-2" : ""}`}>
      <span className="font-medium text-slate-700">{label}</span>
      <div className="mt-1">{children}</div>
    </label>
  );
}

// --- My reviews ---------------------------------------------------------------------------

function MyReviews() {
  const { data, error, loading, reload } = useApi(() => api.myReviewItems(), []);
  const [message, setMessage] = useState<string | null>(null);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data?.length) return <EmptyState message="Nothing is waiting for your review." />;
  return (
    <div className="space-y-3">
      {message && <p className="text-sm text-emerald-700" role="status">{message}</p>}
      <p className="text-sm text-slate-600">
        {data.length} item{data.length === 1 ? "" : "s"} waiting for your decision. You never review your own access.
      </p>
      <ReviewItemsTable
        items={data}
        extraColumn={{
          header: "Campaign",
          cell: (i) => (
            <>
              <Link className="text-sky-700 hover:underline" to={`/governance/campaigns/${i.campaign_id}`}>
                {i.campaign_name}
              </Link>
              <div className="text-xs text-slate-500">due {i.due_date}</div>
            </>
          ),
        }}
        onDecided={(i: ReviewItem) => {
          setMessage(`Recorded "${i.decision}" for ${i.employee_name} — ${i.group_name}.`);
          reload();
        }}
      />
    </div>
  );
}

// --- Campaigns ------------------------------------------------------------------------------

function NewCampaignForm({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const departments = useApi(() => api.departments(), []);
  const groups = useApi(() => api.requestableGroups(), []);
  const reviewers = useApi(() => api.reviewers(), []);
  const applications = useMemo(() => {
    const seen = new Map<number, string>();
    groups.data?.forEach((g) => seen.set(g.application_id, g.application));
    return Array.from(seen, ([id, name]) => ({ id, name }));
  }, [groups.data]);
  const [form, setForm] = useState<CampaignInput>({
    name: "",
    due_date: "",
    scope_type: "privileged",
    reviewer_strategy: "manager",
    fallback_reviewer_user_id: 0,
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<CampaignInput>) => setForm((f) => ({ ...f, ...patch }));
  const needsScopeId = form.scope_type === "department" || form.scope_type === "application";

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const c = await api.createCampaign({ ...form, scope_id: needsScopeId ? form.scope_id : undefined });
      navigate(`/governance/campaigns/${c.id}`, { state: { flash: `Campaign created with ${c.total} review items.` } });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the campaign");
      setBusy(false);
    }
  }

  return (
    <Card title="New certification campaign">
      <form className="grid gap-4 md:grid-cols-2" onSubmit={submit} aria-label="New certification campaign">
        <Field label="Name" wide>
          <input className="input" required minLength={3} value={form.name} onChange={(e) => set({ name: e.target.value })} />
        </Field>
        <Field label="Scope">
          <select
            className="input"
            value={form.scope_type}
            onChange={(e) => set({ scope_type: e.target.value as CampaignInput["scope_type"], scope_id: undefined })}
          >
            <option value="privileged">Privileged (high/critical) access</option>
            <option value="department">One department</option>
            <option value="application">One application</option>
            <option value="all">All active access</option>
          </select>
        </Field>
        {needsScopeId ? (
          <Field label={form.scope_type === "department" ? "Department" : "Application"}>
            <select
              className="input"
              required
              value={form.scope_id ?? ""}
              onChange={(e) => set({ scope_id: e.target.value ? Number(e.target.value) : undefined })}
            >
              <option value="">Choose…</option>
              {(form.scope_type === "department" ? departments.data ?? [] : applications).map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          </Field>
        ) : (
          <div />
        )}
        <Field label="Reviewers">
          <select
            className="input"
            value={form.reviewer_strategy}
            onChange={(e) => set({ reviewer_strategy: e.target.value as "manager" | "fixed" })}
          >
            <option value="manager">Each person's line manager</option>
            <option value="fixed">One reviewer for everything</option>
          </select>
        </Field>
        <Field label={form.reviewer_strategy === "manager" ? "Fallback reviewer (no manager login)" : "Reviewer"}>
          <select
            className="input"
            required
            value={form.fallback_reviewer_user_id || ""}
            onChange={(e) => set({ fallback_reviewer_user_id: Number(e.target.value) })}
          >
            <option value="">Choose…</option>
            {reviewers.data?.map((r) => (
              <option key={r.id} value={r.id}>
                {r.full_name} ({r.role})
              </option>
            ))}
          </select>
        </Field>
        <Field label="Start date">
          <input className="input" type="date" value={form.start_date ?? ""} onChange={(e) => set({ start_date: e.target.value || undefined })} />
        </Field>
        <Field label="Due date">
          <input className="input" type="date" required value={form.due_date} onChange={(e) => set({ due_date: e.target.value })} />
        </Field>
        <Field label="Description" wide>
          <textarea className="input" rows={2} value={form.description ?? ""} onChange={(e) => set({ description: e.target.value })} />
        </Field>
        {error && (
          <div className="md:col-span-2">
            <ErrorBanner message={error} />
          </div>
        )}
        <div className="flex gap-2 md:col-span-2">
          <button className="btn-primary" disabled={busy}>
            Create campaign
          </button>
          <button type="button" className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </Card>
  );
}

function Campaigns() {
  const { can } = useAuth();
  const { data, error, loading, reload } = useApi(() => api.campaigns(), []);
  const [creating, setCreating] = useState(false);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  return (
    <div className="space-y-4">
      {can("certification:manage") && !creating && (
        <button className="btn-primary" onClick={() => setCreating(true)}>
          <Plus className="h-4 w-4" /> New campaign
        </button>
      )}
      {creating && <NewCampaignForm onClose={() => setCreating(false)} />}
      {!data?.length ? (
        <EmptyState message="No campaigns." />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.map((c) => (
            <Link
              key={c.id}
              to={`/governance/campaigns/${c.id}`}
              className="block rounded-md border border-slate-200 p-4 hover:border-sky-300 hover:bg-sky-50/40"
            >
              <div className="flex items-start justify-between gap-2">
                <h3 className="font-semibold text-slate-900">{c.name}</h3>
                <div className="flex gap-1">
                  <Badge value={c.status} />
                  {c.overdue && <Badge value="overdue" />}
                </div>
              </div>
              <p className="mt-1 text-xs text-slate-500">
                {c.scope_label} · due {c.due_date}
              </p>
              <div className="mt-3">
                <ProgressBar percent={c.percent_complete} label={`${c.name} progress`} />
              </div>
              <p className="mt-2 text-sm text-slate-700">
                {c.completed} of {c.total} decided ({c.percent_complete}%) · {c.pending} pending · {c.investigate} investigating ·{" "}
                {c.revoke} revoked
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

// --- SoD ------------------------------------------------------------------------------------

function ConflictActions({ c, onChanged }: { c: SodConflict; onChanged: () => void }) {
  const { can } = useAuth();
  const [target, setTarget] = useState<"investigating" | "risk_accepted" | "open" | null>(null);
  if (c.status === "resolved") return null;
  const options: { status: "investigating" | "risk_accepted" | "open"; label: string }[] = [];
  if (c.status !== "investigating") options.push({ status: "investigating", label: "Investigate" });
  if (c.status !== "risk_accepted" && can("policy:manage")) options.push({ status: "risk_accepted", label: "Accept risk" });
  if (c.status !== "open") options.push({ status: "open", label: "Reopen" });
  return (
    <div className="flex flex-wrap gap-1">
      {options.map((o) => (
        <button key={o.status} className="btn-secondary px-2 py-1 text-xs" onClick={() => setTarget(o.status)}>
          {o.label}
        </button>
      ))}
      {target && (
        <ConfirmDialog
          title={`${options.find((o) => o.status === target)?.label}: ${c.employee_name}`}
          message={
            target === "risk_accepted"
              ? "Accepting risk means both entitlements stay. Record the compensating control."
              : "Record what is being done and why."
          }
          confirmLabel="Save"
          requireReason
          onConfirm={async (note) => {
            await api.setSodConflictStatus(c.id, target, note);
            setTarget(null);
            onChanged();
          }}
          onCancel={() => setTarget(null)}
        />
      )}
    </div>
  );
}

function Conflicts() {
  const [status, setStatus] = useState("unresolved");
  const { data, error, loading, reload } = useApi(() => api.sodConflicts({ status }), [status]);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="max-w-3xl text-xs text-slate-500">{data?.disclaimer}</p>
        <select className="input w-auto" aria-label="Conflict status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="unresolved">Unresolved</option>
          <option value="open">Open</option>
          <option value="investigating">Investigating</option>
          <option value="risk_accepted">Risk accepted</option>
          <option value="resolved">Resolved</option>
        </select>
      </div>
      {loading && !data ? (
        <Loading />
      ) : error ? (
        <ErrorBanner message={error} onRetry={reload} />
      ) : !data?.items.length ? (
        <EmptyState message="No conflicts with this status." />
      ) : (
        <ul className="space-y-3">
          {data.items.map((c) => (
            <li key={c.id} className="rounded-md border border-slate-200 p-4" aria-label={`Conflict: ${c.rule_name} — ${c.employee_name}`}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="font-semibold text-slate-900">
                    {c.rule_name} <Badge value={c.severity} />
                  </p>
                  <p className="text-sm">
                    <Link className="text-sky-700 hover:underline" to={`/identities/${c.employee_id}`}>
                      {c.employee_name}
                    </Link>{" "}
                    <span className="text-slate-500">
                      {c.employee_number} · {c.department ?? "—"}
                    </span>
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge value={c.status} />
                  <ConflictActions c={c} onChanged={reload} />
                </div>
              </div>
              <p className="mt-2 text-sm text-slate-700">{c.explanation}</p>
              <p className="mt-1 text-sm">
                <span className="font-medium text-slate-700">Recommended remediation: </span>
                {c.remediation}
              </p>
              {c.status_note && c.status !== "resolved" && (
                <p className="mt-1 text-xs text-slate-500">
                  Note{c.updated_by_name ? ` by ${c.updated_by_name}` : ""}: {c.status_note}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function NewRuleForm({ onDone }: { onDone: () => void }) {
  const ents = useApi(() => api.sodEntitlements(), []);
  const [name, setName] = useState("");
  const [a, setA] = useState<number | "">("");
  const [b, setB] = useState<number | "">("");
  const [severity, setSeverity] = useState<SodRule["severity"]>("high");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const label = (id: number | "") => ents.data?.find((e) => e.id === id);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!a || !b) return;
    setError(null);
    try {
      await api.createSodRule({ name, entitlement_a_id: a, entitlement_b_id: b, severity, description: description || undefined });
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the rule");
    }
  }

  return (
    <form className="grid gap-3 rounded-md border border-slate-200 p-4 md:grid-cols-2" onSubmit={submit} aria-label="New SoD rule">
      <Field label="Rule name" wide>
        <input className="input" required minLength={3} value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      {(
        [
          ["Entitlement A", a, setA],
          ["Entitlement B", b, setB],
        ] as const
      ).map(([text, value, setter]) => (
        <Field key={text} label={text}>
          <select className="input" required value={value} onChange={(e) => setter(e.target.value ? Number(e.target.value) : "")}>
            <option value="">Choose…</option>
            {ents.data?.map((en) => (
              <option key={en.id} value={en.id}>
                {en.name} ({en.groups.join(", ") || "no groups"})
              </option>
            ))}
          </select>
        </Field>
      ))}
      <Field label="Severity">
        <select className="input" value={severity} onChange={(e) => setSeverity(e.target.value as SodRule["severity"])}>
          {["low", "medium", "high", "critical"].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Description">
        <input className="input" value={description} onChange={(e) => setDescription(e.target.value)} />
      </Field>
      {a && b && (
        <p className="text-sm text-slate-600 md:col-span-2">
          Flags anyone holding <strong>{label(a)?.name}</strong> and <strong>{label(b)?.name}</strong>.
        </p>
      )}
      {error && (
        <div className="md:col-span-2">
          <ErrorBanner message={error} />
        </div>
      )}
      <div className="md:col-span-2">
        <button className="btn-primary" disabled={!a || !b || a === b}>
          Create rule
        </button>
      </div>
    </form>
  );
}

function Rules() {
  const { can } = useAuth();
  const { data, error, loading, reload } = useApi(() => api.sodRules(), []);
  const [creating, setCreating] = useState(false);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  return (
    <div className="space-y-4">
      <p className="text-xs text-slate-500">
        Rules are demonstrative policies configured in this simulator, not a regulatory compliance determination.
      </p>
      {can("policy:manage") &&
        (creating ? (
          <NewRuleForm
            onDone={() => {
              setCreating(false);
              reload();
            }}
          />
        ) : (
          <button className="btn-primary" onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" /> New rule
          </button>
        ))}
      <table className="min-w-full divide-y divide-slate-200">
        <thead>
          <tr>
            <th className="th">Rule</th>
            <th className="th">Entitlement pair</th>
            <th className="th">Severity</th>
            <th className="th">Open conflicts</th>
            <th className="th">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {data?.map((r) => (
            <tr key={r.id}>
              <td className="td">
                <span className="font-medium">{r.name}</span>
                {r.description && <div className="text-xs text-slate-500">{r.description}</div>}
              </td>
              <td className="td text-xs">
                {r.entitlement_a}
                <br />+ {r.entitlement_b}
              </td>
              <td className="td">
                <Badge value={r.severity} />
              </td>
              <td className="td">{r.open_conflicts}</td>
              <td className="td">
                {can("policy:manage") ? (
                  <button
                    className="btn-secondary px-2 py-1 text-xs"
                    onClick={async () => {
                      await api.updateSodRule(r.id, { is_active: !r.is_active });
                      reload();
                    }}
                  >
                    {r.is_active ? "Active — deactivate" : "Inactive — activate"}
                  </button>
                ) : (
                  <Badge value={r.is_active ? "active" : "inactive"} />
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function GovernancePage() {
  const { can } = useAuth();
  const staff = can("certification:manage");
  const tabs: Tab[] = staff ? ["reviews", "campaigns", "conflicts", "rules"] : ["reviews", "campaigns"];
  const [tab, setTab] = useState<Tab>("reviews");
  return (
    <div className="space-y-6">
      <PageHeader
        title="Access Governance"
        description="Certify who should keep access, and find segregation-of-duties conflicts in actual group entitlements."
      />
      <Card>
        <div role="tablist" className="mb-4 flex gap-1 border-b border-slate-200">
          {tabs.map((t) => (
            <button
              key={t}
              role="tab"
              aria-selected={tab === t}
              onClick={() => setTab(t)}
              className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
                tab === t ? "border-sky-600 text-sky-700" : "border-transparent text-slate-500 hover:text-slate-700"
              }`}
            >
              {TAB_LABELS[t]}
            </button>
          ))}
        </div>
        {tab === "reviews" && <MyReviews />}
        {tab === "campaigns" && <Campaigns />}
        {tab === "conflicts" && <Conflicts />}
        {tab === "rules" && <Rules />}
      </Card>
    </div>
  );
}

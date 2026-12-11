import { useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { Ban, Download, Rocket } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Card, ConfirmDialog, ErrorBanner, Loading, StatCard, SuccessBanner } from "../../components/ui";
import { formatDate } from "../../lib/format";
import { useUrlState } from "../../lib/useUrlState";
import { ProgressBar, ReviewItemsTable } from "./ReviewItems";

const FILTERS = [
  ["open", "Open"],
  ["all", "All"],
  ["retain", "Retained"],
  ["revoke", "Revoked"],
  ["investigate", "Investigating"],
] as const;

export function CampaignDetailPage() {
  const id = Number(useParams().id);
  const { can } = useAuth();
  const location = useLocation();
  const flash = (location.state as { flash?: string } | null)?.flash;
  const campaign = useApi(() => api.campaign(id), [id]);
  const [filter, setFilter] = useUrlState("items", "open", FILTERS.map(([v]) => v));
  const items = useApi(
    () => api.campaignItems(id, { decision: filter === "all" ? undefined : filter }),
    [id, filter],
  );
  const [message, setMessage] = useState<string | null>(flash ?? null);
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<"cancel" | "remediate" | null>(null);

  if (campaign.loading && !campaign.data) return <Loading />;
  if (campaign.error) return <ErrorBanner message={campaign.error} />;
  const c = campaign.data!;
  const refresh = () => {
    campaign.reload();
    items.reload();
  };

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-start justify-between gap-4" aria-labelledby="campaign-title">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Certification campaign</p>
          <h1 id="campaign-title" className="mt-1 text-2xl font-semibold text-slate-900">
            {c.name}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            {c.scope_label} · {formatDate(c.start_date)} to {formatDate(c.due_date)}
            {c.created_by_name ? ` · created by ${c.created_by_name}` : ""}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <Badge value={c.status} />
            {c.overdue && <Badge value="overdue" />}
          </div>
        </div>
        {c.can_manage && (
          <div className="flex flex-wrap gap-2">
            <button
              className="btn-secondary"
              onClick={() => api.exportCampaign(id).catch((e) => setError(e instanceof Error ? e.message : "Export failed"))}
            >
              <Download className="h-4 w-4" /> Export CSV
            </button>
            {can("request:fulfil") && c.revocations.awaiting_provisioning > 0 && (
              <button className="btn-primary" onClick={() => setConfirm("remediate")}>
                <Rocket className="h-4 w-4" /> Remove revoked access ({c.revocations.awaiting_provisioning})
              </button>
            )}
            {c.status === "active" && (
              <button className="btn-secondary" onClick={() => setConfirm("cancel")}>
                <Ban className="h-4 w-4" /> Cancel campaign
              </button>
            )}
          </div>
        )}
      </section>
      {message && <SuccessBanner message={message} />}
      {error && <ErrorBanner message={error} />}
      <Card>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">Progress</h2>
          <span className="text-sm text-slate-700">
            {c.completed} of {c.total} decided ({c.percent_complete}%)
          </span>
        </div>
        <div className="mt-3">
          <ProgressBar percent={c.percent_complete} label="Campaign progress" />
        </div>
        {c.description && <p className="mt-3 text-sm text-slate-600">{c.description}</p>}
        <p className="mt-2 text-xs text-slate-500">
          Completion counts retained and revoked items; items under investigation are still open.
        </p>
      </Card>
      <section className="grid gap-4 sm:grid-cols-3 xl:grid-cols-6" aria-label="Campaign totals">
        <StatCard label="Pending" value={c.pending} />
        <StatCard label="Investigating" value={c.investigate} />
        <StatCard label="Retained" value={c.retain} />
        <StatCard label="Revoked" value={c.revoke} />
        <StatCard label="Removals done" value={c.revocations.fulfilled} />
        <StatCard
          label="Removals waiting"
          value={c.revocations.awaiting_provisioning + c.revocations.policy_blocked}
          tone={c.revocations.policy_blocked ? "attention" : undefined}
        />
      </section>
      {c.reviewers.length > 0 && (
        <Card title="Reviewer progress">
          <ul className="grid gap-2 text-sm md:grid-cols-2">
            {c.reviewers.map((r) => (
              <li key={r.reviewer_user_id} className="flex items-center gap-3">
                <span className="w-48 truncate">{r.reviewer_name}</span>
                <div className="flex-1">
                  <ProgressBar
                    percent={r.total ? Math.round((100 * r.completed) / r.total) : 0}
                    label={`${r.reviewer_name} progress`}
                  />
                </div>
                <span className="w-14 text-right text-slate-600">
                  {r.completed}/{r.total}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <Card title={c.can_manage ? "Review items" : "Your review items"}>
        <div className="mb-3 flex flex-wrap gap-1" role="group" aria-label="Filter items">
          {FILTERS.map(([value, label]) => (
            <button
              key={label}
              aria-pressed={filter === value}
              className={`rounded-full px-3 py-1 text-xs font-medium ${
                filter === value ? "bg-sky-600 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
              onClick={() => setFilter(value)}
            >
              {label}
            </button>
          ))}
        </div>
        {items.loading && !items.data ? (
          <Loading />
        ) : items.error ? (
          <ErrorBanner message={items.error} />
        ) : (
          <ReviewItemsTable
            items={items.data ?? []}
            showReviewer={c.can_manage}
            onDecided={(i) => {
              setMessage(
                i.decision === "revoke"
                  ? `Revoke recorded for ${i.employee_name}. Removal request #${i.access_request_id} is waiting for IAM provisioning.`
                  : `Recorded "${i.decision}" for ${i.employee_name} — ${i.group_name}.`,
              );
              refresh();
            }}
          />
        )}
      </Card>
      <p className="text-xs text-slate-500">
        <Link className="text-sky-700 hover:underline" to="/governance">
          ← Certifications & reviews
        </Link>
      </p>
      {confirm === "cancel" && (
        <ConfirmDialog
          title="Cancel this campaign?"
          message="No further decisions can be recorded. Decisions already made, and removal requests already raised, stay."
          confirmLabel="Cancel campaign"
          requireReason
          danger
          onConfirm={async (reason) => {
            await api.cancelCampaign(id, reason);
            setConfirm(null);
            setMessage("Campaign cancelled.");
            refresh();
          }}
          onCancel={() => setConfirm(null)}
        />
      )}
      {confirm === "remediate" && (
        <ConfirmDialog
          title="Remove revoked access?"
          message="Each removal request is policy-checked and then applied to the target system. Failures stay visible on the request and can be retried."
          confirmLabel="Remove access"
          onConfirm={async () => {
            const out = await api.remediateCampaign(id);
            setConfirm(null);
            setMessage(
              `Removal run finished: ${Object.entries(out)
                .map(([k, v]) => `${v} ${k.replace(/_/g, " ")}`)
                .join(", ") || "nothing to do"}.`,
            );
            refresh();
          }}
          onCancel={() => setConfirm(null)}
        />
      )}
    </div>
  );
}

import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckCircle2, Circle, Clock, RotateCcw, XCircle } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { WorkflowDetail, WorkflowStep } from "../../api/types";
import { Badge, Card, ConfirmDialog, ErrorBanner, Loading, PageHeader, SuccessBanner } from "../../components/ui";
import { DifferenceView } from "./WorkflowListPage";

function StepIcon({ status }: { status: string }) {
  if (status === "completed") return <CheckCircle2 className="h-5 w-5 text-emerald-600" aria-hidden />;
  if (status === "failed" || status === "rejected") return <XCircle className="h-5 w-5 text-rose-600" aria-hidden />;
  if (status === "awaiting_approval") return <Clock className="h-5 w-5 text-amber-600" aria-hidden />;
  return <Circle className="h-5 w-5 text-slate-300" aria-hidden />;
}

function resultText(step: WorkflowStep) {
  const r = step.result;
  if (!r) return null;
  if (typeof r.outcome === "string") return String(r.outcome).replace(/_/g, " ");
  if (typeof r.reason === "string") return r.reason;
  if (Array.isArray(r.roles)) return `Roles: ${(r.roles as string[]).join(", ") || "none"}`;
  if (typeof r.department === "string") return `${r.department}${r.manager ? ` · manager ${r.manager}` : ""}`;
  if (typeof r.ou === "string") return r.ou;
  if (typeof r.decision === "string") return `Request ${r.decision}`;
  return null;
}

function Outcome({ wf }: { wf: WorkflowDetail }) {
  const o = wf.report.outcome;
  if (!o) return null;
  const rows: [string, string[]][] = [
    ["Granted", o.granted],
    ["Revoked", o.revoked],
    ["Already in place", o.already_in_place],
    ["Failed", o.failed.map((f) => `${f.step}: ${f.error}`)],
    ["Not provisioned", o.not_provisioned.map((f) => `${f.step}: ${f.reason}`)],
  ];
  return (
    <Card title={wf.workflow_type === "leaver" ? "Offboarding report" : "Outcome"}>
      <dl className="grid gap-3 text-sm md:grid-cols-2">
        {rows.map(([label, items]) => (
          <div key={label}>
            <dt className="text-xs font-semibold text-slate-500">{label} ({items.length})</dt>
            <dd>{items.length ? <ul className="list-disc pl-5">{items.map((i) => <li key={i}>{i}</li>)}</ul> : "—"}</dd>
          </div>
        ))}
      </dl>
      {wf.report.identity && (
        <p className="mt-3 text-sm text-slate-600">
          Identity now: <Badge value={wf.report.identity.employment_status} /> · account{" "}
          {wf.report.identity.ad_account_enabled ? "enabled" : "disabled"} · {wf.report.identity.active_groups} active groups
        </p>
      )}
    </Card>
  );
}

export function WorkflowDetailPage() {
  const id = Number(useParams().id);
  const loaded = useApi(() => api.workflow(id), [id]);
  const [override, setOverride] = useState<WorkflowDetail | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);

  if (loaded.loading && !loaded.data) return <Loading />;
  if (loaded.error) return <ErrorBanner message={loaded.error} />;
  const wf = override && override.id === id ? override : loaded.data!;
  const open = !["completed", "cancelled"].includes(wf.status);

  async function act(fn: () => Promise<WorkflowDetail>, msg: string) {
    setError(null);
    try {
      const next = await fn();
      setOverride(next);
      setMessage(`${msg} Workflow is now ${next.status.replace(/_/g, " ")}.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${wf.workflow_type[0].toUpperCase()}${wf.workflow_type.slice(1)} workflow #${wf.id}`}
        description={`${wf.employee_name} (${wf.employee_number}) · started by ${wf.initiated_by_name ?? "—"} · ${wf.reason ?? ""}`}
        actions={
          <>
            <Link to={`/identities/${wf.employee_id}`} className="btn-secondary">Identity</Link>
            {wf.status === "awaiting_approval" && (
              <button className="btn-secondary" onClick={() => act(() => api.resumeWorkflow(wf.id), "Approvals re-checked.")}>Re-check approvals</button>
            )}
            {open && <button className="btn-secondary" onClick={() => setCancelling(true)}>Cancel</button>}
            <Link to="/workflows" className="btn-secondary">All workflows</Link>
          </>
        }
      />
      {message && <SuccessBanner message={message} />}
      {error && <ErrorBanner message={error} />}
      <Card title="Status">
        <div className="flex flex-wrap items-center gap-4 text-sm">
          <Badge value={wf.status} />
          <span>{wf.steps_done} of {wf.steps_total} steps done</span>
          {wf.failed_steps > 0 && <span className="text-rose-700">{wf.failed_steps} failed: retry once the cause is fixed</span>}
          {wf.status === "awaiting_approval" && (
            <span className="text-amber-800">Waiting for an approver to decide the linked access request.</span>
          )}
        </div>
      </Card>

      <Card title="Steps">
        <ol className="space-y-3">
          {wf.steps.map((s) => (
            <li key={s.id} className="flex items-start gap-3" aria-label={`Step ${s.step_order}: ${s.step_name}`}>
              <StepIcon status={s.status} />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-900">{s.step_order}. {s.step_name}</span>
                  <Badge value={s.status} />
                  {s.attempts > 1 && <span className="text-xs text-slate-500">{s.attempts} attempts</span>}
                  {s.access_request_id && (
                    <Link className="text-xs text-sky-700 hover:underline" to={`/requests/${s.access_request_id}`}>
                      Access request #{s.access_request_id}
                    </Link>
                  )}
                </div>
                {resultText(s) && <p className="break-words text-sm text-slate-600 [overflow-wrap:anywhere]">{resultText(s)}</p>}
                {s.error_message && <p className="text-sm text-rose-700">{s.error_message}</p>}
              </div>
              {s.can_retry && (
                <button className="btn-secondary" onClick={() => act(() => api.retryStep(wf.id, s.id), `Retried “${s.step_name}”.`)}>
                  <RotateCcw className="h-4 w-4" /> Retry
                </button>
              )}
            </li>
          ))}
        </ol>
      </Card>

      {wf.report.difference && (
        <Card title="Access difference">
          <DifferenceView diff={wf.report.difference} />
        </Card>
      )}
      <Outcome wf={wf} />

      {cancelling && (
        <ConfirmDialog
          title="Cancel workflow"
          message="Pending steps will not run and pending access requests are withdrawn. Completed steps are not undone."
          confirmLabel="Cancel workflow"
          requireReason
          danger
          onCancel={() => setCancelling(false)}
          onConfirm={async (reason) => {
            const next = await api.cancelWorkflow(wf.id, reason.length >= 5 ? reason : `${reason} (cancelled)`);
            setOverride(next);
            setCancelling(false);
            setMessage("Workflow cancelled.");
          }}
        />
      )}
    </div>
  );
}

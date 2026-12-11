import { ReactNode, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { Ban, Check, CheckCircle2, Circle, Clock, Rocket, X, XCircle } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { AccessRequestDetail } from "../../api/types";
import { Badge, Card, ConfirmDialog, ErrorBanner, Loading, SuccessBanner } from "../../components/ui";
import { formatDate, formatDateTime } from "../../lib/format";

type Action = "approve" | "reject" | "cancel" | "provision";
type StepState = "done" | "current" | "failed" | "waiting" | "skipped";

const STATE_ICON: Record<StepState, JSX.Element> = {
  done: <CheckCircle2 className="h-5 w-5 text-emerald-600" aria-hidden />,
  current: <Clock className="h-5 w-5 text-amber-600" aria-hidden />,
  failed: <XCircle className="h-5 w-5 text-rose-600" aria-hidden />,
  waiting: <Circle className="h-5 w-5 text-slate-300" aria-hidden />,
  skipped: <Circle className="h-5 w-5 text-slate-200" aria-hidden />,
};

const STATE_TEXT: Record<StepState, string> = {
  done: "done",
  current: "in progress",
  failed: "stopped",
  waiting: "not started",
  skipped: "not reached",
};

/** Manager approval -> (IAM approval) -> provisioning, derived from the request state. */
function timeline(r: AccessRequestDetail): { name: string; state: StepState; note?: string }[] {
  const stages = r.required_stages === 2 ? ["manager", "iam"] : ["manager"];
  const ended = ["rejected", "cancelled"].includes(r.status);
  const submitted = {
    name: "Submitted",
    state: "done" as StepState,
    note: `by ${r.requested_by_name ?? "unknown"} on ${formatDateTime(r.created_at)}`,
  };
  const steps: { name: string; state: StepState; note?: string }[] = stages.map((stage) => {
    const a = r.approvals.find((x) => x.stage === stage);
    const name = stage === "iam" ? "IAM approval" : "Manager approval";
    if (a) {
      return {
        name,
        state: a.decision === "approved" ? "done" : "failed",
        note: `${a.decision === "approved" ? "Approved" : "Rejected"} by ${a.approver_name ?? "unknown"} on ${formatDateTime(a.decided_at)}${a.comments ? ` — “${a.comments}”` : ""}`,
      };
    }
    if (r.status === "pending" && r.current_stage === stage) return { name, state: "current", note: "Waiting for a decision" };
    return { name, state: ended ? "skipped" : "waiting", note: r.status === "cancelled" ? "Request cancelled" : undefined };
  });
  const prov: { name: string; state: StepState; note?: string } = { name: "Provisioning", state: "waiting" };
  if (r.status === "fulfilled") {
    prov.state = "done";
    prov.note = `Applied ${r.provisioned_at ? formatDateTime(r.provisioned_at) : ""}`;
  } else if (r.status === "approved") {
    prov.state = "current";
    prov.note = r.workflow_id ? `Handled by workflow #${r.workflow_id}` : "Approved — ready to provision";
  } else if (r.status === "provisioning_failed" || r.status === "policy_blocked") {
    prov.state = "failed";
    prov.note = r.provisioning_error ?? r.status;
  } else if (ended) {
    prov.state = "skipped";
  }
  return [submitted, ...steps, prov];
}

export function AccessRequestDetailPage() {
  const id = Number(useParams().id);
  const location = useLocation();
  const flash = (location.state as { flash?: string } | null)?.flash;
  const loaded = useApi(() => api.accessRequest(id), [id]);
  const [override, setOverride] = useState<AccessRequestDetail | null>(null);
  const [message, setMessage] = useState<string | null>(flash ?? null);
  const [action, setAction] = useState<Action | null>(null);

  if (loaded.loading && !loaded.data) return <Loading />;
  if (loaded.error) return <ErrorBanner message={loaded.error} />;
  const r = override && override.id === id ? override : loaded.data!;

  async function run(fn: () => Promise<AccessRequestDetail>) {
    const next = await fn();
    setOverride(next);
    setAction(null);
    setMessage(`Request is now ${next.status.replace(/_/g, " ")}${next.current_stage ? ` (${next.current_stage} stage)` : ""}.`);
  }

  const dialogs: Record<Action, { title: string; message: string; label: string; reason: boolean; comment?: boolean; danger?: boolean; go: (t: string) => Promise<void> }> = {
    approve: {
      title: `Approve ${r.current_stage === "iam" ? "IAM" : "manager"} stage?`,
      message:
        r.current_stage === "manager" && r.required_stages === 2
          ? "This is privileged access: a separate IAM approval is still needed after yours. Approval does not provision access."
          : "Approval does not provision access; IAM staff provision it as a separate step.",
      label: "Approve",
      reason: false,
      comment: true,
      go: (t) => run(() => api.decideAccessRequest(id, "approved", t || "Approved")),
    },
    reject: {
      title: "Reject this request?",
      message: "Rejection is final. Tell the requester why.",
      label: "Reject",
      reason: true,
      danger: true,
      go: (t) => run(() => api.decideAccessRequest(id, "rejected", t)),
    },
    cancel: {
      title: "Cancel this request?",
      message: "The request will be withdrawn and cannot be approved afterwards.",
      label: "Cancel request",
      reason: true,
      danger: true,
      go: (t) => run(() => api.cancelAccessRequest(id, t)),
    },
    provision: {
      title: r.status === "provisioning_failed" ? "Retry provisioning?" : "Provision this access?",
      message:
        "Policy is re-checked first (approvals, identity and account state, segregation of duties). If a check fails, nothing is changed.",
      label: r.status === "provisioning_failed" ? "Retry" : "Provision",
      reason: false,
      go: () => run(() => api.provisionAccessRequest(id)),
    },
  };
  const d = action ? dialogs[action] : null;

  const fact = (label: string, value: ReactNode) => (
    <div className="flex flex-wrap justify-between gap-x-4 gap-y-1 py-2">
      <dt className="text-sm text-slate-600">{label}</dt>
      <dd className="text-right text-sm font-medium text-slate-900">{value}</dd>
    </div>
  );
  const actions = (
    <>
      {r.can_decide && (
        <>
          <button className="btn-primary" onClick={() => setAction("approve")}>
            <Check className="h-4 w-4" aria-hidden /> Approve
          </button>
          <button className="btn-danger" onClick={() => setAction("reject")}>
            <X className="h-4 w-4" aria-hidden /> Reject
          </button>
        </>
      )}
      {r.can_provision && (
        <button className="btn-primary" onClick={() => setAction("provision")}>
          <Rocket className="h-4 w-4" aria-hidden /> {r.status === "provisioning_failed" ? "Retry provisioning" : "Provision"}
        </button>
      )}
      {r.can_cancel && (
        <button className="btn-secondary" onClick={() => setAction("cancel")}>
          <Ban className="h-4 w-4" aria-hidden /> Cancel
        </button>
      )}
    </>
  );

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5">
        <div className="min-w-0">
          <p className="text-sm text-slate-600">{r.request_type === "grant" ? "Access request" : "Removal request"} #{r.id}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">
            {r.request_type === "grant" ? "Grant" : "Remove"} {r.group_name}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            {r.application_name} · for{" "}
            <Link className="font-medium text-sky-700 hover:underline" to={`/identities/${r.employee_id}`}>
              {r.employee_name}
            </Link>{" "}
            ({r.employee_number})
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Badge value={r.status} />
            <Badge value={r.risk_level} />
            {r.privileged && <Badge value="privileged" />}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </section>
      {message && <SuccessBanner message={message} />}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="min-w-0 space-y-6 lg:col-span-2">
          <Card title="Business justification">
            <p className="whitespace-pre-wrap text-sm text-slate-800">{r.justification}</p>
          </Card>
          <Card title="Progress">
            <ol className="space-y-4">
              {timeline(r).map((s) => (
                <li key={s.name} className="flex gap-3" aria-label={`${s.name}: ${STATE_TEXT[s.state]}`}>
                  {STATE_ICON[s.state]}
                  <div>
                    <p className="text-sm font-medium text-slate-900">
                      {s.name} <span className="font-normal text-slate-600">· {STATE_TEXT[s.state]}</span>
                    </p>
                    {s.note && <p className="text-sm text-slate-600">{s.note}</p>}
                  </div>
                </li>
              ))}
            </ol>
          </Card>
          <Card title="Policy checks">
            {r.policy_checks ? (
              <ul className="space-y-2 text-sm">
                {r.policy_checks.map((c) => (
                  <li key={c.check} className="flex items-start gap-2">
                    {c.passed ? (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 text-emerald-600" aria-label="passed" />
                    ) : (
                      <XCircle className="mt-0.5 h-4 w-4 text-rose-700" aria-label="failed" />
                    )}
                    <span>
                      {c.check} <span className="text-slate-600">— {c.detail}</span>
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-600">Checks run when the request is provisioned.</p>
            )}
          </Card>
        </div>
        <aside aria-label="Request details">
          <Card title="Details">
            <dl className="-mt-2 divide-y divide-slate-100">
              {fact("Status", <Badge value={r.status} />)}
              {fact("Current stage", r.status === "pending" && r.current_stage ? (r.current_stage === "iam" ? "IAM approval" : "Manager approval") : "—")}
              {fact("Approvals needed", r.required_stages)}
              {fact("Application", r.application_name)}
              {fact("Risk", <Badge value={r.risk_level} />)}
              {fact("Requested by", r.requested_by_name ?? "—")}
              {fact("Raised", formatDate(r.created_at))}
              {fact("Last updated", formatDateTime(r.updated_at))}
              {r.workflow_id &&
                fact(
                  "Workflow",
                  <Link className="text-sky-700 hover:underline" to={`/workflows/${r.workflow_id}`}>
                    #{r.workflow_id}
                  </Link>,
                )}
            </dl>
            {r.workflow_id && <p className="mt-2 text-xs text-slate-600">The workflow provisions this request automatically once approved.</p>}
          </Card>
        </aside>
      </div>
      {d && (
        <ConfirmDialog
          title={d.title}
          message={d.message}
          confirmLabel={d.label}
          requireReason={d.reason}
          optionalComment={d.comment}
          danger={d.danger}
          onConfirm={d.go}
          onCancel={() => setAction(null)}
        />
      )}
    </div>
  );
}

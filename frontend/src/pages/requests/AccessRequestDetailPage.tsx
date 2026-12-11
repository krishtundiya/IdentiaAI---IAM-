import { useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { Ban, Check, CheckCircle2, Circle, Clock, Rocket, X, XCircle } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { AccessRequestDetail } from "../../api/types";
import { Badge, Card, ConfirmDialog, ErrorBanner, Loading, PageHeader, SuccessBanner } from "../../components/ui";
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
  const steps: { name: string; state: StepState; note?: string }[] = stages.map((stage) => {
    const a = r.approvals.find((x) => x.stage === stage);
    const name = stage === "iam" ? "IAM approval" : "Manager approval";
    if (a) {
      return {
        name,
        state: a.decision === "approved" ? "done" : "failed",
        note: `${a.decision} by ${a.approver_name ?? "unknown"}${a.comments ? ` — “${a.comments}”` : ""}`,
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
  return [...steps, prov];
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

  const dialogs: Record<Action, { title: string; message: string; label: string; reason: boolean; danger?: boolean; go: (t: string) => Promise<void> }> = {
    approve: {
      title: `Approve ${r.current_stage === "iam" ? "IAM" : "manager"} stage?`,
      message:
        r.current_stage === "manager" && r.required_stages === 2
          ? "This is privileged access: a separate IAM approval is still needed after yours. Approval does not provision access."
          : "Approval does not provision access; IAM staff provision it as a separate step.",
      label: "Approve",
      reason: false,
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

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Access request #${r.id}`}
        description={`${r.request_type === "grant" ? "Grant" : "Remove"} ${r.group_name} (${r.application_name}) for ${r.employee_name}`}
        actions={
          <>
            {r.can_decide && (
              <>
                <button className="btn-primary" onClick={() => setAction("approve")}>
                  <Check className="h-4 w-4" /> Approve
                </button>
                <button className="btn-danger" onClick={() => setAction("reject")}>
                  <X className="h-4 w-4" /> Reject
                </button>
              </>
            )}
            {r.can_provision && (
              <button className="btn-primary" onClick={() => setAction("provision")}>
                <Rocket className="h-4 w-4" /> {r.status === "provisioning_failed" ? "Retry provisioning" : "Provision"}
              </button>
            )}
            {r.can_cancel && (
              <button className="btn-secondary" onClick={() => setAction("cancel")}>
                <Ban className="h-4 w-4" /> Cancel
              </button>
            )}
          </>
        }
      />
      {message && <SuccessBanner message={message} />}
      <Card>
        <dl className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt className="text-xs text-slate-500">Status</dt>
            <dd className="flex flex-wrap gap-1">
              <Badge value={r.status} />
              {r.privileged && <Badge value="privileged" />}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Identity</dt>
            <dd className="font-medium">
              <Link className="text-sky-700 hover:underline" to={`/identities/${r.employee_id}`}>
                {r.employee_name}
              </Link>{" "}
              <span className="text-slate-500">{r.employee_number}</span>
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Access</dt>
            <dd className="font-medium">
              {r.group_name} <Badge value={r.risk_level} />
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Requested by</dt>
            <dd className="font-medium">
              {r.requested_by_name ?? "—"} · {formatDate(r.created_at)}
            </dd>
          </div>
          <div className="sm:col-span-2 lg:col-span-4">
            <dt className="text-xs text-slate-500">Justification</dt>
            <dd>{r.justification}</dd>
          </div>
          {r.workflow_id && (
            <div className="sm:col-span-2">
              <dt className="text-xs text-slate-500">Workflow</dt>
              <dd>
                <Link className="text-sky-700 hover:underline" to={`/workflows/${r.workflow_id}`}>
                  Workflow #{r.workflow_id}
                </Link>{" "}
                provisions this request automatically once approved.
              </dd>
            </div>
          )}
        </dl>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Progress">
          <ol className="space-y-4">
            {timeline(r).map((s) => (
              <li key={s.name} className="flex gap-3" aria-label={`${s.name}: ${STATE_TEXT[s.state]}`}>
                {STATE_ICON[s.state]}
                <div>
                  <p className="text-sm font-medium text-slate-900">
                    {s.name} <span className="font-normal text-slate-500">· {STATE_TEXT[s.state]}</span>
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
                    <XCircle className="mt-0.5 h-4 w-4 text-rose-600" aria-label="failed" />
                  )}
                  <span>
                    {c.check} <span className="text-slate-500">— {c.detail}</span>
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-600">Checks run when the request is provisioned.</p>
          )}
        </Card>
      </div>
      {d && (
        <ConfirmDialog
          title={d.title}
          message={d.message}
          confirmLabel={d.label}
          requireReason={d.reason}
          danger={d.danger}
          onConfirm={d.go}
          onCancel={() => setAction(null)}
        />
      )}
    </div>
  );
}

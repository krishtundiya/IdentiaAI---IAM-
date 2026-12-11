import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Check, Search, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import type { ReviewItem } from "../../api/types";
import { Badge, ConfirmDialog, EmptyState } from "../../components/ui";

type Decision = "retain" | "revoke" | "investigate";

const BASIS_TEXT: Record<string, string> = {
  role: "Role",
  approved_request: "Approved request",
  unexplained: "Unexplained",
};

const DIALOG: Record<Decision, { title: string; message: string; label: string; reason: boolean; danger?: boolean }> = {
  retain: {
    title: "Retain this access?",
    message: "Confirms the person still needs this access. The decision is final for this campaign.",
    label: "Retain",
    reason: false,
  },
  revoke: {
    title: "Revoke this access?",
    message:
      "Raises an approved removal request. IAM staff then remove the access through the normal, policy-checked process. The decision is final.",
    label: "Revoke",
    reason: true,
    danger: true,
  },
  investigate: {
    title: "Mark for investigation?",
    message: "The item stays open until you retain or revoke it. Say what needs checking.",
    label: "Investigate",
    reason: true,
  },
};

export function ReviewItemsTable<T extends ReviewItem>({
  items,
  onDecided,
  showReviewer = false,
  extraColumn,
}: {
  items: T[];
  onDecided: (item: ReviewItem) => void;
  showReviewer?: boolean;
  extraColumn?: { header: string; cell: (item: T) => React.ReactNode };
}) {
  const [pending, setPending] = useState<{ item: T; decision: Decision } | null>(null);
  if (!items.length) return <EmptyState message="No review items here." />;
  const d = pending ? DIALOG[pending.decision] : null;

  return (
    <>
      <div className="overflow-x-auto" tabIndex={0}>
        <table className="min-w-full divide-y divide-slate-200">
          <thead>
            <tr>
              {extraColumn && <th scope="col" className="th">{extraColumn.header}</th>}
              <th scope="col" className="th">Identity</th>
              <th scope="col" className="th">Access</th>
              <th scope="col" className="th">Why held</th>
              {showReviewer && <th scope="col" className="th">Reviewer</th>}
              <th scope="col" className="th">Decision</th>
              <th scope="col" className="th">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((i) => (
              <tr key={i.id} aria-label={`Review item ${i.id}: ${i.employee_name}, ${i.group_name}`}>
                {extraColumn && <td className="td">{extraColumn.cell(i)}</td>}
                <td className="td">
                  <Link className="text-sky-700 hover:underline" to={`/identities/${i.employee_id}`}>
                    {i.employee_name}
                  </Link>
                  <div className="text-xs text-slate-500">
                    {i.employee_number} · {i.department ?? "—"}
                    {i.employment_status !== "active" && (
                      <>
                        {" "}
                        · <Badge value={i.employment_status} />
                      </>
                    )}
                  </div>
                </td>
                <td className="td">
                  {i.group_name} <Badge value={i.risk_level} />
                  <div className="text-xs text-slate-500">{i.application}</div>
                  {i.sod_rules.length > 0 && (
                    <div className="mt-1 flex items-center gap-1 text-xs font-medium text-rose-700">
                      <AlertTriangle className="h-3.5 w-3.5" aria-hidden /> SoD: {i.sod_rules.join(", ")}
                    </div>
                  )}
                </td>
                <td className="td text-sm">{i.basis ? BASIS_TEXT[i.basis] : "—"}</td>
                {showReviewer && <td className="td text-sm">{i.reviewer_name ?? "—"}</td>}
                <td className="td">
                  <Badge value={i.decision} />
                  {i.comments && <div className="mt-1 max-w-xs text-xs text-slate-600">“{i.comments}”</div>}
                  {i.access_request_id && (
                    <div className="mt-1 text-xs">
                      <Link className="text-sky-700 hover:underline" to={`/requests/${i.access_request_id}`}>
                        Removal request #{i.access_request_id}
                      </Link>{" "}
                      {i.remediation_status && <Badge value={i.remediation_status} />}
                    </div>
                  )}
                </td>
                <td className="td">
                  {i.can_decide && (
                    <div className="flex flex-wrap gap-1">
                      <button className="btn-secondary px-2 py-1 text-xs" onClick={() => setPending({ item: i, decision: "retain" })}>
                        <Check className="h-3.5 w-3.5" /> Retain
                      </button>
                      <button className="btn-danger px-2 py-1 text-xs" onClick={() => setPending({ item: i, decision: "revoke" })}>
                        <Trash2 className="h-3.5 w-3.5" /> Revoke
                      </button>
                      {i.decision !== "investigate" && (
                        <button
                          className="btn-secondary px-2 py-1 text-xs"
                          onClick={() => setPending({ item: i, decision: "investigate" })}
                        >
                          <Search className="h-3.5 w-3.5" /> Investigate
                        </button>
                      )}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pending && d && (
        <ConfirmDialog
          title={d.title}
          message={`${pending.item.employee_name} — ${pending.item.group_name}. ${d.message}`}
          confirmLabel={d.label}
          requireReason={d.reason}
          optionalComment={!d.reason}
          danger={d.danger}
          onConfirm={async (comment) => {
            const updated = await api.decideReviewItem(pending.item.campaign_id, pending.item.id, pending.decision, comment);
            setPending(null);
            onDecided(updated);
          }}
          onCancel={() => setPending(null)}
        />
      )}
    </>
  );
}

export function ProgressBar({ percent, label }: { percent: number; label: string }) {
  return (
    <div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-2 w-full overflow-hidden rounded-full bg-slate-100"
      >
        <div className="h-full rounded-full bg-sky-600" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

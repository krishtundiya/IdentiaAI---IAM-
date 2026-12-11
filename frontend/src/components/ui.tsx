import { ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, ArrowRight, CheckCircle2, ChevronLeft, ChevronRight, Inbox, Loader2 } from "lucide-react";
import { Modal } from "./Modal";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-sm text-slate-600">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Card({
  title,
  children,
  className = "",
}: {
  title?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white p-5 ${className}`}>
      {title && <h2 className="mb-4 text-base font-semibold text-slate-900">{title}</h2>}
      {children}
    </section>
  );
}

export function Loading({ label = "Loading..." }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 p-4 text-sm text-slate-600">
      <Loader2 className="h-4 w-4 animate-spin" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="flex items-center gap-2 rounded-md bg-rose-50 p-3 text-sm text-rose-700"
    >
      <AlertCircle className="h-4 w-4 shrink-0" />
      <span className="flex-1">{message}</span>
      {onRetry && (
        <button onClick={onRetry} className="font-medium underline">
          Retry
        </button>
      )}
    </div>
  );
}

export function SuccessBanner({ message }: { message: string }) {
  return (
    <div
      role="status"
      className="flex items-center gap-2 rounded-md bg-emerald-50 p-3 text-sm text-emerald-700"
    >
      <CheckCircle2 className="h-4 w-4 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({ message, action }: { message: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 p-8 text-center text-sm text-slate-600">
      <Inbox className="h-8 w-8 text-slate-400" aria-hidden />
      <span>{message}</span>
      {action}
    </div>
  );
}

/** Placeholder blocks shown while a section loads, so the layout does not jump. */
export function Skeleton({ lines = 3, className = "" }: { lines?: number; className?: string }) {
  return (
    <div role="status" aria-label="Loading" className={`space-y-2 ${className}`}>
      {Array.from({ length: lines }, (_, i) => (
        <div key={i} className="h-4 animate-pulse rounded bg-slate-100" style={{ width: `${90 - i * 12}%` }} />
      ))}
    </div>
  );
}

/**
 * A metric that is also a work queue: the number comes from the API and the tile opens
 * the list it counts. Tone only marks values that need attention.
 */
export function StatCard({
  label,
  value,
  to,
  hint,
  icon,
  tone = "neutral",
}: {
  label: string;
  value: number | string;
  to?: string;
  hint?: string;
  icon?: ReactNode;
  tone?: "neutral" | "attention";
}) {
  const valueClass = tone === "attention" ? "text-rose-700" : "text-slate-900";
  const body = (
    <>
      <div className="flex items-center justify-between gap-2 text-slate-600">
        <span className="text-sm font-medium">{label}</span>
        {icon && <span aria-hidden>{icon}</span>}
      </div>
      <div className={`mt-2 text-3xl font-semibold tabular-nums ${valueClass}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-600">{hint}</div>}
      {to && (
        <div className="mt-auto inline-flex items-center gap-1 pt-3 text-sm font-medium text-sky-700">
          Open <ArrowRight className="h-3.5 w-3.5" aria-hidden />
        </div>
      )}
    </>
  );
  const base = "flex flex-col rounded-xl border border-slate-200 bg-white p-4";
  return to ? (
    <Link to={to} className={`${base} transition-colors hover:border-sky-300 hover:bg-slate-50`}>
      {body}
    </Link>
  ) : (
    <div className={base}>{body}</div>
  );
}

const BADGE_STYLES: Record<string, string> = {
  active: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  approved: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  completed: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  resolved: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  enabled: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  on_leave: "bg-amber-50 text-amber-800 ring-amber-600/20",
  pending: "bg-amber-50 text-amber-800 ring-amber-600/20",
  in_progress: "bg-sky-50 text-sky-700 ring-sky-600/20",
  open: "bg-sky-50 text-sky-700 ring-sky-600/20",
  medium: "bg-amber-50 text-amber-800 ring-amber-600/20",
  locked: "bg-amber-50 text-amber-800 ring-amber-600/20",
  inactive: "bg-slate-100 text-slate-700 ring-slate-500/20",
  closed: "bg-slate-100 text-slate-700 ring-slate-500/20",
  low: "bg-slate-100 text-slate-700 ring-slate-500/20",
  removed: "bg-slate-100 text-slate-700 ring-slate-500/20",
  terminated: "bg-rose-50 text-rose-700 ring-rose-600/20",
  rejected: "bg-rose-50 text-rose-700 ring-rose-600/20",
  failed: "bg-rose-50 text-rose-700 ring-rose-600/20",
  disabled: "bg-rose-50 text-rose-700 ring-rose-600/20",
  high: "bg-rose-50 text-rose-700 ring-rose-600/20",
  critical: "bg-rose-100 text-rose-800 ring-rose-700/30",
  escalated: "bg-rose-50 text-rose-700 ring-rose-600/20",
  privileged: "bg-rose-50 text-rose-700 ring-rose-600/20",
  added: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  pending_info: "bg-amber-50 text-amber-800 ring-amber-600/20",
  accepted: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  edited: "bg-sky-50 text-sky-700 ring-sky-600/20",
  awaiting_approval: "bg-amber-50 text-amber-800 ring-amber-600/20",
  cancelled: "bg-slate-100 text-slate-700 ring-slate-500/20",
  skipped: "bg-slate-100 text-slate-700 ring-slate-500/20",
  fulfilled: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  retain: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  revoke: "bg-rose-50 text-rose-700 ring-rose-600/20",
  investigate: "bg-amber-50 text-amber-800 ring-amber-600/20",
  investigating: "bg-amber-50 text-amber-800 ring-amber-600/20",
  risk_accepted: "bg-slate-100 text-slate-700 ring-slate-500/20",
  overdue: "bg-rose-50 text-rose-700 ring-rose-600/20",
  provisioning_failed: "bg-rose-50 text-rose-700 ring-rose-600/20",
  policy_blocked: "bg-rose-50 text-rose-700 ring-rose-600/20",
  success: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  failure: "bg-rose-50 text-rose-700 ring-rose-600/20",
  denied: "bg-amber-50 text-amber-800 ring-amber-600/20",
  dismissed: "bg-slate-100 text-slate-700 ring-slate-500/20",
  none: "bg-slate-100 text-slate-700 ring-slate-500/20",
};

/** Status labels always show text, never colour alone. */
export function Badge({ value }: { value: string }) {
  const style = BADGE_STYLES[value] ?? "bg-slate-100 text-slate-700 ring-slate-500/20";
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${style}`}
    >
      {value.replace(/_/g, " ")}
    </span>
  );
}

export function Pagination({
  total,
  limit,
  offset,
  onChange,
}: {
  total: number;
  limit: number;
  offset: number;
  onChange: (offset: number) => void;
}) {
  const start = total === 0 ? 0 : offset + 1;
  const end = Math.min(offset + limit, total);
  return (
    <nav aria-label="Pagination" className="flex items-center justify-between pt-3 text-sm">
      <span className="text-slate-600">
        Showing {start}–{end} of {total}
      </span>
      <div className="flex gap-2">
        <button
          className="btn-secondary"
          disabled={offset === 0}
          onClick={() => onChange(Math.max(0, offset - limit))}
          aria-label="Previous page"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>
        <button
          className="btn-secondary"
          disabled={end >= total}
          onClick={() => onChange(offset + limit)}
          aria-label="Next page"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </nav>
  );
}

/** Confirmation for sensitive actions; optionally collects a mandatory reason. */
export function ConfirmDialog({
  title,
  message,
  confirmLabel,
  requireReason = false,
  optionalComment = false,
  danger = false,
  extra,
  onConfirm,
  onCancel,
}: {
  extra?: ReactNode;
  title: string;
  message: string;
  confirmLabel: string;
  requireReason?: boolean;
  /** Offer a comment box that may be left empty (e.g. approval comments). */
  optionalComment?: boolean;
  danger?: boolean;
  onConfirm: (reason: string) => Promise<void> | void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const valid = !requireReason || reason.trim().length >= 3;

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await onConfirm(reason.trim());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
      setBusy(false);
    }
  }

  return (
    <Modal
      title={title}
      description={message}
      onClose={() => !busy && onCancel()}
      footer={
        <>
          <button className="btn-secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <button className={danger ? "btn-danger" : "btn-primary"} onClick={submit} disabled={!valid || busy}>
            {busy ? "Working..." : confirmLabel}
          </button>
        </>
      }
    >
      {(requireReason || optionalComment) && (
        <label className="mt-4 block text-sm">
          <span className="font-medium text-slate-700">{requireReason ? "Reason (required)" : "Comment (optional)"}</span>
          <textarea className="input mt-1" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
      )}
      {extra && <div className="mt-3">{extra}</div>}
      {error && (
        <div className="mt-3">
          <ErrorBanner message={error} />
        </div>
      )}
    </Modal>
  );
}

import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import type { EvidenceItem, RiskFinding } from "../../api/types";
import { Badge, ConfirmDialog } from "../../components/ui";

type Target = "open" | "investigating" | "dismissed";

const LABELS: Record<Target, string> = { investigating: "Investigate", dismissed: "Dismiss", open: "Reopen" };

/** Triage only records the analyst's view; it never changes the rule-computed score. */
export function FindingActions({ f, onChanged }: { f: RiskFinding; onChanged: () => void }) {
  const [target, setTarget] = useState<Target | null>(null);
  if (f.status === "resolved") return null;
  const options = (["investigating", "dismissed", "open"] as Target[]).filter((s) => s !== f.status);
  return (
    <div className="flex flex-wrap gap-1">
      {options.map((s) => (
        <button key={s} className="btn-secondary px-2 py-1 text-xs" onClick={() => setTarget(s)}>
          {LABELS[s]}
        </button>
      ))}
      {target && (
        <ConfirmDialog
          title={`${LABELS[target]}: ${f.rule_name} — ${f.employee_name}`}
          message={
            target === "dismissed"
              ? "Dismissing records why this is not a concern. The identity's score does not change while the rule still triggers."
              : "Record what is being done and why."
          }
          confirmLabel="Save"
          requireReason
          onConfirm={async (note) => {
            await api.setRiskFindingStatus(f.id, target, note);
            setTarget(null);
            onChanged();
          }}
          onCancel={() => setTarget(null)}
        />
      )}
    </div>
  );
}

function evidenceText(e: EvidenceItem): string {
  const { source, id, ...rest } = e;
  const details = Object.entries(rest)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${k.replace(/_/g, " ")}: ${String(v)}`)
    .join(" · ");
  return `${source} #${id}${details ? ` — ${details}` : ""}`;
}

export function EvidenceList({ items }: { items: EvidenceItem[] }) {
  return (
    <ul className="mt-1 space-y-0.5 text-xs text-slate-600" aria-label="Evidence">
      {items.map((e, i) => (
        <li key={`${e.source}-${e.id}-${i}`} className="font-mono">
          {evidenceText(e)}
        </li>
      ))}
    </ul>
  );
}

export function FindingCard({
  f,
  onChanged,
  showEmployee = true,
}: {
  f: RiskFinding;
  onChanged: () => void;
  showEmployee?: boolean;
}) {
  const [open, setOpen] = useState(false);
  return (
    <li className="rounded-md border border-slate-200 p-4" aria-label={`Finding: ${f.rule_name} — ${f.employee_name}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-semibold text-slate-900">
            {f.rule_name} <Badge value={f.severity} />{" "}
            <span className="text-xs font-normal text-slate-500">
              +{f.points} pts · {f.category} · {f.rule_id}
            </span>
          </p>
          {showEmployee && (
            <p className="text-sm">
              <Link className="text-sky-700 hover:underline" to={`/analytics/identities/${f.employee_id}`}>
                {f.employee_name}
              </Link>{" "}
              <span className="text-slate-500">{f.employee_number}</span>
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Badge value={f.status} />
          <FindingActions f={f} onChanged={onChanged} />
        </div>
      </div>
      <p className="mt-2 text-sm text-slate-700">{f.summary}</p>
      {f.recommendation && (
        <p className="mt-1 text-sm">
          <span className="font-medium text-slate-700">Recommended investigation: </span>
          {f.recommendation}
        </p>
      )}
      {f.status_note && (
        <p className="mt-1 text-xs text-slate-500">
          Note{f.updated_by_name ? ` by ${f.updated_by_name}` : ""}: {f.status_note}
        </p>
      )}
      <button className="mt-2 text-xs text-sky-700 hover:underline" onClick={() => setOpen(!open)} aria-expanded={open}>
        {open ? "Hide" : "Show"} evidence ({f.evidence.length})
      </button>
      {open && <EvidenceList items={f.evidence} />}
    </li>
  );
}

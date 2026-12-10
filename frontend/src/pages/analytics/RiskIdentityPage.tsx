import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { RiskSummary } from "../../api/types";
import { Badge, Card, EmptyState, ErrorBanner, Loading, PageHeader } from "../../components/ui";
import { FindingCard } from "./FindingCard";

function AiSummary({ employeeId }: { employeeId: number }) {
  const [result, setResult] = useState<RiskSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <Card title="AI explanation">
      <p className="mb-3 text-xs text-slate-500">
        The AI only explains the findings below. It cannot add evidence or change the score; output that cites rules
        that did not trigger, or states numbers not in the evidence, is rejected.
      </p>
      <button
        className="btn-primary"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          setError(null);
          try {
            setResult(await api.riskSummary(employeeId));
          } catch (e) {
            setError(e instanceof Error ? e.message : "Summary failed");
          } finally {
            setBusy(false);
          }
        }}
      >
        <Sparkles className="h-4 w-4" /> {busy ? "Explaining..." : "Explain with AI"}
      </button>
      {error && (
        <div className="mt-3">
          <ErrorBanner message={error} />
        </div>
      )}
      {result && (
        <div className="mt-4 space-y-2" aria-label="AI summary">
          <p className="text-sm text-slate-800">{result.summary}</p>
          <p className="text-xs text-slate-500">
            Cites: {result.cited_rules.join(", ") || "—"} · Provider: {result.provider}
            {result.model_name ? ` (${result.model_name})` : ""} · Rule score: {result.score} ({result.level})
          </p>
          {result.fallback_reason && (
            <p className="text-xs text-amber-700">Fell back to the offline template: {result.fallback_reason}</p>
          )}
        </div>
      )}
    </Card>
  );
}

export function RiskIdentityPage() {
  const id = Number(useParams().id);
  const { data, error, loading, reload } = useApi(() => api.riskIdentity(id), [id]);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data) return null;
  const current = data.findings.filter((f) => f.status !== "resolved");
  const past = data.findings.filter((f) => f.status === "resolved");
  return (
    <div className="space-y-6">
      <PageHeader
        title={`${data.employee_name} — risk`}
        description={`${data.employee_number} · ${data.department ?? "—"} · ${data.employment_status}`}
        actions={
          <>
            <Link className="btn-secondary" to={`/identities/${data.employee_id}`}>
              Identity record
            </Link>
            <Link className="btn-secondary" to="/analytics">
              Back to analytics
            </Link>
          </>
        }
      />
      <div className="grid gap-6 md:grid-cols-3">
        <Card title="Score">
          <div className="flex items-baseline gap-3">
            <span className="text-4xl font-semibold" aria-label="Risk score">
              {data.score}
            </span>
            <Badge value={data.level} />
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Sum of triggered rule points{data.raw_points > data.score ? ` (${data.raw_points}, capped at 100)` : ""}.
          </p>
        </Card>
        <Card title="Score breakdown" className="md:col-span-2">
          {data.breakdown.length ? (
            <table className="min-w-full text-sm">
              <tbody className="divide-y divide-slate-100">
                {data.breakdown.map((b) => (
                  <tr key={b.rule_id}>
                    <td className="py-1.5">{b.rule_name}</td>
                    <td className="py-1.5 font-mono text-xs text-slate-500">{b.rule_id}</td>
                    <td className="py-1.5 text-right font-medium">+{b.points}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <EmptyState message="No rules trigger for this identity." />
          )}
        </Card>
      </div>
      {current.length > 0 && <AiSummary employeeId={data.employee_id} />}
      <Card title="Findings">
        {current.length ? (
          <ul className="space-y-3">
            {current.map((f) => (
              <FindingCard key={f.id} f={f} onChanged={reload} showEmployee={false} />
            ))}
          </ul>
        ) : (
          <EmptyState message="No current findings." />
        )}
      </Card>
      {past.length > 0 && (
        <Card title="Resolved findings">
          <ul className="space-y-3">
            {past.map((f) => (
              <FindingCard key={f.id} f={f} onChanged={reload} showEmployee={false} />
            ))}
          </ul>
        </Card>
      )}
      <p className="text-xs text-slate-500">{data.disclaimer}</p>
    </div>
  );
}

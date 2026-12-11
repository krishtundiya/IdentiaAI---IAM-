import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { IdentityRisk } from "../../api/types";
import { Badge, Card, EmptyState, ErrorBanner, Loading, PageHeader } from "../../components/ui";
import { FindingCard } from "./FindingCard";
import { TabPanel, Tabs } from "../../components/Tabs";
import { useUrlState } from "../../lib/useUrlState";
import { formatDateTime } from "../../lib/format";

type Tab = "overview" | "identities" | "findings" | "rules";
const TAB_LABELS: Record<Tab, string> = {
  overview: "Overview",
  identities: "Identities",
  findings: "Findings",
  rules: "Detection rules",
};
const LEVELS = ["critical", "high", "medium", "low"];

function IdentityTable({ rows }: { rows: IdentityRisk[] }) {
  if (!rows.length) return <EmptyState message="No identities match." />;
  return (
    <div className="overflow-x-auto" tabIndex={0}>
    <table className="min-w-full divide-y divide-slate-200">
      <thead>
        <tr>
          <th scope="col" className="th">Identity</th>
          <th scope="col" className="th">Score</th>
          <th scope="col" className="th">Level</th>
          <th scope="col" className="th">Triggered rules</th>
          <th scope="col" className="th">Open findings</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {rows.map((r) => (
          <tr key={r.employee_id}>
            <td className="td">
              <Link className="font-medium text-sky-700 hover:underline" to={`/analytics/identities/${r.employee_id}`}>
                {r.employee_name}
              </Link>
              <div className="text-xs text-slate-500">
                {r.employee_number} · {r.department ?? "—"} · {r.employment_status}
              </div>
            </td>
            <td className="td font-semibold">{r.score}</td>
            <td className="td">
              <Badge value={r.level} />
            </td>
            <td className="td text-xs">{r.rule_ids.join(", ")}</td>
            <td className="td">{r.open_findings}</td>
          </tr>
        ))}
      </tbody>
    </table>
    </div>
  );
}

function Counts({ title, data }: { title: string; data: Record<string, number> }) {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1]);
  return (
    <div>
      <h2 className="mb-2 text-sm font-semibold text-slate-700">{title}</h2>
      {entries.length ? (
        <ul className="space-y-1 text-sm">
          {entries.map(([k, v]) => (
            <li key={k} className="flex justify-between gap-4">
              <span className="text-slate-600">{k}</span>
              <span className="font-medium">{v}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-slate-500">None</p>
      )}
    </div>
  );
}

function Overview() {
  const { data, error, loading, reload } = useApi(() => api.riskOverview(), []);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data) return null;
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <div className="rounded-md border border-slate-200 p-3">
          <div className="text-xs text-slate-500">Identities flagged</div>
          <div className="text-2xl font-semibold">
            {data.identities_flagged}
            <span className="text-sm font-normal text-slate-500"> / {data.identities_total}</span>
          </div>
        </div>
        {LEVELS.map((l) => (
          <div key={l} className="rounded-md border border-slate-200 p-3">
            <div className="text-xs capitalize text-slate-500">{l} risk</div>
            <div className="text-2xl font-semibold">{data.by_level[l] ?? 0}</div>
          </div>
        ))}
      </div>
      <div className="grid gap-6 md:grid-cols-3">
        <Counts title="Findings by category" data={data.by_category} />
        <Counts title="Findings by rule" data={data.by_rule} />
        <Counts title="Findings by status" data={data.by_status} />
      </div>
      <div>
        <h2 className="mb-2 text-sm font-semibold text-slate-700">Highest-risk identities</h2>
        <IdentityTable rows={data.top_identities} />
      </div>
      <p className="text-xs text-slate-500">
        Evaluated {formatDateTime(data.as_of)}. {data.disclaimer}
      </p>
    </div>
  );
}

function Identities() {
  const [level, setLevel] = useState("");
  const { data, error, loading, reload } = useApi(
    () => api.riskIdentities({ level: level || undefined }),
    [level],
  );
  return (
    <div className="space-y-3">
      <select className="input w-auto" aria-label="Risk level" value={level} onChange={(e) => setLevel(e.target.value)}>
        <option value="">All levels</option>
        {LEVELS.map((l) => (
          <option key={l} value={l}>
            {l}
          </option>
        ))}
      </select>
      {loading && !data ? <Loading /> : error ? <ErrorBanner message={error} onRetry={reload} /> : <IdentityTable rows={data ?? []} />}
    </div>
  );
}

function Findings() {
  const [status, setStatus] = useState("unresolved");
  const [severity, setSeverity] = useState("");
  const { data, error, loading, reload } = useApi(
    () => api.riskFindings({ status, severity: severity || undefined }),
    [status, severity],
  );
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <select className="input w-auto" aria-label="Finding status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="unresolved">Unresolved</option>
          <option value="open">Open</option>
          <option value="investigating">Investigating</option>
          <option value="dismissed">Dismissed</option>
          <option value="resolved">Resolved</option>
          <option value="all">All</option>
        </select>
        <select className="input w-auto" aria-label="Severity" value={severity} onChange={(e) => setSeverity(e.target.value)}>
          <option value="">All severities</option>
          {LEVELS.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </select>
      </div>
      {loading && !data ? (
        <Loading />
      ) : error ? (
        <ErrorBanner message={error} onRetry={reload} />
      ) : !data?.length ? (
        <EmptyState message="No findings with this filter." />
      ) : (
        <ul className="space-y-3">
          {data.map((f) => (
            <FindingCard key={f.id} f={f} onChanged={reload} />
          ))}
        </ul>
      )}
    </div>
  );
}

function Rules() {
  const { data, error, loading, reload } = useApi(() => api.riskRules(), []);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data) return null;
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-700">{data.scoring}</p>
      <div className="overflow-x-auto" tabIndex={0}>
      <table className="min-w-full divide-y divide-slate-200">
        <thead>
          <tr>
            <th scope="col" className="th">Rule</th>
            <th scope="col" className="th">Category</th>
            <th scope="col" className="th">Severity</th>
            <th scope="col" className="th">Points</th>
            <th scope="col" className="th">Recommended investigation</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {data.rules.map((r) => (
            <tr key={r.id}>
              <td className="td">
                <span className="font-medium">{r.name}</span>
                <div className="font-mono text-xs text-slate-500">{r.id}</div>
                <div className="text-xs text-slate-600">{r.description}</div>
              </td>
              <td className="td text-sm">{r.category}</td>
              <td className="td">
                <Badge value={r.severity} />
              </td>
              <td className="td text-xs">{r.points}</td>
              <td className="td text-xs">{r.recommendation}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      <details className="text-xs text-slate-600">
        <summary className="cursor-pointer">Thresholds</summary>
        <ul className="mt-2 font-mono">
          {Object.entries(data.config).map(([k, v]) => (
            <li key={k}>
              {k}: {Array.isArray(v) ? v.join("–") : v}
            </li>
          ))}
        </ul>
      </details>
      <p className="text-xs text-slate-500">{data.disclaimer}</p>
    </div>
  );
}

export function AnalyticsPage() {
  const [tab, setTab] = useUrlState<Tab>("tab", "overview", Object.keys(TAB_LABELS) as Tab[]);
  return (
    <div className="space-y-6">
      <PageHeader
        title="Risk analytics"
        description="Deterministic, documented detection rules over identities, access and sign-ins. Every score is traceable to evidence."
      />
      <Card>
        <div className="mb-4 border-b border-slate-200">
          <Tabs label="Security analytics views" idPrefix="analytics" value={tab} onChange={setTab} tabs={(Object.keys(TAB_LABELS) as Tab[]).map((t) => ({ id: t, label: TAB_LABELS[t] }))} />
        </div>
        <TabPanel idPrefix="analytics" value={tab}>
          {tab === "overview" && <Overview />}
          {tab === "identities" && <Identities />}
          {tab === "findings" && <Findings />}
          {tab === "rules" && <Rules />}
        </TabPanel>
      </Card>
    </div>
  );
}

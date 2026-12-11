import { useMemo } from "react";
import { AppWindow } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import { Badge, Card, EmptyState, ErrorBanner, Loading, PageHeader } from "../../components/ui";
import { useUrlState } from "../../lib/useUrlState";

const RISK_ORDER: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3 };

/** Read-only catalogue of target applications, their access groups and who holds them. */
export function ApplicationsPage() {
  const { data, error, loading, reload } = useApi(() => api.applications(), []);
  const [search, setSearch] = useUrlState<string>("q", "");
  const [risk, setRisk] = useUrlState<string>("risk", "", ["", "critical", "high", "medium", "low"]);

  const apps = useMemo(() => {
    const term = search.trim().toLowerCase();
    return (data ?? [])
      .map((a) => ({
        ...a,
        groups: a.groups
          .filter((g) => !risk || g.risk_level === risk)
          .filter(
            (g) =>
              !term ||
              a.name.toLowerCase().includes(term) ||
              g.name.toLowerCase().includes(term) ||
              g.entitlements.some((e) => e.name.toLowerCase().includes(term)),
          )
          .sort((x, y) => (RISK_ORDER[x.risk_level] ?? 9) - (RISK_ORDER[y.risk_level] ?? 9) || x.name.localeCompare(y.name)),
      }))
      .filter((a) => a.groups.length > 0);
  }, [data, search, risk]);

  const totals = useMemo(() => {
    const groups = (data ?? []).flatMap((a) => a.groups);
    return { apps: data?.length ?? 0, groups: groups.length, assignments: groups.reduce((n, g) => n + g.holders, 0) };
  }, [data]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Applications"
        description="Target applications in the simulation, the access groups each one offers, the entitlements a group grants, and how many identities hold it now."
      />
      <div className="flex flex-wrap items-end gap-3">
        <label className="block text-sm">
          <span className="font-medium text-slate-700">Search</span>
          <input
            className="input mt-1 w-72"
            type="search"
            placeholder="Application, group or entitlement"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <label className="block text-sm">
          <span className="font-medium text-slate-700">Group risk</span>
          <select className="input mt-1" value={risk} onChange={(e) => setRisk(e.target.value)}>
            <option value="">All</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </label>
        {data && (
          <p className="pb-2 text-sm text-slate-600">
            {totals.apps} applications · {totals.groups} access groups · {totals.assignments} active assignments
          </p>
        )}
      </div>
      {loading && !data ? (
        <Loading />
      ) : error ? (
        <ErrorBanner message={error} onRetry={reload} />
      ) : !apps.length ? (
        <EmptyState message={data?.length ? "No access groups match these filters." : "No applications are defined."} />
      ) : (
        apps.map((a) => (
          <Card key={a.id}>
            <section aria-labelledby={`app-${a.id}`}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <AppWindow className="mt-0.5 h-5 w-5 text-slate-500" aria-hidden />
                  <div>
                    <h2 id={`app-${a.id}`} className="text-base font-semibold text-slate-900">
                      {a.name}
                    </h2>
                    <p className="text-sm text-slate-600">
                      {a.application_type}
                      {a.description ? ` · ${a.description}` : ""}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {!a.is_active && <Badge value="inactive" />}
                  <Badge value={`connector ${a.connector_status}`} />
                </div>
              </div>
              <div className="mt-4 overflow-x-auto" tabIndex={0}>
                <table className="min-w-full divide-y divide-slate-200" aria-label={`${a.name} access groups`}>
                  <thead>
                    <tr>
                      <th scope="col" className="th">Access group</th>
                      <th scope="col" className="th">Risk</th>
                      <th scope="col" className="th">Entitlements granted</th>
                      <th scope="col" className="th text-right">Holders</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {a.groups.map((g) => (
                      <tr key={g.id}>
                        <td className="td">
                          <div className="font-medium text-slate-900">{g.name}</div>
                          {g.description && <div className="text-xs text-slate-600">{g.description}</div>}
                        </td>
                        <td className="td">
                          <Badge value={g.risk_level} />
                        </td>
                        <td className="td text-sm">
                          {g.entitlements.length ? (
                            <ul className="flex flex-wrap gap-1">
                              {g.entitlements.map((e) => (
                                <li key={e.name} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-700">
                                  {e.name}
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <span className="text-slate-600">—</span>
                          )}
                        </td>
                        <td className="td text-right tabular-nums">{g.holders}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </Card>
        ))
      )}
    </div>
  );
}

import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ChevronDown, ChevronRight, Search, Sparkles, X } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import type { DirectoryUser, OrgUnit } from "../../api/types";
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  Loading,
  PageHeader,
  Pagination,
} from "../../components/ui";
import { AccountState, formatDate, SimulatorBanner } from "./common";

type Tab = "users" | "groups" | "ous" | "inactive";
const TABS: [Tab, string][] = [
  ["users", "Users"],
  ["groups", "Groups"],
  ["ous", "Organisational units"],
  ["inactive", "Inactive accounts"],
];

function UserTable({ users, ous }: { users: DirectoryUser[]; ous?: OrgUnit[] }) {
  const navigate = useNavigate();
  const ouName = (id: number | null) => ous?.find((o) => o.id === id)?.name ?? "—";
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-200">
        <thead>
          <tr>
            <th className="th">Username</th>
            <th className="th">Name</th>
            <th className="th hidden md:table-cell">OU</th>
            <th className="th">Account</th>
            <th className="th hidden lg:table-cell">Identity</th>
            <th className="th hidden md:table-cell">Last logon</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {users.map((u) => (
            <tr
              key={u.id}
              className="cursor-pointer hover:bg-slate-50"
              onClick={() => navigate(`/directory/users/${u.id}`)}
            >
              <td className="td font-mono text-xs">
                <Link to={`/directory/users/${u.id}`} onClick={(e) => e.stopPropagation()}>
                  {u.ad_username}
                </Link>
              </td>
              <td className="td font-medium text-slate-900">{u.name}</td>
              <td className="td hidden md:table-cell">{ouName(u.ou_id)}</td>
              <td className="td"><AccountState user={u} /></td>
              <td className="td hidden lg:table-cell"><Badge value={u.employment_status} /></td>
              <td className="td hidden md:table-cell">{formatDate(u.ad_last_logon_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function UsersTab() {
  const ous = useApi(() => api.directoryOUs(), []);
  const examples = useApi(() => api.directoryExamples(), []);
  const [filters, setFilters] = useState({ search: "", enabled: "", locked: "", privileged: "", ou_id: "" });
  const [offset, setOffset] = useState(0);
  const [nlInput, setNlInput] = useState("");
  const [nlQuery, setNlQuery] = useState<string | null>(null);

  const structured = useApi(
    () =>
      nlQuery
        ? Promise.resolve(null)
        : api.directoryUsers({ ...filters, limit: 25, offset } as Record<string, string | number>),
    [filters, offset, nlQuery],
  );
  const nl = useApi(
    () => (nlQuery ? api.directorySearch(nlQuery, offset) : Promise.resolve(null)),
    [nlQuery, offset],
  );

  const setFilter = (key: keyof typeof filters, value: string) => {
    setFilters((f) => ({ ...f, [key]: value }));
    setOffset(0);
  };
  const runNl = (q: string) => {
    setNlInput(q);
    setNlQuery(q);
    setOffset(0);
  };
  const submitNl = (e: FormEvent) => {
    e.preventDefault();
    if (nlInput.trim().length >= 3) runNl(nlInput.trim());
  };

  const active = nlQuery ? nl : structured;
  const pageData = nlQuery ? nl.data?.results : structured.data;

  return (
    <div className="space-y-4">
      <form onSubmit={submitNl} className="space-y-2" aria-label="Natural-language search">
        <label className="block text-sm font-medium text-slate-700" htmlFor="nl-query">
          Ask the directory
        </label>
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Sparkles className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              id="nl-query"
              className="input pl-9"
              placeholder="e.g. Find inactive Finance users"
              value={nlInput}
              maxLength={200}
              onChange={(e) => setNlInput(e.target.value)}
            />
          </div>
          <button type="submit" className="btn-primary">Search</button>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <span className="text-slate-500">Supported questions:</span>
          {examples.data?.map((ex) => (
            <button
              key={ex}
              type="button"
              className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-700 hover:bg-slate-200"
              onClick={() => runNl(ex)}
            >
              {ex}
            </button>
          ))}
        </div>
      </form>

      {nlQuery && nl.data && (
        <div className="flex items-center justify-between rounded-md bg-sky-50 p-3 text-sm text-sky-900">
          <span>
            Interpreted as: <strong>{nl.data.explanation}</strong>
          </span>
          <button className="inline-flex items-center gap-1 font-medium" onClick={() => setNlQuery(null)}>
            <X className="h-4 w-4" /> Clear
          </button>
        </div>
      )}

      {!nlQuery && (
        <div className="grid gap-3 md:grid-cols-5">
          <label className="relative md:col-span-2">
            <span className="sr-only">Filter by name or username</span>
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              className="input pl-9"
              placeholder="Name, username or email"
              value={filters.search}
              onChange={(e) => setFilter("search", e.target.value)}
            />
          </label>
          <select aria-label="Account enabled" className="input" value={filters.enabled} onChange={(e) => setFilter("enabled", e.target.value)}>
            <option value="">Enabled & disabled</option>
            <option value="true">Enabled only</option>
            <option value="false">Disabled only</option>
          </select>
          <select aria-label="Lock state" className="input" value={filters.locked} onChange={(e) => setFilter("locked", e.target.value)}>
            <option value="">Any lock state</option>
            <option value="true">Locked</option>
            <option value="false">Not locked</option>
          </select>
          <select aria-label="Organisational unit" className="input" value={filters.ou_id} onChange={(e) => setFilter("ou_id", e.target.value)}>
            <option value="">All OUs</option>
            {ous.data?.map((o) => (
              <option key={o.id} value={o.id}>{o.name}</option>
            ))}
          </select>
          <label className="flex items-center gap-2 text-sm text-slate-700 md:col-span-5">
            <input
              type="checkbox"
              checked={filters.privileged === "true"}
              onChange={(e) => setFilter("privileged", e.target.checked ? "true" : "")}
            />
            Only users with privileged group membership
          </label>
        </div>
      )}

      {active.error && <ErrorBanner message={active.error} />}
      {active.loading && !pageData && <Loading />}
      {pageData && pageData.items.length === 0 && <EmptyState message="No directory users match." />}
      {pageData && pageData.items.length > 0 && (
        <>
          <UserTable users={pageData.items} ous={ous.data ?? undefined} />
          <Pagination total={pageData.total} limit={25} offset={offset} onChange={setOffset} />
        </>
      )}
    </div>
  );
}

function GroupsTab() {
  const [privOnly, setPrivOnly] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const groups = useApi(() => api.directoryGroups(privOnly ? { privileged: true } : {}), [privOnly]);
  const members = useApi(
    () => (open ? api.directoryGroupMembers(open) : Promise.resolve(null)),
    [open],
  );
  return (
    <div className="space-y-3">
      <label className="flex items-center gap-2 text-sm text-slate-700">
        <input type="checkbox" checked={privOnly} onChange={(e) => setPrivOnly(e.target.checked)} />
        Privileged groups only
      </label>
      {groups.error && <ErrorBanner message={groups.error} />}
      {groups.loading && !groups.data && <Loading />}
      <ul className="divide-y divide-slate-100 rounded-md border border-slate-200">
        {groups.data?.map((g) => (
          <li key={g.id}>
            <button
              className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-slate-50"
              aria-expanded={open === g.id}
              onClick={() => setOpen(open === g.id ? null : g.id)}
            >
              <span className="flex items-center gap-2">
                {open === g.id ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                <span className="font-medium text-slate-900">{g.name}</span>
                <span className="text-slate-500">· {g.application_name}</span>
              </span>
              <span className="flex items-center gap-2">
                {g.privileged && <Badge value="privileged" />}
                <Badge value={g.risk_level} />
                <span className="w-20 text-right tabular-nums text-slate-600">{g.member_count} members</span>
              </span>
            </button>
            {open === g.id && (
              <div className="bg-slate-50 px-8 py-2 text-sm">
                {members.loading && <Loading />}
                {members.data?.length === 0 && <span className="text-slate-500">No active members.</span>}
                <ul className="space-y-1">
                  {members.data?.map((m) => (
                    <li key={m.employee_id} className="flex justify-between">
                      <Link className="text-sky-700 hover:underline" to={`/directory/users/${m.employee_id}`}>
                        {m.name} <span className="font-mono text-xs text-slate-500">{m.ad_username}</span>
                      </Link>
                      <span className="text-xs text-slate-500">since {formatDate(m.assigned_at)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function OUNode({ ou, all, depth }: { ou: OrgUnit; all: OrgUnit[]; depth: number }) {
  const children = all.filter((o) => o.parent_id === ou.id);
  return (
    <li>
      <div className="flex items-center justify-between py-1 text-sm" style={{ paddingLeft: depth * 20 }}>
        <span>
          <span className="font-medium text-slate-900">{ou.name}</span>{" "}
          <span className="font-mono text-xs text-slate-500">{ou.distinguished_name}</span>
        </span>
        <span className="tabular-nums text-slate-600">{ou.user_count} users</span>
      </div>
      {children.length > 0 && (
        <ul>
          {children.map((c) => (
            <OUNode key={c.id} ou={c} all={all} depth={depth + 1} />
          ))}
        </ul>
      )}
    </li>
  );
}

function OUsTab() {
  const { data, error, loading } = useApi(() => api.directoryOUs(), []);
  if (loading) return <Loading />;
  if (error) return <ErrorBanner message={error} />;
  const roots = data?.filter((o) => o.parent_id === null) ?? [];
  if (!roots.length) return <EmptyState message="No organisational units." />;
  return (
    <ul aria-label="Organisational unit tree">
      {roots.map((r) => (
        <OUNode key={r.id} ou={r} all={data!} depth={0} />
      ))}
    </ul>
  );
}

function InactiveTab() {
  const [days, setDays] = useState(90);
  const [offset, setOffset] = useState(0);
  const { data, error, loading } = useApi(() => api.directoryInactive(days, offset), [days, offset]);
  return (
    <div className="space-y-3">
      <label className="flex items-center gap-2 text-sm text-slate-700">
        Enabled accounts with no logon in the last
        <select
          className="input w-28"
          value={days}
          onChange={(e) => {
            setDays(Number(e.target.value));
            setOffset(0);
          }}
          aria-label="Inactivity window in days"
        >
          {[30, 60, 90, 180, 365].map((d) => (
            <option key={d} value={d}>{d} days</option>
          ))}
        </select>
      </label>
      {error && <ErrorBanner message={error} />}
      {loading && !data && <Loading />}
      {data && data.items.length === 0 && <EmptyState message="No inactive enabled accounts." />}
      {data && data.items.length > 0 && (
        <>
          <table className="min-w-full divide-y divide-slate-200">
            <thead>
              <tr>
                <th className="th">Username</th>
                <th className="th">Name</th>
                <th className="th">Identity</th>
                <th className="th">Days since logon</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.items.map((u) => (
                <tr key={u.id}>
                  <td className="td font-mono text-xs">
                    <Link className="text-sky-700 hover:underline" to={`/directory/users/${u.id}`}>{u.ad_username}</Link>
                  </td>
                  <td className="td">{u.name}</td>
                  <td className="td"><Badge value={u.employment_status} /></td>
                  <td className="td tabular-nums">{u.days_since_logon ?? "Never logged on"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination total={data.total} limit={25} offset={offset} onChange={setOffset} />
        </>
      )}
    </div>
  );
}

export function DirectoryPage() {
  const [tab, setTab] = useState<Tab>("users");
  return (
    <div className="space-y-6">
      <PageHeader
        title="Directory Management"
        description="Simulated Active Directory administration over the shared identity data."
      />
      <SimulatorBanner />
      <Card>
        <div role="tablist" className="mb-4 flex flex-wrap gap-1 border-b border-slate-200">
          {TABS.map(([key, label]) => (
            <button
              key={key}
              role="tab"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
              className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
                tab === key ? "border-sky-600 text-sky-700" : "border-transparent text-slate-500 hover:text-slate-700"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        {tab === "users" && <UsersTab />}
        {tab === "groups" && <GroupsTab />}
        {tab === "ous" && <OUsTab />}
        {tab === "inactive" && <InactiveTab />}
      </Card>
    </div>
  );
}

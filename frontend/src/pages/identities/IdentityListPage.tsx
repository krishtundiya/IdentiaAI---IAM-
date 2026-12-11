import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import { useAuth } from "../../auth/AuthContext";
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  Loading,
  PageHeader,
  Pagination,
} from "../../components/ui";

const PAGE_SIZE = 20;

export function IdentityListPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  // Dashboard links open this page pre-filtered (?status=active).
  const [params] = useSearchParams();
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [offset, setOffset] = useState(0);

  // Debounce typing so every keystroke does not hit the API.
  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(searchInput);
      setOffset(0);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);

  const departments = useApi(() => api.departments(), []);
  const list = useApi(
    () =>
      api.employees({
        search: search || undefined,
        department_id: departmentId || undefined,
        status: status || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    [search, departmentId, status, offset],
  );
  const deptName = (id: number) => departments.data?.find((d) => d.id === id)?.name ?? "—";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Identities"
        description="Synthetic workforce identities you are permitted to view."
        actions={
          can("employee:write") && (
            <Link to="/identities/new" className="btn-primary">
              <Plus className="h-4 w-4" /> New identity
            </Link>
          )
        }
      />
      <Card>
        <div className="mb-4 grid gap-3 md:grid-cols-[1fr_14rem_12rem]">
          <label className="relative block">
            <span className="sr-only">Search identities</span>
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              className="input pl-9"
              placeholder="Search name, email, employee # or AD username"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </label>
          <label>
            <span className="sr-only">Department</span>
            <select
              className="input"
              value={departmentId}
              onChange={(e) => {
                setDepartmentId(e.target.value);
                setOffset(0);
              }}
            >
              <option value="">All departments</option>
              {departments.data?.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span className="sr-only">Status</span>
            <select
              className="input"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setOffset(0);
              }}
            >
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="on_leave">On leave</option>
              <option value="inactive">Inactive</option>
              <option value="terminated">Terminated</option>
            </select>
          </label>
        </div>

        {list.error && <ErrorBanner message={list.error} onRetry={list.reload} />}
        {list.loading && !list.data && <Loading />}
        {list.data && list.data.items.length === 0 && (
          <EmptyState message="No identities match these filters." />
        )}
        {list.data && list.data.items.length > 0 && (
          <div className={`overflow-x-auto ${list.loading ? "opacity-60" : ""}`} tabIndex={0}>
            <table className="min-w-full divide-y divide-slate-200">
              <thead>
                <tr>
                  <th scope="col" className="th">Employee #</th>
                  <th scope="col" className="th">Name</th>
                  <th scope="col" className="th hidden lg:table-cell">Email</th>
                  <th scope="col" className="th">Department</th>
                  <th scope="col" className="th hidden md:table-cell">Title</th>
                  <th scope="col" className="th">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {list.data.items.map((e) => (
                  <tr
                    key={e.id}
                    className="cursor-pointer hover:bg-slate-50"
                    onClick={() => navigate(`/identities/${e.id}`)}
                  >
                    <td className="td font-mono text-xs">{e.employee_number}</td>
                    <td className="td font-medium text-slate-900">
                      <Link to={`/identities/${e.id}`} onClick={(ev) => ev.stopPropagation()}>
                        {e.name}
                      </Link>
                    </td>
                    <td className="td hidden lg:table-cell">{e.email}</td>
                    <td className="td">{deptName(e.department_id)}</td>
                    <td className="td hidden md:table-cell">{e.job_title}</td>
                    <td className="td">
                      <Badge value={e.employment_status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Pagination
              total={list.data.total}
              limit={PAGE_SIZE}
              offset={offset}
              onChange={setOffset}
            />
          </div>
        )}
      </Card>
    </div>
  );
}

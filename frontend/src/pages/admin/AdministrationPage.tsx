import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import { useApi } from "../../api/useApi";
import { Badge, Card, EmptyState, ErrorBanner, Loading, PageHeader, Pagination } from "../../components/ui";

const PAGE = 25;

/** Read-only view of who can sign in to IDENTIA AI (application users, not the workforce). */
export function AdministrationPage() {
  const [offset, setOffset] = useState(0);
  const { data, error, loading, reload } = useApi(() => api.adminUsers(PAGE, offset), [offset]);
  return (
    <div className="space-y-6">
      <PageHeader
        title="Administration"
        description="Application accounts that can sign in to IDENTIA AI. Accounts linked to a workforce identity stop working when that identity is deactivated, terminated or its directory account is disabled."
      />
      <Card title="Application users">
        {loading && !data ? (
          <Loading />
        ) : error ? (
          <ErrorBanner message={error} onRetry={reload} />
        ) : !data?.items.length ? (
          <EmptyState message="No application users." />
        ) : (
          <>
            <table className="min-w-full divide-y divide-slate-200" aria-label="Application users">
              <thead>
                <tr>
                  <th scope="col" className="th">Name</th>
                  <th scope="col" className="th">Email</th>
                  <th scope="col" className="th">Role</th>
                  <th scope="col" className="th">Linked identity</th>
                  <th scope="col" className="th">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((u) => (
                  <tr key={u.id}>
                    <td className="td font-medium">{u.full_name}</td>
                    <td className="td text-sm">{u.email}</td>
                    <td className="td text-sm">{u.role}</td>
                    <td className="td text-sm">
                      {u.employee_id ? (
                        <Link className="text-sky-700 hover:underline" to={`/identities/${u.employee_id}`}>
                          Identity #{u.employee_id}
                        </Link>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="td">
                      <Badge value={u.is_active ? "active" : "disabled"} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Pagination total={data.total} limit={PAGE} offset={offset} onChange={setOffset} />
          </>
        )}
      </Card>
      <p className="text-xs text-slate-500">
        Demo accounts are development-only and documented in docs/security.md. Creating or changing application
        accounts is outside the scope of this simulation.
      </p>
    </div>
  );
}

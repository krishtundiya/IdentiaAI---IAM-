import { ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  AppWindow,
  CheckSquare,
  ClipboardList,
  GitBranch,
  LifeBuoy,
  Plus,
  ShieldCheck,
  UserCheck,
  UserX,
  Users,
} from "lucide-react";
import { api } from "../api/client";
import { useApi } from "../api/useApi";
import { useAuth } from "../auth/AuthContext";
import { BarChart } from "../components/BarChart";
import { Badge, Card, EmptyState, ErrorBanner, Loading, PageHeader, Skeleton, StatCard } from "../components/ui";
import { formatDate, formatDateTime, humanize } from "../lib/format";

const icon = "h-4 w-4";

function SectionTitle({ children }: { children: ReactNode }) {
  return <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-600">{children}</h2>;
}

/** A short list of real records with a link to the full list. */
function QueueCard({
  title,
  to,
  linkLabel,
  loading,
  error,
  empty,
  children,
}: {
  title: string;
  to: string;
  linkLabel: string;
  loading: boolean;
  error: string | null;
  empty: boolean;
  children: ReactNode;
}) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white">
      <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-5 py-3">
        <h2 className="text-base font-semibold text-slate-900">{title}</h2>
        <Link to={to} className="text-sm font-medium text-sky-700 hover:underline">
          {linkLabel}
        </Link>
      </div>
      {loading ? (
        <Skeleton className="p-5" />
      ) : error ? (
        <div className="p-4">
          <ErrorBanner message={error} />
        </div>
      ) : empty ? (
        <EmptyState message="Nothing waiting here." />
      ) : (
        <ul className="divide-y divide-slate-100">{children}</ul>
      )}
    </section>
  );
}

function QueueRow({ to, title, detail, status }: { to: string; title: string; detail: string; status: ReactNode }) {
  return (
    <li>
      <Link to={to} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-slate-50">
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium text-slate-900">{title}</span>
          <span className="block truncate text-sm text-slate-600">{detail}</span>
        </span>
        <span className="shrink-0">{status}</span>
      </Link>
    </li>
  );
}

function ApprovalsQueue() {
  const q = useApi(() => api.accessRequests({ scope: "approvals", limit: 5 }), []);
  return (
    <QueueCard
      title="Awaiting my approval"
      to="/requests?tab=approvals"
      linkLabel={q.data && q.data.total > 5 ? `All ${q.data.total}` : "Open approvals"}
      loading={q.loading && !q.data}
      error={q.error}
      empty={!!q.data && q.data.items.length === 0}
    >
      {q.data?.items.map((r) => (
        <QueueRow
          key={r.id}
          to={`/requests/${r.id}`}
          title={`#${r.id} · ${r.employee_name} · ${r.group_name}`}
          detail={`${r.request_type === "revoke" ? "Removal" : "Access"} request · raised ${formatDate(r.created_at)}`}
          status={<Badge value={r.risk_level} />}
        />
      ))}
    </QueueCard>
  );
}

function FailedWorkflowsQueue() {
  const q = useApi(() => api.workflows({ status: "failed", limit: 5 }), []);
  return (
    <QueueCard
      title="Failed lifecycle workflows"
      to="/workflows?status=failed"
      linkLabel="Open workflows"
      loading={q.loading && !q.data}
      error={q.error}
      empty={!!q.data && q.data.items.length === 0}
    >
      {q.data?.items.map((w) => (
        <QueueRow
          key={w.id}
          to={`/workflows/${w.id}`}
          title={`${humanize(w.workflow_type)} #${w.id} · ${w.employee_name}`}
          detail={`${w.failed_steps} of ${w.steps_total} steps failed · started ${formatDate(w.created_at)}`}
          status={<Badge value={w.status} />}
        />
      ))}
    </QueueCard>
  );
}

function ReviewItemsQueue() {
  const q = useApi(() => api.myReviewItems(), []);
  return (
    <QueueCard
      title="Access reviews assigned to me"
      to="/governance"
      linkLabel="Open reviews"
      loading={q.loading && !q.data}
      error={q.error}
      empty={!!q.data && q.data.length === 0}
    >
      {q.data?.slice(0, 5).map((item) => (
        <QueueRow
          key={item.id}
          to={`/governance/campaigns/${item.campaign_id}`}
          title={`${item.employee_name} · ${item.group_name}`}
          detail={`${item.campaign_name} · due ${formatDate(item.due_date)}`}
          status={<Badge value={item.decision} />}
        />
      ))}
    </QueueCard>
  );
}

function StaffDashboard() {
  const { can } = useAuth();
  const { data, error, loading, reload } = useApi(() => api.dashboard(), []);
  if (loading && !data) return <Loading label="Loading dashboard..." />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data) return null;
  const m = data.metrics;
  return (
    <div className="space-y-8">
      <section className="space-y-3" aria-labelledby="queues">
        <SectionTitle>
          <span id="queues">Work queues</span>
        </SectionTitle>
        <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-5">
          <StatCard label="Awaiting my approval" value={m.pending_approvals} to="/requests?tab=approvals" icon={<CheckSquare className={icon} />} />
          <StatCard
            label="Pending requests"
            value={m.pending_access_requests}
            to={can("request:fulfil") ? "/requests?tab=all&status=pending" : undefined}
            hint="All stages, organisation-wide"
            icon={<ClipboardList className={icon} />}
          />
          <StatCard label="Open tickets" value={m.open_tickets} to="/tickets?open_only=1" hint="Open, in progress or escalated" icon={<LifeBuoy className={icon} />} />
          <StatCard
            label="Failed workflows"
            value={m.failed_workflows}
            to="/workflows?status=failed"
            tone={m.failed_workflows > 0 ? "attention" : "neutral"}
            icon={<GitBranch className={icon} />}
          />
          <StatCard
            label="High-risk identities"
            value={m.high_risk_identities}
            to="/analytics"
            hint="High or critical rule-based score"
            tone={m.high_risk_identities > 0 ? "attention" : "neutral"}
            icon={<AlertTriangle className={icon} />}
          />
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <ApprovalsQueue />
        <FailedWorkflowsQueue />
      </div>

      <section className="space-y-3" aria-labelledby="population">
        <SectionTitle>
          <span id="population">Identity population</span>
        </SectionTitle>
        <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
          <StatCard label="Total identities" value={m.total_identities} to="/identities" icon={<Users className={icon} />} />
          <StatCard label="Active" value={m.active_identities} to="/identities?status=active" icon={<UserCheck className={icon} />} />
          <StatCard label="Not active" value={m.inactive_identities} hint="Inactive, on leave or terminated" icon={<UserX className={icon} />} />
          <StatCard label="Applications" value={m.applications} hint="Active applications in the catalogue" to="/applications" icon={<AppWindow className={icon} />} />
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <BarChart title="Tickets by category" data={data.charts.ticket_categories} />
        <BarChart title="Identities by department" data={data.charts.department_identities} />
        <BarChart title="Identities by risk level (rule-based)" data={data.charts.risk_severity} />
        <BarChart title="Workflows by status" data={data.charts.workflow_statuses} />
      </div>

      {data.recent_activity && (
        <Card title="Recent audit activity">
          <ul className="divide-y divide-slate-100 text-sm">
            {data.recent_activity.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>
                  <Badge value={a.action} />{" "}
                  <span className="text-slate-700">{a.actor_name ?? "System"}</span>
                  <span className="text-slate-600">
                    {" "}
                    · {humanize(a.target_type)} #{a.target_id}
                  </span>
                </span>
                <time dateTime={a.created_at} className="text-xs text-slate-600">
                  {formatDateTime(a.created_at)}
                </time>
              </li>
            ))}
          </ul>
          <div className="mt-3">
            <Link to="/audit" className="text-sm font-medium text-sky-700 hover:underline">
              Open audit log
            </Link>
          </div>
        </Card>
      )}
    </div>
  );
}

/** The signed-in person's own identity: profile, access, requests and tickets. */
function MyIdentity({ employeeId }: { employeeId: number }) {
  const profile = useApi(() => api.myProfile(), []);
  const access = useApi(() => api.employeeAccess(employeeId), [employeeId]);
  const requests = useApi(() => api.accessRequests({ scope: "mine", limit: 5 }), []);
  const tickets = useApi(() => api.tickets({ limit: 5 }), []);
  const openTickets = useApi(() => api.tickets({ open_only: true, limit: 1 }).then((page) => page.total), []);
  const p = profile.data;
  const activeAccess = access.data?.filter((a) => a.status === "active") ?? [];

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-3">
        <section className="rounded-xl border border-slate-200 bg-white p-4">
          <h2 className="text-sm font-medium text-slate-600">Account</h2>
          {profile.loading && !p ? (
            <Skeleton lines={2} className="mt-3" />
          ) : profile.error ? (
            <ErrorBanner message={profile.error} />
          ) : p ? (
            <>
              <div className="mt-2">
                <Badge value={p.employment_status} />
              </div>
              <p className="mt-2 font-mono text-sm text-slate-700">
                {p.ad_username} · {p.employee_number}
              </p>
            </>
          ) : null}
        </section>
        <StatCard
          label="Applications I can use"
          value={access.data ? new Set(activeAccess.map((a) => a.application_id)).size : "…"}
          to={`/identities/${employeeId}`}
          hint={access.data ? `${activeAccess.length} active access ${activeAccess.length === 1 ? "group" : "groups"}` : undefined}
        />
        <StatCard
          label="My open help tickets"
          value={openTickets.data ?? "…"}
          to="/tickets?open_only=1"
          hint="Open, in progress or escalated"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white">
          <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-5 py-3">
            <h2 className="text-base font-semibold text-slate-900">My access</h2>
            <Link to={`/identities/${employeeId}`} className="text-sm font-medium text-sky-700 hover:underline">
              Full profile
            </Link>
          </div>
          {access.loading && !access.data ? (
            <Skeleton className="p-5" />
          ) : access.error ? (
            <div className="p-4">
              <ErrorBanner message={access.error} />
            </div>
          ) : activeAccess.length === 0 ? (
            <EmptyState message="You have no application access yet." />
          ) : (
            <div className="overflow-x-auto" tabIndex={0}>
              <table className="min-w-full divide-y divide-slate-200">
                <thead className="bg-slate-50">
                  <tr>
                    <th scope="col" className="th">Application</th>
                    <th scope="col" className="th">Access group</th>
                    <th scope="col" className="th">Risk</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {activeAccess.map((a) => (
                    <tr key={a.membership_id}>
                      <td className="td font-medium text-slate-900">{a.application_name}</td>
                      <td className="td">{a.group_name}</td>
                      <td className="td">
                        <Badge value={a.risk_level} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <div className="space-y-4">
          <QueueCard
            title="My access requests"
            to="/requests"
            linkLabel="All my requests"
            loading={requests.loading && !requests.data}
            error={requests.error}
            empty={!!requests.data && requests.data.items.length === 0}
          >
            {requests.data?.items.map((r) => (
              <QueueRow
                key={r.id}
                to={`/requests/${r.id}`}
                title={`#${r.id} · ${r.group_name}`}
                detail={r.status === "pending" && r.current_stage ? `Waiting on ${r.current_stage === "iam" ? "the IAM team" : "manager"} approval` : `Raised ${formatDate(r.created_at)}`}
                status={<Badge value={r.status} />}
              />
            ))}
          </QueueCard>
          <QueueCard
            title="My help tickets"
            to="/tickets"
            linkLabel="All my tickets"
            loading={tickets.loading && !tickets.data}
            error={tickets.error}
            empty={!!tickets.data && tickets.data.items.length === 0}
          >
            {tickets.data?.items.map((t) => (
              <QueueRow
                key={t.id}
                to={`/tickets/${t.id}`}
                title={t.short_description ?? humanize(t.category)}
                detail={t.ticket_number}
                status={<Badge value={t.status} />}
              />
            ))}
          </QueueCard>
        </div>
      </div>
    </div>
  );
}

function PersonalHome() {
  const { user, can } = useAuth();
  if (!user) return null;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-2">
        <Link to="/requests?new=1" className="btn-primary">
          <Plus className="h-4 w-4" aria-hidden /> Request access
        </Link>
        <Link to="/tickets?new=1" className="btn-secondary">
          <LifeBuoy className="h-4 w-4" aria-hidden /> Get help
        </Link>
      </div>
      {(can("request:approve") || can("certification:review")) && (
        <div className="grid gap-4 lg:grid-cols-2">
          {can("request:approve") && <ApprovalsQueue />}
          {can("certification:review") && <ReviewItemsQueue />}
        </div>
      )}
      {user.employee_id ? (
        <MyIdentity employeeId={user.employee_id} />
      ) : (
        <Card>
          <p className="flex items-start gap-3 text-sm text-slate-700">
            <ShieldCheck className="h-5 w-5 shrink-0 text-sky-700" aria-hidden />
            This account is not linked to an identity record, so there is no personal access to show.
          </p>
        </Card>
      )}
    </div>
  );
}

export function DashboardPage() {
  const { user, can } = useAuth();
  const staff = can("dashboard:view");
  return (
    <div className="space-y-6">
      <PageHeader
        title={staff ? "Dashboard" : `Welcome, ${user?.full_name ?? ""}`}
        description={
          staff
            ? "Live figures from the IDENTIA AI database (synthetic data). Each tile opens the list it counts."
            : "Your access, requests and help tickets. Organisation-wide metrics are available to IAM staff only."
        }
      />
      {staff ? <StaffDashboard /> : <PersonalHome />}
    </div>
  );
}

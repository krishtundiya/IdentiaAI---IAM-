import { Link } from "react-router-dom";
import {
  AlertTriangle,
  AppWindow,
  CheckSquare,
  ClipboardList,
  GitBranch,
  ShieldAlert,
  UserCheck,
  UserX,
  Users,
} from "lucide-react";
import { ReactNode } from "react";
import { api } from "../api/client";
import { useApi } from "../api/useApi";
import { useAuth } from "../auth/AuthContext";
import { BarChart } from "../components/BarChart";
import { Badge, Card, ErrorBanner, Loading, PageHeader } from "../components/ui";

function Metric({ label, value, icon }: { label: string; value: number; icon: ReactNode }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between text-slate-500">
        <span className="text-xs font-medium uppercase tracking-wider">{label}</span>
        {icon}
      </div>
      <div className="mt-2 text-3xl font-semibold tabular-nums text-slate-900">{value}</div>
    </div>
  );
}

function StaffDashboard() {
  const { data, error, loading, reload } = useApi(() => api.dashboard(), []);
  if (loading && !data) return <Loading label="Loading dashboard..." />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data) return null;
  const m = data.metrics;
  const icon = "h-4 w-4";
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-5">
        <Metric label="Total identities" value={m.total_identities} icon={<Users className={icon} />} />
        <Metric label="Active" value={m.active_identities} icon={<UserCheck className={icon} />} />
        <Metric label="Not active" value={m.inactive_identities} icon={<UserX className={icon} />} />
        <Metric label="Applications" value={m.applications} icon={<AppWindow className={icon} />} />
        <Metric
          label="Pending requests"
          value={m.pending_access_requests}
          icon={<ClipboardList className={icon} />}
        />
        <Metric
          label="Awaiting my approval"
          value={m.pending_approvals}
          icon={<CheckSquare className={icon} />}
        />
        <Metric label="Open tickets" value={m.open_tickets} icon={<ClipboardList className={icon} />} />
        <Metric
          label="Failed workflows"
          value={m.failed_workflows}
          icon={<GitBranch className={icon} />}
        />
        <Metric
          label="High-risk identities"
          value={m.high_risk_identities}
          icon={<AlertTriangle className={icon} />}
        />
      </div>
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
                  <span className="text-slate-600">
                    {a.target_type} #
                    {a.target_id}
                  </span>
                </span>
                <time className="text-xs text-slate-500">
                  {new Date(a.created_at).toLocaleString()}
                </time>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}

function PersonalHome() {
  const { user } = useAuth();
  return (
    <Card>
      <div className="flex items-start gap-3">
        <ShieldAlert className="h-6 w-6 text-sky-600" />
        <div className="text-sm text-slate-700">
          <p>
            Signed in as <strong>{user?.full_name}</strong> ({user?.role}). Organisation-wide
            metrics are available to IAM staff only.
          </p>
          {user?.employee_id && (
            <p className="mt-2">
              <Link className="font-medium text-sky-700 hover:underline" to={`/identities/${user.employee_id}`}>
                View my identity profile and access
              </Link>
            </p>
          )}
        </div>
      </div>
    </Card>
  );
}

export function DashboardPage() {
  const { can } = useAuth();
  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard"
        description="Live figures from the IDENTIA AI database (synthetic data)."
      />
      {can("dashboard:view") ? <StaffDashboard /> : <PersonalHome />}
    </div>
  );
}

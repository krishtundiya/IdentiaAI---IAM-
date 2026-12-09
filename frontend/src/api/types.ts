export type Role = "System Administrator" | "IAM Analyst" | "Manager" | "Employee";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  employee_id: number | null;
  is_active: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: User;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type EmploymentStatus = "active" | "on_leave" | "inactive" | "terminated";

export interface Employee {
  id: number;
  employee_number: string;
  name: string;
  email: string;
  job_title: string;
  department_id: number;
  manager_id: number | null;
  employment_status: EmploymentStatus;
  ad_username: string;
  ad_account_locked: boolean;
}

export interface EmployeeDetail extends Employee {
  department_name: string;
  manager_name: string | null;
  direct_report_count: number;
  created_at: string;
}

export interface Department {
  id: number;
  name: string;
  description: string | null;
}

export interface GroupMembership {
  membership_id: number;
  group_id: number;
  group_name: string;
  application_id: number;
  application_name: string;
  risk_level: string;
  status: string;
  assigned_at: string;
}

export interface RequestSummary {
  id: number;
  group_id: number;
  justification: string;
  status: string;
  created_at: string;
}

export interface TicketSummary {
  id: number;
  ticket_number: string;
  category: string;
  priority: string;
  status: string;
  created_at: string;
}

export interface HistoryEntry {
  id: number;
  action: string;
  actor_user_id: number | null;
  created_at: string;
  details: Record<string, unknown>;
}

export interface Bucket {
  label: string;
  count: number;
}

export interface DashboardSummary {
  metrics: {
    total_identities: number;
    active_identities: number;
    inactive_identities: number;
    applications: number;
    pending_access_requests: number;
    pending_approvals: number;
    open_tickets: number;
    failed_workflows: number;
    high_risk_identities: number;
  };
  charts: {
    ticket_categories: Bucket[];
    department_identities: Bucket[];
    risk_severity: Bucket[];
    workflow_statuses: Bucket[];
  };
  recent_activity: ActivityEntry[] | null;
}

export interface EmployeeInput {
  employee_number: string;
  name: string;
  email: string;
  job_title: string;
  department_id: number;
  manager_id: number | null;
  ad_username: string;
}

export interface ActivityEntry extends HistoryEntry {
  target_type: string;
  target_id: string;
}

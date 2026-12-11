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
  ad_account_enabled: boolean;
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
  group_name: string;
  application_name: string;
  request_type: string;
  justification: string;
  status: string;
  current_stage: string | null;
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
  actor_name?: string | null;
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

export interface DirectoryUser {
  id: number;
  employee_number: string;
  name: string;
  email: string;
  job_title: string;
  department_id: number;
  employment_status: EmploymentStatus;
  ad_username: string;
  ad_account_enabled: boolean;
  ad_account_locked: boolean;
  ad_must_change_password: boolean;
  ad_password_last_set: string | null;
  ad_last_logon_at: string | null;
  ou_id: number | null;
}

export interface DirectoryUserDetail extends DirectoryUser {
  ou_distinguished_name: string | null;
  department_name: string;
  privileged_group_count: number;
}

export interface InactiveAccount extends DirectoryUser {
  days_since_logon: number | null;
}

export interface OrgUnit {
  id: number;
  name: string;
  distinguished_name: string;
  parent_id: number | null;
  description: string | null;
  user_count: number;
}

export interface DirectoryGroup {
  id: number;
  name: string;
  application_id: number;
  application_name: string;
  risk_level: string;
  privileged: boolean;
  member_count: number;
}

export interface GroupMember {
  employee_id: number;
  name: string;
  ad_username: string;
  ad_account_enabled: boolean;
  employment_status: EmploymentStatus;
  assigned_at: string;
}

export interface NLSearchResult {
  intents: string[];
  filters: Record<string, unknown>;
  explanation: string;
  results: Page<DirectoryUser>;
}

export interface ResetPasswordResult {
  message: string;
  must_change_password: boolean;
  password_last_set: string;
}

// --- Phase 6: IAM tickets ------------------------------------------------------------

export interface Ticket {
  id: number;
  ticket_number: string;
  employee_id: number;
  short_description: string | null;
  category: string;
  priority: string;
  status: string;
  assigned_to_user_id: number | null;
  escalated_to_team: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface TicketComment {
  id: number;
  author_user_id: number | null;
  author_name: string | null;
  body: string;
  is_internal: boolean;
  created_at: string;
}

export interface TicketEvent {
  id: number;
  actor_user_id: number | null;
  event_type: string;
  from_value: string | null;
  to_value: string | null;
  note: string | null;
  created_at: string;
}

export interface TicketDetail extends Ticket {
  description: string;
  employee_name: string;
  employee_number: string;
  reported_by_user_id: number | null;
  reported_by_name: string | null;
  assigned_to_name: string | null;
  escalation_count: number;
  resolution_notes: string | null;
  closure_notes: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  allowed_transitions: string[];
  comments: TicketComment[];
  events: TicketEvent[];
}

export interface TicketMeta {
  categories: string[];
  priorities: string[];
  statuses: string[];
  escalation_teams: string[];
  assignees: { id: number; full_name: string; role: string }[];
  ai_provider: string;
}

export interface TicketAnalysis {
  category: string;
  affected_application: string | null;
  extracted_identifiers: { employee_numbers: string[]; emails: string[]; usernames: string[] };
  missing_information: string[];
  recommended_priority: string;
  troubleshooting_steps: string[];
  sop_references: { chunk_id: number; document_id: number; title: string }[];
  escalation_team: string;
  suggested_resolution_note: string;
  confidence: number;
  rationale: string;
}

export interface AIFeedback {
  decision: "accepted" | "edited" | "rejected";
  notes: string | null;
  edited_fields: Record<string, string>;
  applied_to_ticket: boolean;
  analyst_user_id: number | null;
  created_at: string;
}

export interface AIResult {
  id: number;
  provider: string;
  model_name: string | null;
  created_at: string;
  needs_human_review: boolean;
  fallback_reason: string | null;
  label: string;
  analysis: TicketAnalysis;
  feedback: AIFeedback | null;
}

export interface FeedbackInput {
  decision: "accepted" | "edited" | "rejected";
  notes?: string;
  edited_category?: string;
  edited_priority?: string;
  edited_escalation_team?: string;
  edited_resolution_note?: string;
  apply_to_ticket?: boolean;
}

// --- Phase 7: knowledge assistant --------------------------------------------------

export interface KnowledgeDocument {
  id: number;
  title: string;
  category: string;
  description: string | null;
  audience: "all" | "staff";
  source_type: string;
  file_type: string;
  original_filename: string | null;
  file_size: number | null;
  page_count: number | null;
  chunk_count: number;
  uploaded_by_name: string | null;
  created_at: string;
}

export interface KnowledgeChunk {
  id: number;
  chunk_index: number;
  page_number: number | null;
  section: string | null;
  content: string;
}

export interface KnowledgeDocumentDetail extends KnowledgeDocument {
  chunks: KnowledgeChunk[];
}

export interface KnowledgeSource {
  n: number;
  chunk_id: number;
  document_id: number;
  title: string;
  category: string;
  page_number: number | null;
  section: string | null;
  excerpt: string;
  score: number;
  cited: boolean;
}

export interface KnowledgeAnswer {
  question: string;
  answer: string;
  insufficient_evidence: boolean;
  provider: string;
  model_name: string | null;
  fallback_reason: string | null;
  label: string;
  sources: KnowledgeSource[];
}

export interface KnowledgeMeta {
  examples: string[];
  categories: string[];
  can_manage: boolean;
  can_read_internal: boolean;
  ai_provider: string;
  max_upload_mb: number;
  allowed_types: string[];
}

// --- Phase 8: JML workflows ----------------------------------------------------------

export interface WorkflowSummary {
  id: number;
  workflow_type: "joiner" | "mover" | "leaver";
  status: string;
  employee_id: number;
  employee_name: string;
  employee_number: string;
  initiated_by_name: string | null;
  reason: string | null;
  created_at: string;
  updated_at: string | null;
  completed_at: string | null;
  steps_total: number;
  steps_done: number;
  failed_steps: number;
}

export interface WorkflowStep {
  id: number;
  step_order: number;
  step_name: string;
  step_type: string;
  status: string;
  attempts: number;
  error_message: string | null;
  group_id: number | null;
  access_request_id: number | null;
  result: Record<string, unknown> | null;
  can_retry: boolean;
  started_at: string | null;
  completed_at: string | null;
}

export interface GroupRef {
  group_id: number;
  group_name: string;
  application: string;
  risk_level: string;
}

export interface AccessDifference {
  retain: GroupRef[];
  remove: GroupRef[];
  request: GroupRef[];
  review: GroupRef[];
  target_roles: string[];
}

export interface WorkflowOutcome {
  granted: string[];
  revoked: string[];
  already_in_place: string[];
  failed: { step: string; error: string | null }[];
  not_provisioned: { step: string; reason: string | null }[];
}

export interface WorkflowDetail extends WorkflowSummary {
  params: Record<string, unknown>;
  report: {
    difference?: AccessDifference;
    outcome?: WorkflowOutcome;
    identity?: { employment_status: string; ad_account_enabled: boolean; active_groups: number };
  };
  steps: WorkflowStep[];
}

export interface Connector {
  application_id: number;
  name: string;
  status: "online" | "offline";
}

export interface JoinerInput {
  employee_number: string;
  name: string;
  email: string;
  job_title: string;
  department_id: number;
  manager_id: number | null;
  ad_username: string;
  start_date: string;
  reason: string;
  additional_group_ids: number[];
}

export interface MoverInput {
  employee_id: number;
  department_id: number;
  job_title?: string;
  manager_id: number | null;
  reason: string;
}

// --- Access requests & RBAC (Phase 9) -------------------------------------------------
export type AccessRequestStatus =
  | "pending"
  | "approved"
  | "rejected"
  | "cancelled"
  | "fulfilled"
  | "provisioning_failed"
  | "policy_blocked";

export interface AccessRequestSummary {
  id: number;
  employee_id: number;
  employee_name: string;
  employee_number: string;
  group_id: number;
  group_name: string;
  application_name: string;
  risk_level: string;
  privileged: boolean;
  request_type: "grant" | "revoke";
  status: AccessRequestStatus;
  current_stage: "manager" | "iam" | null;
  required_stages: number;
  justification: string;
  requested_by_name: string | null;
  created_at: string;
  updated_at: string | null;
  provisioned_at: string | null;
}

export interface ApprovalEntry {
  stage: string;
  decision: string;
  comments: string | null;
  approver_name: string | null;
  decided_at: string;
}

export interface PolicyCheck {
  check: string;
  passed: boolean;
  detail: string;
}

export interface AccessRequestDetail extends AccessRequestSummary {
  approvals: ApprovalEntry[];
  provisioning_error: string | null;
  policy_checks: PolicyCheck[] | null;
  workflow_id: number | null;
  can_decide: boolean;
  can_cancel: boolean;
  can_provision: boolean;
}

export interface AccessRequestInput {
  employee_id?: number;
  group_id: number;
  request_type: "grant" | "revoke";
  justification: string;
}

export interface CatalogGroup {
  group_id: number;
  group_name: string;
  application: string;
  application_id: number;
  risk_level: string;
  description: string | null;
}

/** Application catalogue (IAM staff): groups with entitlements and current holder counts. */
export interface CatalogApplication {
  id: number;
  name: string;
  application_type: string;
  description: string | null;
  is_active: boolean;
  connector_status: string;
  groups: {
    id: number;
    name: string;
    description: string | null;
    risk_level: string;
    holders: number;
    entitlements: { name: string; risk_level: string }[];
  }[];
}

export interface RoleInfo {
  id: number;
  name: string;
  description: string | null;
  departments: string[];
  groups: GroupRef[];
}

export interface EffectiveGroup extends GroupRef {
  basis: "role" | "approved_request" | "unexplained";
  roles: string[];
  entitlements: string[];
}

export interface EffectiveAccess {
  employee_id: number;
  employee_name: string;
  department: string | null;
  department_roles: string[];
  assigned_roles: { role_id: number; name: string; reason: string | null; assigned_at: string }[];
  actual: EffectiveGroup[];
  missing: (GroupRef & { roles: string[] })[];
  excess: EffectiveGroup[];
  sod_conflicts: { rule: string; severity: string; entitlements: (string | null)[] }[];
}

export interface ExcessiveAccessRow extends GroupRef {
  employee_id: number;
  employee_name: string;
  employee_number: string;
  department: string | null;
  employment_status: string;
  reason: string;
}

// --- Access governance (Phase 10) -----------------------------------------------------
export type ReviewDecision = "pending" | "retain" | "revoke" | "investigate";

export interface CampaignSummary {
  id: number;
  name: string;
  description: string | null;
  status: "active" | "completed" | "cancelled";
  start_date: string;
  due_date: string;
  scope_type: "all" | "department" | "application" | "privileged";
  scope_id: number | null;
  scope_label: string;
  reviewer_strategy: "manager" | "fixed";
  created_by_name: string | null;
  created_at: string | null;
  completed_at: string | null;
  overdue: boolean;
  total: number;
  pending: number;
  investigate: number;
  retain: number;
  revoke: number;
  completed: number;
  percent_complete: number;
  revocations: { fulfilled: number; awaiting_provisioning: number; policy_blocked: number };
}

export interface CampaignDetail extends CampaignSummary {
  reviewers: { reviewer_user_id: number; reviewer_name: string; total: number; completed: number }[];
  can_manage: boolean;
}

export interface CampaignInput {
  name: string;
  description?: string;
  start_date?: string;
  due_date: string;
  scope_type: CampaignSummary["scope_type"];
  scope_id?: number;
  reviewer_strategy: "manager" | "fixed";
  fallback_reviewer_user_id: number;
}

export interface ReviewItem {
  id: number;
  campaign_id: number;
  employee_id: number;
  employee_name: string;
  employee_number: string;
  department: string | null;
  employment_status: string;
  group_id: number;
  group_name: string;
  application: string;
  risk_level: string;
  basis: "role" | "approved_request" | "unexplained" | null;
  reviewer_user_id: number;
  reviewer_name: string | null;
  decision: ReviewDecision;
  comments: string | null;
  decided_at: string | null;
  decided_by_name: string | null;
  access_request_id: number | null;
  remediation_status: string | null;
  sod_rules: string[];
  can_decide: boolean;
}

export interface MyReviewItem extends ReviewItem {
  campaign_name: string;
  due_date: string;
}

export interface Reviewer {
  id: number;
  full_name: string;
  role: string;
}

export interface SodRule {
  id: number;
  name: string;
  description: string | null;
  severity: "low" | "medium" | "high" | "critical";
  remediation: string | null;
  is_active: boolean;
  entitlement_a_id: number;
  entitlement_b_id: number;
  entitlement_a: string;
  entitlement_b: string;
  open_conflicts: number;
}

export interface SodRuleInput {
  name: string;
  entitlement_a_id: number;
  entitlement_b_id: number;
  severity: SodRule["severity"];
  description?: string;
  remediation?: string;
}

export interface EntitlementInfo {
  id: number;
  name: string;
  risk_level: string;
  description: string | null;
  groups: string[];
}

export interface GroupVia {
  group_id: number;
  group_name: string;
  application: string;
}

export interface SodConflict {
  id: number;
  status: "open" | "investigating" | "risk_accepted" | "resolved";
  status_note: string | null;
  detected_at: string;
  last_seen_at: string | null;
  resolved_at: string | null;
  updated_by_name: string | null;
  rule_id: number;
  rule_name: string;
  severity: string;
  entitlement_a: string;
  entitlement_b: string;
  employee_id: number;
  employee_name: string;
  employee_number: string;
  department: string | null;
  employment_status: string;
  via_a: GroupVia[];
  via_b: GroupVia[];
  explanation: string;
  remediation: string;
}

// --- Security analytics (Phase 11) --------------------------------------------------------

export type RiskLevel = "none" | "low" | "medium" | "high" | "critical";

export interface EvidenceItem {
  source: string;
  id: number;
  [key: string]: unknown;
}

export interface RiskFinding {
  id: number;
  employee_id: number;
  employee_name: string;
  employee_number: string;
  rule_id: string;
  rule_name: string;
  category: string;
  severity: string;
  points: number;
  summary: string;
  evidence: EvidenceItem[];
  rule_description: string | null;
  recommendation: string | null;
  status: "open" | "investigating" | "dismissed" | "resolved";
  status_note: string | null;
  first_detected_at: string;
  last_seen_at: string;
  resolved_at: string | null;
  updated_by_name: string | null;
}

export interface IdentityRisk {
  employee_id: number;
  employee_name: string;
  employee_number: string;
  department: string | null;
  employment_status: string;
  score: number;
  level: RiskLevel;
  top_severity: string;
  rule_ids: string[];
  categories: string[];
  open_findings: number;
}

export interface IdentityRiskDetail extends Omit<IdentityRisk, "top_severity" | "rule_ids" | "categories" | "open_findings"> {
  raw_points: number;
  breakdown: { rule_id: string; rule_name: string; points: number }[];
  findings: RiskFinding[];
  disclaimer: string;
}

export interface RiskOverview {
  as_of: string;
  identities_flagged: number;
  identities_total: number;
  by_level: Record<string, number>;
  by_category: Record<string, number>;
  by_rule: Record<string, number>;
  by_status: Record<string, number>;
  top_identities: IdentityRisk[];
  disclaimer: string;
}

export interface RiskRule {
  id: string;
  name: string;
  category: string;
  severity: string;
  points: string;
  description: string;
  recommendation: string;
}

export interface RiskRuleCatalogue {
  rules: RiskRule[];
  config: Record<string, number | number[]>;
  scoring: string;
  disclaimer: string;
}

export interface RiskSummary {
  employee_id: number;
  summary: string;
  cited_rules: string[];
  provider: string;
  model_name: string | null;
  fallback_reason: string | null;
  score: number;
  level: RiskLevel;
  disclaimer: string;
}

// --- Audit & reports (Phase 12) -----------------------------------------------------------

export interface AuditEntry {
  id: number;
  created_at: string;
  actor_user_id: number | null;
  actor_name: string | null;
  actor_email: string | null;
  actor_role: string | null;
  action: string;
  result: "success" | "failure" | "denied";
  target_type: string;
  target_id: string;
  employee_id: number | null;
  employee_name: string | null;
  employee_number: string | null;
  related_type: string | null;
  related_id: string | null;
  before: unknown;
  after: unknown;
  details: Record<string, unknown> | null;
}

export interface AuditEntryDetail extends AuditEntry {
  entity_history: AuditEntry[];
  related_history: AuditEntry[];
}

export interface AuditFacets {
  actions: string[];
  target_types: string[];
  results: string[];
  related_types: string[];
  actors: { id: number; name: string; email: string }[];
}

export type AuditFilters = Partial<{
  q: string;
  action: string;
  actor_user_id: string;
  target_type: string;
  target_id: string;
  employee_id: string;
  result: string;
  related_type: string;
  related_id: string;
  date_from: string;
  date_to: string;
}>;

export interface ReportColumn {
  key: string;
  label: string;
}

export interface ReportInfo {
  id: string;
  title: string;
  description: string;
  columns: ReportColumn[];
  filters: string[];
  status_options: string[];
  date_label: string | null;
  notes: string[];
  scope: string;
}

export interface ReportResult {
  id: string;
  title: string;
  description: string;
  scope: string;
  columns: ReportColumn[];
  generated_at: string;
  total: number;
  rows: Record<string, unknown>[];
  limit: number;
  offset: number;
}

export type ReportFilters = Partial<{ department_id: string; status: string; date_from: string; date_to: string }>;

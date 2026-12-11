import type {
  AIResult,
  AccessDifference,
  AccessRequestDetail,
  AccessRequestInput,
  AccessRequestSummary,
  AuditEntry,
  AuditEntryDetail,
  AuditFacets,
  AuditFilters,
  CampaignDetail,
  CampaignInput,
  CampaignSummary,
  CatalogApplication,
  CatalogGroup,
  Connector,
  DashboardSummary,
  Department,
  DirectoryGroup,
  DirectoryUser,
  DirectoryUserDetail,
  EffectiveAccess,
  Employee,
  EmployeeDetail,
  EmployeeInput,
  EntitlementInfo,
  ExcessiveAccessRow,
  FeedbackInput,
  GroupMember,
  GroupMembership,
  HistoryEntry,
  IdentityRisk,
  IdentityRiskDetail,
  InactiveAccount,
  JoinerInput,
  KnowledgeAnswer,
  KnowledgeDocument,
  KnowledgeDocumentDetail,
  KnowledgeMeta,
  MoverInput,
  MyReviewItem,
  NLSearchResult,
  OrgUnit,
  Page,
  ReportFilters,
  ReportInfo,
  ReportResult,
  RequestSummary,
  ResetPasswordResult,
  ReviewItem,
  Reviewer,
  RiskFinding,
  RiskOverview,
  RiskRuleCatalogue,
  RiskSummary,
  RoleInfo,
  SodConflict,
  SodRule,
  SodRuleInput,
  Ticket,
  TicketDetail,
  TicketMeta,
  TicketSummary,
  TokenResponse,
  User,
  WorkflowDetail,
  WorkflowSummary,
} from "./types";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1";

export interface HealthResponse {
  status: string;
  app: string;
  environment: string;
  database: string;
  ai_provider: string;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

let authToken: string | null = null;
let onUnauthorized: (() => void) | null = null;

export function setAuthToken(token: string | null) {
  authToken = token;
}

export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  // FormData sets its own multipart boundary; everything else is JSON.
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type"))
    headers.set("Content-Type", "application/json");
  if (authToken) headers.set("Authorization", `Bearer ${authToken}`);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Cannot reach the IDENTIA AI backend. Is it running?");
  }
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && authToken && onUnauthorized) onUnauthorized();
    const detail = body?.details?.[0];
    const message =
      detail && detail.loc
        ? `${String(detail.loc[detail.loc.length - 1])}: ${detail.msg}`
        : (body?.message ?? `Request failed (${response.status})`);
    throw new ApiError(response.status, message);
  }
  return body as T;
}

/** Authenticated file download (e.g. CSV exports). */
async function download(path: string, filename: string): Promise<void> {
  const headers = new Headers();
  if (authToken) headers.set("Authorization", `Bearer ${authToken}`);
  const response = await fetch(`${API_BASE_URL}${path}`, { headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(response.status, body?.message ?? `Download failed (${response.status})`);
  }
  const url = URL.createObjectURL(await response.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

const post = <T>(path: string, data?: unknown) =>
  request<T>(path, { method: "POST", body: data === undefined ? undefined : JSON.stringify(data) });

export function query(params: Record<string, string | number | boolean | null | undefined>) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

export const api = {
  health: () => request<HealthResponse>("/health"),
  login: (email: string, password: string) =>
    post<TokenResponse>("/auth/login", { email, password }),
  logout: () => post<void>("/auth/logout"),
  me: () => request<User>("/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    post<TokenResponse>("/auth/change-password", { current_password, new_password }),
  updateAppUser: (id: number, change: { is_active?: boolean; role?: string; reason: string }) =>
    request<User>(`/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(change) }),
  resetAppUserPassword: (id: number, reason: string) =>
    post<{ temporary_password: string }>(`/admin/users/${id}/reset-password`, { reason }),
  applications: () => request<CatalogApplication[]>("/rbac/applications"),
  adminUsers: (limit: number, offset: number) => request<Page<User>>(`/admin/users${query({ limit, offset })}`),
  dashboard: () => request<DashboardSummary>("/dashboard/summary"),
  departments: () => request<Department[]>("/departments"),
  employees: (params: Record<string, string | number | undefined>) =>
    request<Page<Employee>>(`/employees${query(params)}`),
  myProfile: () => request<EmployeeDetail>("/employees/me"),
  employee: (id: number) => request<EmployeeDetail>(`/employees/${id}`),
  employeeAccess: (id: number) => request<GroupMembership[]>(`/employees/${id}/access`),
  employeeRequests: (id: number) => request<RequestSummary[]>(`/employees/${id}/requests`),
  employeeTickets: (id: number) => request<TicketSummary[]>(`/employees/${id}/tickets`),
  employeeHistory: (id: number) => request<HistoryEntry[]>(`/employees/${id}/history`),
  createEmployee: (data: EmployeeInput) => post<Employee>("/employees", data),
  updateEmployee: (id: number, data: Partial<EmployeeInput>) =>
    request<Employee>(`/employees/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deactivateEmployee: (id: number, reason: string) =>
    post<Employee>(`/employees/${id}/deactivate`, { reason }),
  activateEmployee: (id: number, reason: string) =>
    post<Employee>(`/employees/${id}/activate`, { reason }),

  // --- Simulated directory -----------------------------------------------------------
  directoryUsers: (params: Record<string, string | number | boolean | undefined>) =>
    request<Page<DirectoryUser>>(`/directory/users${query(params)}`),
  directoryUser: (id: number) => request<DirectoryUserDetail>(`/directory/users/${id}`),
  directorySearch: (q: string, offset = 0) =>
    post<NLSearchResult>(`/directory/search${query({ limit: 25, offset })}`, { query: q }),
  directoryExamples: () => request<string[]>("/directory/search/examples"),
  directoryInactive: (days: number, offset = 0) =>
    request<Page<InactiveAccount>>(`/directory/inactive${query({ days, offset, limit: 25 })}`),
  directoryOUs: () => request<OrgUnit[]>("/directory/ous"),
  directoryGroups: (params: Record<string, string | boolean | undefined> = {}) =>
    request<DirectoryGroup[]>(`/directory/groups${query(params)}`),
  directoryGroupMembers: (id: number) => request<GroupMember[]>(`/directory/groups/${id}/members`),
  directoryAction: (
    id: number,
    action: "enable" | "disable" | "lock" | "unlock",
    reason: string,
    override = false,
  ) =>
    post<DirectoryUserDetail>(
      `/directory/users/${id}/${action}`,
      action === "enable" ? { reason, override } : { reason },
    ),
  directoryResetPassword: (id: number, reason: string) =>
    post<ResetPasswordResult>(`/directory/users/${id}/reset-password`, { reason }),
  directoryUpdateUser: (id: number, data: { job_title?: string; ou_id?: number }) =>
    request<DirectoryUserDetail>(`/directory/users/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  directoryGroupHistory: (id: number) =>
    request<HistoryEntry[]>(`/directory/users/${id}/group-history`),
  directoryAddGroup: (
    id: number,
    data: { group_id: number; reason: string; access_request_id?: number },
  ) => post<{ membership_id: number; status: string }>(`/directory/users/${id}/groups`, data),
  directoryRemoveGroup: (id: number, groupId: number, reason: string) =>
    post<void>(`/directory/users/${id}/groups/${groupId}/remove`, { reason }),

  // --- IAM tickets --------------------------------------------------------------------
  ticketMeta: () => request<TicketMeta>("/tickets/meta"),
  tickets: (params: Record<string, string | number | boolean | undefined>) =>
    request<Page<Ticket>>(`/tickets${query(params)}`),
  ticket: (id: number) => request<TicketDetail>(`/tickets/${id}`),
  createTicket: (data: {
    employee_id?: number;
    short_description: string;
    description: string;
    category?: string;
    priority?: string;
  }) => post<TicketDetail>("/tickets", data),
  updateTicket: (id: number, data: { short_description?: string; category?: string; priority?: string }) =>
    request<TicketDetail>(`/tickets/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  ticketStatus: (
    id: number,
    data: { status: string; note?: string; resolution_notes?: string; closure_notes?: string },
  ) => post<TicketDetail>(`/tickets/${id}/status`, data),
  ticketAssign: (id: number, userId: number | null) =>
    post<TicketDetail>(`/tickets/${id}/assign`, { user_id: userId }),
  ticketEscalate: (id: number, team: string, reason: string) =>
    post<TicketDetail>(`/tickets/${id}/escalate`, { team, reason }),
  ticketComment: (id: number, body: string, internal: boolean) =>
    post<TicketDetail>(`/tickets/${id}/comments`, { body, internal }),
  ticketAnalyze: (id: number) => post<AIResult>(`/tickets/${id}/analyze`),
  ticketAIResults: (id: number) => request<AIResult[]>(`/tickets/${id}/ai-results`),
  ticketFeedback: (id: number, resultId: number, data: FeedbackInput) =>
    post<AIResult>(`/tickets/${id}/ai-results/${resultId}/feedback`, data),

  // --- Knowledge assistant ------------------------------------------------------------
  knowledgeMeta: () => request<KnowledgeMeta>("/knowledge/meta"),
  knowledgeDocuments: (params: { search?: string; category?: string } = {}) =>
    request<KnowledgeDocument[]>(`/knowledge/documents${query(params)}`),
  knowledgeDocument: (id: number) => request<KnowledgeDocumentDetail>(`/knowledge/documents/${id}`),
  knowledgeUpload: (form: FormData) =>
    request<KnowledgeDocument>("/knowledge/documents", { method: "POST", body: form }),
  knowledgeDelete: (id: number) =>
    request<void>(`/knowledge/documents/${id}`, { method: "DELETE" }),
  knowledgeAsk: (question: string) => post<KnowledgeAnswer>("/knowledge/ask", { question }),

  // --- JML workflows ------------------------------------------------------------------
  workflows: (params: Record<string, string | number | undefined>) =>
    request<Page<WorkflowSummary>>(`/workflows${query(params)}`),
  workflow: (id: number) => request<WorkflowDetail>(`/workflows/${id}`),
  startJoiner: (data: JoinerInput) => post<WorkflowDetail>("/workflows/joiner", data),
  moverPreview: (data: MoverInput) => post<AccessDifference>("/workflows/mover/preview", data),
  startMover: (data: MoverInput) => post<WorkflowDetail>("/workflows/mover", data),
  startLeaver: (data: { employee_id: number; termination_date: string; reason: string }) =>
    post<WorkflowDetail>("/workflows/leaver", data),
  retryStep: (id: number, stepId: number) =>
    post<WorkflowDetail>(`/workflows/${id}/steps/${stepId}/retry`),
  resumeWorkflow: (id: number) => post<WorkflowDetail>(`/workflows/${id}/resume`),
  cancelWorkflow: (id: number, reason: string) =>
    post<WorkflowDetail>(`/workflows/${id}/cancel`, { reason }),
  connectors: () => request<Connector[]>("/workflows/connectors"),
  setConnector: (appId: number, status: "online" | "offline") =>
    post<Connector>(`/workflows/connectors/${appId}`, { status }),

  // --- Access requests & RBAC ---------------------------------------------------------
  accessRequests: (params: Record<string, string | number | undefined>) =>
    request<Page<AccessRequestSummary>>(`/access-requests${query(params)}`),
  accessRequest: (id: number) => request<AccessRequestDetail>(`/access-requests/${id}`),
  createAccessRequest: (data: AccessRequestInput) =>
    post<AccessRequestDetail>("/access-requests", data),
  decideAccessRequest: (id: number, decision: "approved" | "rejected", comments: string) =>
    post<AccessRequestDetail>(`/access-requests/${id}/decision`, { decision, comments }),
  cancelAccessRequest: (id: number, reason: string) =>
    post<AccessRequestDetail>(`/access-requests/${id}/cancel`, { reason }),
  provisionAccessRequest: (id: number) =>
    post<AccessRequestDetail>(`/access-requests/${id}/provision`),
  roles: () => request<RoleInfo[]>("/rbac/roles"),
  requestableGroups: () => request<CatalogGroup[]>("/rbac/groups"),
  effectiveAccess: (employeeId: number) =>
    request<EffectiveAccess>(`/rbac/employees/${employeeId}/effective-access`),
  assignRole: (employeeId: number, roleId: number, reason: string) =>
    post<void>(`/rbac/employees/${employeeId}/roles`, { role_id: roleId, reason }),
  removeRole: (employeeId: number, roleId: number, reason: string) =>
    request<void>(`/rbac/employees/${employeeId}/roles/${roleId}${query({ reason })}`, {
      method: "DELETE",
    }),
  excessiveAccess: (highRiskOnly: boolean) =>
    request<ExcessiveAccessRow[]>(`/rbac/excessive-access${query({ high_risk_only: String(highRiskOnly) })}`),

  // --- Access governance ----------------------------------------------------------------
  campaigns: () => request<CampaignSummary[]>("/certifications"),
  campaign: (id: number) => request<CampaignDetail>(`/certifications/${id}`),
  createCampaign: (data: CampaignInput) => post<CampaignDetail>("/certifications", data),
  campaignItems: (id: number, params: { decision?: string; mine?: boolean } = {}) =>
    request<ReviewItem[]>(`/certifications/${id}/items${query(params)}`),
  myReviewItems: () => request<MyReviewItem[]>("/certifications/my-items"),
  reviewers: () => request<Reviewer[]>("/certifications/reviewers"),
  decideReviewItem: (campaignId: number, itemId: number, decision: string, comments: string) =>
    post<ReviewItem>(`/certifications/${campaignId}/items/${itemId}/decision`, { decision, comments }),
  remediateCampaign: (id: number) => post<Record<string, number>>(`/certifications/${id}/remediate`),
  cancelCampaign: (id: number, reason: string) =>
    post<CampaignDetail>(`/certifications/${id}/cancel`, { reason }),
  exportCampaign: (id: number) => download(`/certifications/${id}/export`, `certification-${id}.csv`),
  sodRules: () => request<SodRule[]>("/sod/rules"),
  sodEntitlements: () => request<EntitlementInfo[]>("/sod/entitlements"),
  createSodRule: (data: SodRuleInput) => post<SodRule>("/sod/rules", data),
  updateSodRule: (id: number, data: Partial<Pick<SodRule, "is_active" | "severity" | "description" | "remediation">>) =>
    request<SodRule>(`/sod/rules/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  sodConflicts: (params: { status?: string; rule_id?: number } = {}) =>
    request<{ disclaimer: string; items: SodConflict[] }>(`/sod/conflicts${query(params)}`),
  setSodConflictStatus: (id: number, status: string, note: string) =>
    post<SodConflict>(`/sod/conflicts/${id}/status`, { status, note }),

  // --- Security analytics -------------------------------------------------------------
  riskOverview: () => request<RiskOverview>("/analytics/overview"),
  riskRules: () => request<RiskRuleCatalogue>("/analytics/rules"),
  riskIdentities: (params: { level?: string; category?: string } = {}) =>
    request<IdentityRisk[]>(`/analytics/identities${query(params)}`),
  riskIdentity: (employeeId: number) =>
    request<IdentityRiskDetail>(`/analytics/identities/${employeeId}`),
  riskSummary: (employeeId: number) =>
    post<RiskSummary>(`/analytics/identities/${employeeId}/summary`),
  riskFindings: (params: { rule_id?: string; status?: string; severity?: string } = {}) =>
    request<RiskFinding[]>(`/analytics/findings${query(params)}`),
  setRiskFindingStatus: (id: number, status: "open" | "investigating" | "dismissed", note: string) =>
    post<RiskFinding>(`/analytics/findings/${id}/status`, { status, note }),

  // --- Audit & reports ----------------------------------------------------------------
  auditLogs: (filters: AuditFilters, limit: number, offset: number) =>
    request<Page<AuditEntry>>(`/audit-logs${query({ ...filters, limit, offset })}`),
  auditLog: (id: number) => request<AuditEntryDetail>(`/audit-logs/${id}`),
  auditFacets: () => request<AuditFacets>("/audit-logs/facets"),
  exportAuditLogs: (filters: AuditFilters) => download(`/audit-logs/export${query(filters)}`, "audit-log.csv"),
  reports: () => request<ReportInfo[]>("/reports"),
  report: (id: string, filters: ReportFilters, limit: number, offset: number) =>
    request<ReportResult>(`/reports/${id}${query({ ...filters, limit, offset })}`),
  exportReport: (id: string, filters: ReportFilters) =>
    download(`/reports/${id}/export${query(filters)}`, `${id}.csv`),
};

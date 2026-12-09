import type {
  DashboardSummary,
  Department,
  Employee,
  EmployeeDetail,
  EmployeeInput,
  GroupMembership,
  HistoryEntry,
  Page,
  RequestSummary,
  TicketSummary,
  TokenResponse,
  User,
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
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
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
};

/** Kept for backwards compatibility with the Phase 1 health check. */
export const fetchHealth = api.health;

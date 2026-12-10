import type { Role } from "../api/types";

/**
 * UI-only mirror of backend/app/core/permissions.py, used to hide controls a user
 * cannot use. The backend enforces every permission regardless of what the UI shows.
 */
export type Permission =
  | "employee:read_all"
  | "employee:write"
  | "directory:manage"
  | "ticket:process"
  | "audit:view"
  | "user:admin"
  | "dashboard:view"
  | "workflow:manage"
  | "simulation:control"
  | "request:approve"
  | "request:fulfil"
  | "certification:manage"
  | "certification:review"
  | "policy:manage"
  | "security:analytics"
  | "report:view"
  | "report:view_all";

const STAFF: Permission[] = [
  "employee:read_all",
  "employee:write",
  "directory:manage",
  "ticket:process",
  "dashboard:view",
  "workflow:manage",
  "request:approve",
  "request:fulfil",
  "certification:manage",
  "certification:review",
  "security:analytics",
  "report:view",
  "report:view_all",
];

const ROLE_PERMISSIONS: Record<Role, Permission[]> = {
  Employee: [],
  Manager: ["request:approve", "certification:review", "report:view"],
  "IAM Analyst": STAFF,
  "System Administrator": [...STAFF, "audit:view", "user:admin", "simulation:control", "policy:manage"],
};

export function can(role: Role | undefined, permission: Permission): boolean {
  return !!role && (ROLE_PERMISSIONS[role] ?? []).includes(permission);
}

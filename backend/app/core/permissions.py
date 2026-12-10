"""Role and permission definitions. The single source of truth for RBAC policy."""

from enum import StrEnum


class Role(StrEnum):
    SYSTEM_ADMIN = "System Administrator"
    IAM_ANALYST = "IAM Analyst"
    MANAGER = "Manager"
    EMPLOYEE = "Employee"


class Permission(StrEnum):
    EMPLOYEE_READ_SELF = "employee:read_self"
    EMPLOYEE_READ_REPORTS = "employee:read_reports"
    EMPLOYEE_READ_ALL = "employee:read_all"
    EMPLOYEE_WRITE = "employee:write"
    DIRECTORY_MANAGE = "directory:manage"
    TICKET_SUBMIT = "ticket:submit"
    TICKET_PROCESS = "ticket:process"
    REQUEST_APPROVE_STANDARD = "request:approve_standard"
    REQUEST_APPROVE_PRIVILEGED = "request:approve_privileged"
    POLICY_MANAGE = "policy:manage"
    AUDIT_VIEW = "audit:view"
    USER_ADMIN = "user:admin"
    DASHBOARD_VIEW = "dashboard:view"
    # Re-enable a directory account whose identity is not active (break-glass).
    DIRECTORY_OVERRIDE = "directory:override"
    # Knowledge base: everyone can ask; internal SOPs are staff-only; only admins manage.
    KNOWLEDGE_READ_INTERNAL = "knowledge:read_internal"
    KNOWLEDGE_MANAGE = "knowledge:manage"
    # JML workflows; switching simulated connectors on/off is an admin-only simulator control.
    WORKFLOW_MANAGE = "workflow:manage"
    SIMULATION_CONTROL = "simulation:control"
    # Access requests: everyone may request (within scope); IAM staff run provisioning.
    REQUEST_SUBMIT = "request:submit"
    REQUEST_FULFIL = "request:fulfil"
    # Governance: IAM staff run certification campaigns and SoD investigations. Reviewing an
    # item needs no permission, only an assignment. SoD rules use POLICY_MANAGE (admin).
    CERTIFICATION_MANAGE = "certification:manage"
    # Identity risk analytics (scores, findings, triage, AI explanations).
    SECURITY_ANALYTICS = "security:analytics"
    # Reports: managers get team-scoped reports (their direct reports only); IAM staff get
    # every report across the organisation. The audit log itself stays AUDIT_VIEW (admin).
    REPORT_VIEW = "report:view"
    REPORT_VIEW_ALL = "report:view_all"


_EMPLOYEE = {
    Permission.EMPLOYEE_READ_SELF,
    Permission.TICKET_SUBMIT,
    Permission.REQUEST_SUBMIT,
}
_MANAGER = _EMPLOYEE | {
    Permission.EMPLOYEE_READ_REPORTS,
    Permission.REQUEST_APPROVE_STANDARD,
    Permission.REPORT_VIEW,
}
_ANALYST = _EMPLOYEE | {
    Permission.EMPLOYEE_READ_ALL,
    Permission.EMPLOYEE_WRITE,
    Permission.DIRECTORY_MANAGE,
    Permission.TICKET_PROCESS,
    Permission.REQUEST_APPROVE_STANDARD,
    Permission.REQUEST_APPROVE_PRIVILEGED,
    Permission.DASHBOARD_VIEW,
    Permission.KNOWLEDGE_READ_INTERNAL,
    Permission.WORKFLOW_MANAGE,
    Permission.REQUEST_FULFIL,
    Permission.CERTIFICATION_MANAGE,
    Permission.SECURITY_ANALYTICS,
    Permission.REPORT_VIEW,
    Permission.REPORT_VIEW_ALL,
}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.EMPLOYEE: frozenset(_EMPLOYEE),
    Role.MANAGER: frozenset(_MANAGER),
    Role.IAM_ANALYST: frozenset(_ANALYST),
    Role.SYSTEM_ADMIN: frozenset(_ANALYST | {
        Permission.POLICY_MANAGE,
        Permission.AUDIT_VIEW,
        Permission.USER_ADMIN,
        Permission.DIRECTORY_OVERRIDE,
        Permission.KNOWLEDGE_MANAGE,
        Permission.SIMULATION_CONTROL,
    }),
}


def role_has_permission(role: str, permission: Permission) -> bool:
    try:
        return permission in ROLE_PERMISSIONS[Role(role)]
    except (ValueError, KeyError):
        return False  # Unknown role string => no permissions (fail closed).

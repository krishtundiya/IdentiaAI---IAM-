"""Operational reports and CSV exports.

Each report is a deterministic query over live data. Access is role-restricted:
- IAM staff (`report:view_all`) can run every report across the organisation.
- Managers (`report:view`) can run only the employee reports marked `team`, and every row
  is filtered to identities they may see (themselves and their direct reports). The filter
  runs on the server for both the JSON view and the CSV export, so an export never holds
  more than the screen.
Builders return rows with hidden keys (`_employee_id`, `_department_id`, `_status`,
`_date`) that drive scoping and the common filters; those keys are never returned.
"""

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.permissions import Permission, role_has_permission
from app.models import (
    AccessGroup,
    AccessRequest,
    AccessReviewCampaign,
    Application,
    AppUser,
    AuditLog,
    Employee,
    EmployeeGroup,
    RiskEvent,
    SodConflict,
    SodRule,
    Ticket,
    Workflow,
    WorkflowStep,
)
from app.services import certification_service as cert
from app.services import rbac_service, risk_service, sod_service
from app.services.audit_service import record_audit
from app.services.employee_service import _scope_filter
from app.services.export_util import to_csv

EXPORT_LIMIT = 10_000
PRIVILEGED = ("high", "critical")
OPEN_REQUEST_STATUSES = ("pending", "approved", "provisioning_failed")

Builder = Callable[[Session, AppUser, dict], list[dict]]


@dataclass(frozen=True)
class ReportSpec:
    id: str
    title: str
    description: str
    columns: list[tuple[str, str]]
    build: Builder
    team: bool = False  # managers may run it, scoped to their reports
    filters: tuple[str, ...] = ()
    status_options: tuple[str, ...] = ()
    date_label: str | None = None
    notes: list[str] = field(default_factory=list)


def _d(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _users(db: Session) -> dict[int, str]:
    return dict(db.execute(select(AppUser.id, AppUser.full_name)).all())


def _emp_cols(e: Employee) -> dict:
    return {"employee_number": e.employee_number, "employee_name": e.name,
            "department": e.department.name if e.department else None,
            "employment_status": e.employment_status,
            "_employee_id": e.id, "_department_id": e.department_id}


def _employees(db: Session, user: AppUser) -> list[Employee]:
    stmt = _scope_filter(user, select(Employee)).options(
        selectinload(Employee.department), selectinload(Employee.manager))
    return list(db.scalars(stmt.order_by(Employee.employee_number)))


# --- builders -----------------------------------------------------------------------------

def _identity_inventory(db, user, _p):
    emps = _employees(db, user)
    counts = Counter()
    privileged = Counter()
    for eid, risk in db.execute(
            select(EmployeeGroup.employee_id, AccessGroup.risk_level)
            .join(AccessGroup, AccessGroup.id == EmployeeGroup.group_id)
            .where(EmployeeGroup.status == "active")):
        counts[eid] += 1
        privileged[eid] += risk in PRIVILEGED
    return [{**_emp_cols(e), "email": e.email, "job_title": e.job_title,
             "manager": e.manager.name if e.manager else None, "ad_username": e.ad_username,
             "account_enabled": e.ad_account_enabled, "account_locked": e.ad_account_locked,
             "last_logon": e.ad_last_logon_at, "active_groups": counts[e.id],
             "privileged_groups": privileged[e.id], "_status": e.employment_status,
             "_date": _d(e.created_at)} for e in emps]


def _application_access(db, _user, _p):
    members: dict[int, Counter] = {}
    for gid, emp_status in db.execute(
            select(EmployeeGroup.group_id, Employee.employment_status)
            .join(Employee, Employee.id == EmployeeGroup.employee_id)
            .where(EmployeeGroup.status == "active")):
        members.setdefault(gid, Counter())[emp_status] += 1
    rows = []
    for g, app in db.execute(select(AccessGroup, Application)
                             .join(Application, Application.id == AccessGroup.application_id)
                             .order_by(Application.name, AccessGroup.name)):
        c = members.get(g.id, Counter())
        rows.append({"application": app.name, "application_type": app.application_type,
                     "connector_status": app.connector_status, "group_name": g.name,
                     "risk_level": g.risk_level, "active_members": sum(c.values()),
                     "members_not_active": sum(v for k, v in c.items() if k != "active"),
                     "_status": g.risk_level})
    return rows


def _group_membership(db, user, _p):
    emps = {e.id: e for e in _employees(db, user)}
    basis = rbac_service.membership_basis(db, list(emps.values()))
    rows = []
    for m, g, app in db.execute(
            select(EmployeeGroup, AccessGroup, Application)
            .join(AccessGroup, AccessGroup.id == EmployeeGroup.group_id)
            .join(Application, Application.id == AccessGroup.application_id)
            .where(EmployeeGroup.status == "active",
                   EmployeeGroup.employee_id.in_(emps.keys() or {0}))
            .order_by(Application.name, AccessGroup.name, EmployeeGroup.employee_id)):
        e = emps[m.employee_id]
        rows.append({**_emp_cols(e), "application": app.name, "group_name": g.name,
                     "risk_level": g.risk_level,
                     "basis": basis.get((e.id, g.id), "unexplained"),
                     "assigned_at": m.assigned_at, "_status": g.risk_level,
                     "_date": _d(m.assigned_at)})
    return rows


def _pending_requests(db, user, _p):
    emps = {e.id: e for e in _employees(db, user)}
    users = _users(db)
    now = datetime.now(UTC)
    rows = []
    for r, g, app in db.execute(
            select(AccessRequest, AccessGroup, Application)
            .join(AccessGroup, AccessGroup.id == AccessRequest.group_id)
            .join(Application, Application.id == AccessGroup.application_id)
            .where(AccessRequest.status.in_(OPEN_REQUEST_STATUSES),
                   AccessRequest.employee_id.in_(emps.keys() or {0}))
            .order_by(AccessRequest.created_at)):
        created = _d(r.created_at)
        rows.append({"request_id": r.id, "request_type": r.request_type,
                     **_emp_cols(emps[r.employee_id]), "application": app.name,
                     "group_name": g.name, "risk_level": g.risk_level, "status": r.status,
                     "current_stage": r.current_stage, "requested_by": users.get(r.requested_by),
                     "created_at": created, "age_days": (now - created).days if created else None,
                     "provisioning_error": r.provisioning_error, "_status": r.status,
                     "_date": created})
    return rows


def _provisioning_failures(db, _user, _p):
    """Every recorded failure (from the audit trail), with what has happened since."""
    emps = {e.id: e for e in db.scalars(select(Employee).options(
        selectinload(Employee.department)))}
    groups = {g.id: (g, a) for g, a in db.execute(
        select(AccessGroup, Application).join(Application))}
    rows = []
    for log in db.scalars(select(AuditLog).where(AuditLog.action.in_(
            ("workflow_step_failed", "access_request_provisioning_failed")))
            .order_by(AuditLog.created_at)):
        d = json.loads(log.details_json or "{}")
        emp = emps.get(log.employee_id)
        if log.action == "workflow_step_failed":
            wf = db.get(Workflow, int(log.related_id)) if log.related_id else None
            step = db.scalar(select(WorkflowStep).where(
                WorkflowStep.workflow_id == wf.id, WorkflowStep.step_name == d.get("step"))) \
                if wf else None
            g = groups.get(step.group_id) if step and step.group_id else None
            source, ref = "JML workflow", f"workflow {log.related_id}: {d.get('step')}"
            current = step.status if step else (wf.status if wf else None)
        else:
            req = db.get(AccessRequest, int(log.target_id))
            g = groups.get(req.group_id) if req else None
            source, ref = "Access request", f"request {log.target_id} ({d.get('request_type')})"
            current = req.status if req else None
        rows.append({"occurred_at": _d(log.created_at), "source": source, "reference": ref,
                     **(_emp_cols(emp) if emp else {}),
                     "application": g[1].name if g else None,
                     "group_name": g[0].name if g else None, "error": d.get("error"),
                     "current_status": current,
                     "resolved": current in ("completed", "fulfilled", "skipped"),
                     "audit_id": log.id, "_status": current, "_date": _d(log.created_at)})
    return rows


def _ticket_status(db, _user, p):
    stmt = select(Ticket.category, Ticket.status, Ticket.priority, Ticket.created_at)
    if p.get("date_from"):
        stmt = stmt.where(Ticket.created_at >= _start(p["date_from"]))
    if p.get("date_to"):
        stmt = stmt.where(Ticket.created_at < _start(p["date_to"] + timedelta(days=1)))
    by: dict[str, Counter] = {}
    high: Counter = Counter()
    for cat, st, prio, _created in db.execute(stmt):
        by.setdefault(cat, Counter())[st] += 1
        high[cat] += prio in ("high", "critical")
    statuses = ["open", "in_progress", "pending_info", "escalated", "resolved", "closed"]
    rows = []
    for cat in sorted(by):
        c = by[cat]
        rows.append({"category": cat, **{s: c.get(s, 0) for s in statuses},
                     "other": sum(v for k, v in c.items() if k not in statuses),
                     "total": sum(c.values()),
                     "open_total": sum(v for k, v in c.items() if k not in ("resolved", "closed")),
                     "high_priority": high[cat]})
    return rows


def _review_completion(db, _user, _p):
    rows = []
    for c in db.scalars(select(AccessReviewCampaign).order_by(AccessReviewCampaign.start_date)):
        s = cert.summary(db, c)
        rows.append({"campaign_id": c.id, "campaign": c.name, "status": s["status"],
                     "scope": s["scope_label"], "start_date": c.start_date,
                     "due_date": c.due_date, "overdue": s["overdue"], "total_items": s["total"],
                     "completed": s["completed"], "percent_complete": s["percent_complete"],
                     "pending": s["pending"], "investigate": s["investigate"],
                     "retain": s["retain"], "revoke": s["revoke"],
                     "revocations_fulfilled": s["revocations"]["fulfilled"],
                     "revocations_awaiting": s["revocations"]["awaiting_provisioning"],
                     "completed_at": c.completed_at, "_status": s["status"],
                     "_date": datetime.combine(c.start_date, time.min, tzinfo=UTC)})
    return rows


def _sod_conflicts(db, user, _p):
    sod_service.scan(db, user)  # current, not stale
    users = _users(db)
    rows = []
    for c, r, e in db.execute(
            select(SodConflict, SodRule, Employee)
            .join(SodRule, SodRule.id == SodConflict.rule_id)
            .join(Employee, Employee.id == SodConflict.employee_id)
            .options(selectinload(Employee.department))
            .order_by(SodConflict.detected_at)):
        rows.append({"conflict_id": c.id, "rule": r.name, "severity": r.severity,
                     **_emp_cols(e), "status": c.status, "status_note": c.status_note,
                     "updated_by": users.get(c.updated_by_user_id),
                     "detected_at": _d(c.detected_at), "last_seen_at": _d(c.last_seen_at),
                     "resolved_at": _d(c.resolved_at), "_status": c.status,
                     "_date": _d(c.detected_at)})
    return rows


def _risk_events(db, user, _p):
    risk_service.sync(db, user)
    emps = {e.id: e for e in db.scalars(select(Employee).options(
        selectinload(Employee.department)))}
    rows = []
    for f in risk_service.findings(db, status_="all"):
        rows.append({"source": "rule finding", "reference": f"{f['rule_id']} #{f['id']}",
                     **_emp_cols(emps[f["employee_id"]]), "category": f["category"],
                     "severity": f["severity"], "points": f["points"], "status": f["status"],
                     "detected_at": _d(f["first_detected_at"]), "summary": f["summary"],
                     "_status": f["status"], "_date": _d(f["first_detected_at"])})
    for ev in db.scalars(select(RiskEvent).order_by(RiskEvent.created_at)):
        rows.append({"source": "synthetic signal", "reference": f"risk event #{ev.id}",
                     **_emp_cols(emps[ev.employee_id]), "category": ev.event_type,
                     "severity": ev.severity, "points": None, "status": "recorded",
                     "detected_at": _d(ev.created_at), "summary": ev.description,
                     "_status": "recorded", "_date": _d(ev.created_at)})
    return rows


def _jml_workflows(db, _user, _p):
    emps = {e.id: e for e in db.scalars(select(Employee).options(
        selectinload(Employee.department)))}
    users = _users(db)
    steps: dict[int, Counter] = {}
    for wid, st in db.execute(select(WorkflowStep.workflow_id, WorkflowStep.status)):
        steps.setdefault(wid, Counter())[st] += 1
    rows = []
    for wf in db.scalars(select(Workflow).order_by(Workflow.created_at)):
        c = steps.get(wf.id, Counter())
        rows.append({"workflow_id": wf.id, "workflow_type": wf.workflow_type,
                     **_emp_cols(emps[wf.employee_id]), "status": wf.status,
                     "initiated_by": users.get(wf.initiated_by), "reason": wf.reason,
                     "steps_total": sum(c.values()), "steps_completed": c.get("completed", 0),
                     "steps_failed": c.get("failed", 0), "created_at": _d(wf.created_at),
                     "completed_at": _d(wf.completed_at), "_status": wf.status,
                     "_date": _d(wf.created_at)})
    return rows


EMP = [("employee_number", "Employee number"), ("employee_name", "Employee"),
       ("department", "Department"), ("employment_status", "Employment status")]

REPORTS: dict[str, ReportSpec] = {r.id: r for r in [
    ReportSpec("identity_inventory", "Identity inventory",
               "Every workforce identity with directory account state and access totals.",
               EMP + [("email", "Email"), ("job_title", "Job title"), ("manager", "Manager"),
                      ("ad_username", "Directory username"),
                      ("account_enabled", "Account enabled"),
                      ("account_locked", "Account locked"), ("last_logon", "Last logon"),
                      ("active_groups", "Active groups"),
                      ("privileged_groups", "Privileged groups")],
               _identity_inventory, team=True, filters=("department_id", "status"),
               status_options=("active", "on_leave", "inactive", "terminated")),
    ReportSpec("application_access", "Application access inventory",
               "Each application group with its risk level and active members.",
               [("application", "Application"), ("application_type", "Type"),
                ("connector_status", "Connector"), ("group_name", "Group"),
                ("risk_level", "Risk level"), ("active_members", "Active members"),
                ("members_not_active", "Members not active (leavers etc.)")],
               _application_access, filters=("status",),
               status_options=("low", "medium", "high", "critical"),
               notes=["Status filter = group risk level."]),
    ReportSpec("group_membership", "Group membership",
               "Active memberships with the reason each is held (role, approved request, "
               "or unexplained).",
               EMP + [("application", "Application"), ("group_name", "Group"),
                      ("risk_level", "Risk level"), ("basis", "Basis"),
                      ("assigned_at", "Assigned")],
               _group_membership, team=True,
               filters=("department_id", "status", "date_from", "date_to"),
               status_options=("low", "medium", "high", "critical"), date_label="Assigned",
               notes=["Status filter = group risk level."]),
    ReportSpec("pending_access_requests", "Pending access requests",
               "Requests waiting for approval or provisioning, oldest first.",
               [("request_id", "Request"), ("request_type", "Type")] + EMP
               + [("application", "Application"), ("group_name", "Group"),
                  ("risk_level", "Risk level"), ("status", "Status"),
                  ("current_stage", "Waiting on"), ("requested_by", "Requested by"),
                  ("created_at", "Created"), ("age_days", "Age (days)"),
                  ("provisioning_error", "Provisioning error")],
               _pending_requests, team=True,
               filters=("department_id", "status", "date_from", "date_to"),
               status_options=OPEN_REQUEST_STATUSES, date_label="Created"),
    ReportSpec("provisioning_failures", "Provisioning failures",
               "Every recorded provisioning failure (workflow steps and access requests) "
               "and its current status.",
               [("occurred_at", "Failed at"), ("source", "Source"), ("reference", "Reference")]
               + EMP + [("application", "Application"), ("group_name", "Group"),
                        ("error", "Error"), ("current_status", "Current status"),
                        ("resolved", "Resolved since"), ("audit_id", "Audit entry")],
               _provisioning_failures, filters=("department_id", "date_from", "date_to"),
               date_label="Failed"),
    ReportSpec("ticket_status", "Tickets by category and status",
               "Ticket counts per category and status.",
               [("category", "Category"), ("open", "Open"), ("in_progress", "In progress"),
                ("pending_info", "Pending info"), ("escalated", "Escalated"),
                ("resolved", "Resolved"), ("closed", "Closed"), ("other", "Other"),
                ("open_total", "Not yet resolved"), ("high_priority", "High/critical priority"),
                ("total", "Total")],
               _ticket_status, filters=("date_from", "date_to"), date_label="Created"),
    ReportSpec("access_review_completion", "Access review completion",
               "Certification campaigns with progress, decisions and revocation status.",
               [("campaign_id", "Campaign"), ("campaign", "Name"), ("status", "Status"),
                ("scope", "Scope"), ("start_date", "Start"), ("due_date", "Due"),
                ("overdue", "Overdue"), ("total_items", "Items"), ("completed", "Decided"),
                ("percent_complete", "% complete"), ("pending", "Pending"),
                ("investigate", "Investigating"), ("retain", "Retained"),
                ("revoke", "Revoked"), ("revocations_fulfilled", "Revocations done"),
                ("revocations_awaiting", "Revocations awaiting"),
                ("completed_at", "Completed at")],
               _review_completion, filters=("status", "date_from", "date_to"),
               status_options=("active", "completed", "cancelled"), date_label="Started"),
    ReportSpec("sod_conflicts", "SoD conflicts",
               "Segregation-of-duties conflicts detected from actual access, with triage "
               "status. Rules are demonstrative, not a compliance determination.",
               [("conflict_id", "Conflict"), ("rule", "Rule"), ("severity", "Severity")] + EMP
               + [("status", "Status"), ("status_note", "Note"), ("updated_by", "Updated by"),
                  ("detected_at", "Detected"), ("last_seen_at", "Last seen"),
                  ("resolved_at", "Resolved")],
               _sod_conflicts, filters=("department_id", "status", "date_from", "date_to"),
               status_options=("open", "investigating", "risk_accepted", "resolved"),
               date_label="Detected"),
    ReportSpec("risk_events", "Risk events",
               "Rule-based risk findings (Phase 11) and recorded synthetic risk signals.",
               [("source", "Source"), ("reference", "Reference")] + EMP
               + [("category", "Category / event"), ("severity", "Severity"),
                  ("points", "Points"), ("status", "Status"), ("detected_at", "Detected"),
                  ("summary", "Summary")],
               _risk_events, filters=("department_id", "status", "date_from", "date_to"),
               status_options=("open", "investigating", "dismissed", "resolved", "recorded"),
               date_label="Detected"),
    ReportSpec("jml_workflows", "JML workflows",
               "Joiner, mover and leaver workflows with step outcomes.",
               [("workflow_id", "Workflow"), ("workflow_type", "Type")] + EMP
               + [("status", "Status"), ("initiated_by", "Initiated by"), ("reason", "Reason"),
                  ("steps_total", "Steps"), ("steps_completed", "Completed"),
                  ("steps_failed", "Failed"), ("created_at", "Started"),
                  ("completed_at", "Completed")],
               _jml_workflows, filters=("department_id", "status", "date_from", "date_to"),
               status_options=("pending", "in_progress", "completed", "failed", "cancelled"),
               date_label="Started"),
]}


# --- access, filtering, output ---------------------------------------------------------------

def can_view_all(user: AppUser) -> bool:
    return role_has_permission(user.role, Permission.REPORT_VIEW_ALL)


def catalogue(user: AppUser) -> list[dict]:
    full = can_view_all(user)
    return [{"id": r.id, "title": r.title, "description": r.description,
             "columns": [{"key": k, "label": v} for k, v in r.columns],
             "filters": list(r.filters), "status_options": list(r.status_options),
             "date_label": r.date_label, "notes": r.notes,
             "scope": "organisation" if full else "your team"}
            for r in REPORTS.values() if full or r.team]


def get_spec(user: AppUser, report_id: str) -> ReportSpec:
    spec = REPORTS.get(report_id)
    # Unknown and not-permitted reports look the same, so the catalogue isn't leaked.
    if spec is None or not (can_view_all(user) or spec.team):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found.")
    return spec


def _start(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=UTC)


def rows(db: Session, user: AppUser, spec: ReportSpec, params: dict) -> list[dict]:
    data = spec.build(db, user, params)
    if not can_view_all(user):
        # Defence in depth: team reports already query only in-scope identities.
        allowed = set(db.scalars(_scope_filter(user, select(Employee.id))))
        data = [r for r in data if r.get("_employee_id") in allowed]
    if "department_id" in spec.filters and params.get("department_id"):
        data = [r for r in data if r.get("_department_id") == params["department_id"]]
    if "status" in spec.filters and params.get("status"):
        data = [r for r in data if r.get("_status") == params["status"]]
    if spec.date_label and spec.id != "ticket_status":
        lo = _start(params["date_from"]) if params.get("date_from") else None
        hi = _start(params["date_to"] + timedelta(days=1)) if params.get("date_to") else None
        if lo or hi:
            data = [r for r in data if r.get("_date") and (not lo or r["_date"] >= lo)
                    and (not hi or r["_date"] < hi)]
    keys = [k for k, _ in spec.columns]
    return [{k: r.get(k) for k in keys} for r in data]


def run(db: Session, user: AppUser, report_id: str, params: dict, limit: int,
        offset: int) -> dict:
    spec = get_spec(user, report_id)
    data = rows(db, user, spec, params)
    return {"id": spec.id, "title": spec.title, "description": spec.description,
            "scope": "organisation" if can_view_all(user) else "your team",
            "columns": [{"key": k, "label": v} for k, v in spec.columns],
            "generated_at": datetime.now(UTC), "total": len(data),
            "rows": data[offset:offset + limit], "limit": limit, "offset": offset}


def export(db: Session, user: AppUser, report_id: str, params: dict) -> tuple[str, str]:
    spec = get_spec(user, report_id)
    data = rows(db, user, spec, params)
    if len(data) > EXPORT_LIMIT:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Too many rows; narrow the filters before exporting.")
    body = to_csv(spec.columns, data)
    record_audit(db, actor_user_id=user.id, action="report_exported", target_type="report",
                 target_id=spec.id,
                 details={"rows": len(data), "scope": "organisation" if can_view_all(user)
                          else "team", "filters": {k: v for k, v in params.items() if v}})
    db.commit()
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    return body, f"{spec.id}-{stamp}.csv"


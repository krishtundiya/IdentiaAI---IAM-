"""Deterministic identity risk rules.

Every rule reads stored data only (employees, memberships, sign-in events, access requests,
workflow steps, audit logs, synthetic risk signals) relative to an `as_of` time, so the
same data and the same `as_of` always give the same findings and scores.

Each finding lists its evidence as references to stored records ({"source": table,
"id": primary key, ...}) so every point of a score can be traced back.

Scoring: an identity's score is the sum of the points of its triggered rules, capped at
100. Levels: 0 none, 1-24 low, 25-49 medium, 50-74 high, 75-100 critical.
"""

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AccessGroup,
    AccessRequest,
    Application,
    AuditLog,
    Employee,
    EmployeeGroup,
    RiskEvent,
    SignInEvent,
    Workflow,
    WorkflowStep,
)

PRIVILEGED = ("high", "critical")


@dataclass(frozen=True)
class RuleSpec:
    id: str
    name: str
    category: str
    severity: str
    points: str  # human-readable points formula (documentation)
    description: str
    recommendation: str


# Thresholds are configuration: change them here and the documentation endpoint reflects it.
CONFIG = {
    "inactive_days": 90,
    "failed_login_threshold": 5,
    "failed_login_window_hours": 24,
    "lookback_days": 30,
    "new_location_recent_days": 14,
    "new_location_baseline_days": 90,
    "new_location_min_baseline": 3,
    "impossible_travel_minutes": 60,
    "business_hours_utc": (7, 19),  # [start, end) on weekdays
    "outstanding_request_days": 3,
}

RULES: dict[str, RuleSpec] = {r.id: r for r in [
    RuleSpec("INACTIVE_ACCOUNT", "Inactive account", "Inactive identity", "medium", "15",
             f"Active identity with an enabled directory account and no sign-in for more than "
             f"{CONFIG['inactive_days']} days.",
             "Confirm with the manager whether the account is still needed; disable it if not."),
    RuleSpec("ORPHANED_ACCESS", "Orphaned account or access", "Orphaned account", "high", "35",
             "Identity is inactive or terminated but still has an enabled directory account or "
             "active group memberships.",
             "Disable the account and revoke remaining access (run or retry the leaver "
             "workflow); check recent activity for misuse."),
    RuleSpec("EXCESSIVE_ACCESS", "Unexplained access", "Excessive permissions", "medium",
             "10 per membership, max 30",
             "Active identity holds group memberships not explained by a role or a fulfilled "
             "access request. High severity if any of them is privileged.",
             "Review in a certification campaign; revoke access without a business reason."),
    RuleSpec("PRIVILEGED_ACCESS", "Privileged access", "Privileged access", "low",
             "10 per privileged group, max 20",
             "Identity holds high- or critical-risk (administrator) group memberships.",
             "Confirm the privileged access is still required and covered by a review."),
    RuleSpec("FAILED_LOGINS", "Repeated failed sign-ins", "Authentication", "high", "30",
             f"{CONFIG['failed_login_threshold']} or more failed sign-ins within "
             f"{CONFIG['failed_login_window_hours']} hours in the last "
             f"{CONFIG['lookback_days']} days.",
             "Check the source IPs, contact the user, and reset the password or lock the "
             "account if the attempts were not theirs."),
    RuleSpec("NEW_LOCATION", "Sign-in from a new location", "Unusual sign-in", "medium", "20",
             f"Successful sign-in in the last {CONFIG['new_location_recent_days']} days from a "
             f"location not seen in the previous {CONFIG['new_location_baseline_days']} days "
             f"(needs at least {CONFIG['new_location_min_baseline']} earlier sign-ins).",
             "Confirm the travel or remote work with the user; review the session activity."),
    RuleSpec("IMPOSSIBLE_TRAVEL", "Impossible travel", "Unusual sign-in", "high", "30",
             f"Two successful sign-ins from different locations within "
             f"{CONFIG['impossible_travel_minutes']} minutes in the last "
             f"{CONFIG['lookback_days']} days.",
             "Treat as possible credential compromise: verify with the user, revoke sessions "
             "and reset credentials if not explained (e.g. VPN)."),
    RuleSpec("OFF_HOURS_PRIVILEGED_CHANGE", "Privileged access granted outside business hours",
             "Access change pattern", "medium", "20",
             "A privileged group was granted at a weekend or outside "
             f"{CONFIG['business_hours_utc'][0]:02d}:00-{CONFIG['business_hours_utc'][1]:02d}:00 "
             f"UTC in the last {CONFIG['lookback_days']} days.",
             "Confirm the change had an approved request or emergency ticket; review who made it."),
    RuleSpec("OUTSTANDING_PRIVILEGED_REQUEST", "Outstanding privileged request",
             "Access request", "medium", "15",
             f"A privileged access request has been pending or approved-but-not-provisioned for "
             f"more than {CONFIG['outstanding_request_days']} days.",
             "Chase the approver or provisioning team, or cancel the request if no longer needed."),
    RuleSpec("FAILED_DEPROVISIONING", "Failed access removal", "Provisioning failure", "high",
             "30",
             "A revoke operation (leaver workflow step or removal request) failed and has not "
             "succeeded since, so access that should be gone may remain.",
             "Retry the failed step once the connector is back; remove the access manually if "
             "it keeps failing."),
    RuleSpec("RISK_SIGNAL", "Synthetic risk signal", "Risk signal", "by signal",
             "low 5, medium 15, high 25, critical 35 (highest signal)",
             f"A synthetic identity-protection signal was recorded in the last "
             f"{CONFIG['lookback_days']} days.",
             "Investigate the signal details and correlate with sign-in history."),
]}

SIGNAL_POINTS = {"low": 5, "medium": 15, "high": 25, "critical": 35}
SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}


@dataclass
class Finding:
    employee_id: int
    rule_id: str
    points: int
    severity: str
    summary: str
    evidence: list[dict] = field(default_factory=list)


def level(score: int) -> str:
    if score <= 0:
        return "none"
    if score < 25:
        return "low"
    if score < 50:
        return "medium"
    if score < 75:
        return "high"
    return "critical"


def utc(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; they are stored as UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _iso(dt: datetime | None) -> str | None:
    return utc(dt).isoformat() if dt else None


# --- rules -------------------------------------------------------------------------------

def _inactive(db: Session, as_of: datetime, employees: dict[int, Employee]) -> list[Finding]:
    cutoff = as_of - timedelta(days=CONFIG["inactive_days"])
    out = []
    for e in employees.values():
        last = utc(e.ad_last_logon_at)
        if e.employment_status == "active" and e.ad_account_enabled and last and last < cutoff:
            days = (as_of - last).days
            out.append(Finding(e.id, "INACTIVE_ACCOUNT", 15, "medium",
                               f"No sign-in for {days} days (last {last.date()}).",
                               [{"source": "employees", "id": e.id, "field": "ad_last_logon_at",
                                 "value": _iso(last), "days_inactive": days}]))
    return out


def _memberships(db: Session) -> dict[int, list[tuple[EmployeeGroup, AccessGroup, str]]]:
    out: dict[int, list] = defaultdict(list)
    for m, g, app in db.execute(
            select(EmployeeGroup, AccessGroup, Application.name)
            .join(AccessGroup, AccessGroup.id == EmployeeGroup.group_id)
            .join(Application, Application.id == AccessGroup.application_id)
            .where(EmployeeGroup.status == "active").order_by(EmployeeGroup.id)):
        out[m.employee_id].append((m, g, app))
    return out


def _membership_ref(m: EmployeeGroup, g: AccessGroup, app: str, **extra) -> dict:
    return {"source": "employee_groups", "id": m.id, "group": g.name, "application": app,
            "risk_level": g.risk_level, **extra}


def _orphaned(db, as_of, employees, members) -> list[Finding]:
    out = []
    for e in employees.values():
        if e.employment_status not in ("inactive", "terminated"):
            continue
        held = members.get(e.id, [])
        if not e.ad_account_enabled and not held:
            continue
        evidence = [{"source": "employees", "id": e.id, "field": "employment_status",
                     "value": e.employment_status,
                     "ad_account_enabled": e.ad_account_enabled}]
        evidence += [_membership_ref(m, g, app) for m, g, app in held]
        parts = (["account still enabled"] if e.ad_account_enabled else []) + (
            [f"{len(held)} active group membership(s)"] if held else [])
        out.append(Finding(e.id, "ORPHANED_ACCESS", 35, "high",
                           f"Identity is {e.employment_status} but has {' and '.join(parts)}.",
                           evidence))
    return out


def _excessive_and_privileged(db, as_of, employees, members) -> list[Finding]:
    from app.services.rbac_service import membership_basis

    active = [e for e in employees.values() if e.employment_status == "active"]
    basis = membership_basis(db, active)
    out = []
    for e in active:
        held = members.get(e.id, [])
        unexplained = [(m, g, a) for m, g, a in held if basis.get((e.id, g.id)) == "unexplained"]
        if unexplained:
            priv = any(g.risk_level.lower() in PRIVILEGED for _, g, _ in unexplained)
            out.append(Finding(
                e.id, "EXCESSIVE_ACCESS", min(30, 10 * len(unexplained)),
                "high" if priv else "medium",
                f"{len(unexplained)} membership(s) not explained by a role or request: "
                + ", ".join(g.name for _, g, _ in unexplained) + ".",
                [_membership_ref(m, g, a, basis="unexplained") for m, g, a in unexplained]))
        privileged = [(m, g, a) for m, g, a in held if g.risk_level.lower() in PRIVILEGED]
        if privileged:
            out.append(Finding(
                e.id, "PRIVILEGED_ACCESS", min(20, 10 * len(privileged)), "low",
                "Holds privileged access: " + ", ".join(g.name for _, g, _ in privileged) + ".",
                [_membership_ref(m, g, a, basis=basis.get((e.id, g.id)))
                 for m, g, a in privileged]))
    return out


def _sign_ins(db: Session, as_of: datetime, days: int) -> dict[int, list[SignInEvent]]:
    since = as_of - timedelta(days=days)
    out: dict[int, list[SignInEvent]] = defaultdict(list)
    for ev in db.scalars(select(SignInEvent).order_by(SignInEvent.occurred_at, SignInEvent.id)):
        t = utc(ev.occurred_at)
        if since < t <= as_of:
            out[ev.employee_id].append(ev)
    return out


def _sign_in_ref(ev: SignInEvent) -> dict:
    return {"source": "sign_in_events", "id": ev.id, "occurred_at": _iso(ev.occurred_at),
            "outcome": ev.outcome, "location": ev.location, "source_ip": ev.source_ip}


def _failed_logins(db, as_of) -> list[Finding]:
    window = timedelta(hours=CONFIG["failed_login_window_hours"])
    out = []
    for emp_id, events in _sign_ins(db, as_of, CONFIG["lookback_days"]).items():
        fails = [e for e in events if e.outcome == "failure"]
        best: list[SignInEvent] = []
        start = 0
        for end in range(len(fails)):  # sliding window over time-ordered failures
            while utc(fails[end].occurred_at) - utc(fails[start].occurred_at) > window:
                start += 1
            if end - start + 1 > len(best):
                best = fails[start:end + 1]
        if len(best) >= CONFIG["failed_login_threshold"]:
            ips = sorted({e.source_ip for e in best})
            out.append(Finding(emp_id, "FAILED_LOGINS", 30, "high",
                               f"{len(best)} failed sign-ins within "
                               f"{CONFIG['failed_login_window_hours']} hours from "
                               f"{', '.join(ips)}.",
                               [_sign_in_ref(e) for e in best]))
    return out


def _unusual_sign_ins(db, as_of) -> list[Finding]:
    history = _sign_ins(db, as_of, CONFIG["new_location_baseline_days"]
                        + CONFIG["new_location_recent_days"])
    recent_since = as_of - timedelta(days=CONFIG["new_location_recent_days"])
    travel_since = as_of - timedelta(days=CONFIG["lookback_days"])
    gap = timedelta(minutes=CONFIG["impossible_travel_minutes"])
    out = []
    for emp_id, events in history.items():
        ok = [e for e in events if e.outcome == "success"]
        baseline = [e for e in ok if utc(e.occurred_at) <= recent_since]
        known = {e.location for e in baseline}
        if len(baseline) >= CONFIG["new_location_min_baseline"]:
            new = [e for e in ok if utc(e.occurred_at) > recent_since and e.location not in known]
            if new:
                locations = sorted({e.location for e in new})
                out.append(Finding(emp_id, "NEW_LOCATION", 20, "medium",
                                   f"Signed in from {', '.join(locations)}; usual: "
                                   f"{', '.join(sorted(known))}.",
                                   [_sign_in_ref(e) for e in new]))
        pairs = []
        for a, b in zip(ok, ok[1:], strict=False):
            ta, tb = utc(a.occurred_at), utc(b.occurred_at)
            if ta > travel_since and a.location != b.location and tb - ta <= gap:
                pairs.append((a, b))
        if pairs:
            a, b = pairs[-1]
            minutes = int((utc(b.occurred_at) - utc(a.occurred_at)).total_seconds() // 60)
            evidence = []
            for x, y in pairs:
                evidence += [_sign_in_ref(x), _sign_in_ref(y)]
            out.append(Finding(emp_id, "IMPOSSIBLE_TRAVEL", 30, "high",
                               f"Signed in from {a.location} and {b.location} {minutes} "
                               "minutes apart.", evidence))
    return out


def _off_hours_privileged(db, as_of) -> list[Finding]:
    since = as_of - timedelta(days=CONFIG["lookback_days"])
    start_h, end_h = CONFIG["business_hours_utc"]
    privileged = {g.id: g for g in db.scalars(select(AccessGroup).where(
        AccessGroup.risk_level.in_(PRIVILEGED)))}
    by_emp: dict[int, list[dict]] = defaultdict(list)
    for log in db.scalars(select(AuditLog).where(AuditLog.action == "access_provisioned")
                          .order_by(AuditLog.id)):
        t = utc(log.created_at)
        if not (since < t <= as_of):
            continue
        details = json.loads(log.details_json or "{}")
        if details.get("group_id") not in privileged:
            continue
        if t.weekday() < 5 and start_h <= t.hour < end_h:
            continue
        by_emp[int(log.target_id)].append({
            "source": "audit_logs", "id": log.id, "action": log.action,
            "created_at": t.isoformat(), "group": details.get("group_name"),
            "actor_user_id": log.actor_user_id, "weekday": t.strftime("%A")})
    return [Finding(emp_id, "OFF_HOURS_PRIVILEGED_CHANGE", 20, "medium",
                    f"Privileged access granted outside business hours ({ev[0]['weekday']} "
                    f"{ev[0]['created_at'][11:16]} UTC: {ev[0]['group']}).", ev)
            for emp_id, ev in by_emp.items()]


def _outstanding_requests(db, as_of) -> list[Finding]:
    cutoff = as_of - timedelta(days=CONFIG["outstanding_request_days"])
    by_emp: dict[int, list[dict]] = defaultdict(list)
    for req, g in db.execute(
            select(AccessRequest, AccessGroup).join(AccessGroup,
                                                    AccessGroup.id == AccessRequest.group_id)
            .where(AccessRequest.request_type == "grant",
                   AccessRequest.status.in_(("pending", "approved")),
                   AccessGroup.risk_level.in_(PRIVILEGED)).order_by(AccessRequest.id)):
        created = utc(req.created_at)
        if created < cutoff:
            by_emp[req.employee_id].append({
                "source": "access_requests", "id": req.id, "status": req.status,
                "group": g.name, "created_at": created.isoformat(),
                "days_open": (as_of - created).days})
    return [Finding(emp_id, "OUTSTANDING_PRIVILEGED_REQUEST", 15, "medium",
                    f"Privileged request #{ev[0]['id']} ({ev[0]['group']}) {ev[0]['status']} "
                    f"for {ev[0]['days_open']} days.", ev)
            for emp_id, ev in by_emp.items()]


def _failed_deprovisioning(db, as_of, members) -> list[Finding]:
    by_emp: dict[int, list[dict]] = defaultdict(list)
    for step, wf in db.execute(
            select(WorkflowStep, Workflow).join(Workflow, Workflow.id == WorkflowStep.workflow_id)
            .where(WorkflowStep.step_type == "revoke", WorkflowStep.status == "failed")
            .order_by(WorkflowStep.id)):
        still_held = [m for m, g, _ in members.get(wf.employee_id, []) if g.id == step.group_id]
        if not still_held:
            continue  # the access was removed another way since; nothing remains at risk
        by_emp[wf.employee_id].append({
            "source": "workflow_steps", "id": step.id, "workflow_id": wf.id,
            "workflow_type": wf.workflow_type, "step": step.step_name,
            "error": step.error_message, "membership_id": still_held[0].id})
    for req in db.scalars(select(AccessRequest).where(
            AccessRequest.request_type == "revoke",
            AccessRequest.status == "provisioning_failed").order_by(AccessRequest.id)):
        by_emp[req.employee_id].append({
            "source": "access_requests", "id": req.id, "status": req.status,
            "error": req.provisioning_error})
    return [Finding(emp_id, "FAILED_DEPROVISIONING", 30, "high",
                    f"{len(ev)} access removal(s) failed: "
                    + "; ".join(e.get("step") or f"request #{e['id']}" for e in ev) + ".", ev)
            for emp_id, ev in by_emp.items()]


def _risk_signals(db, as_of) -> list[Finding]:
    since = as_of - timedelta(days=CONFIG["lookback_days"])
    by_emp: dict[int, list[RiskEvent]] = defaultdict(list)
    for ev in db.scalars(select(RiskEvent).order_by(RiskEvent.id)):
        if since < utc(ev.created_at) <= as_of:
            by_emp[ev.employee_id].append(ev)
    out = []
    for emp_id, events in by_emp.items():
        top = max(events, key=lambda e: SEVERITY_RANK.get(e.severity, 0))
        out.append(Finding(emp_id, "RISK_SIGNAL", SIGNAL_POINTS.get(top.severity, 5),
                           top.severity, f"{len(events)} signal(s); highest: {top.event_type} "
                           f"({top.severity}).",
                           [{"source": "risk_events", "id": e.id, "event_type": e.event_type,
                             "severity": e.severity, "created_at": _iso(e.created_at),
                             "description": e.description} for e in events]))
    return out


# --- evaluation --------------------------------------------------------------------------

def evaluate(db: Session, as_of: datetime | None = None) -> list[Finding]:
    """All findings at `as_of` (default: now), ordered deterministically."""
    as_of = utc(as_of) if as_of else datetime.now(UTC)
    employees = {e.id: e for e in db.scalars(select(Employee))}
    members = _memberships(db)
    findings = (_inactive(db, as_of, employees) + _orphaned(db, as_of, employees, members)
                + _excessive_and_privileged(db, as_of, employees, members)
                + _failed_logins(db, as_of) + _unusual_sign_ins(db, as_of)
                + _off_hours_privileged(db, as_of) + _outstanding_requests(db, as_of)
                + _failed_deprovisioning(db, as_of, members) + _risk_signals(db, as_of))
    findings = [f for f in findings if f.employee_id in employees]
    return sorted(findings, key=lambda f: (f.employee_id, f.rule_id))


def scores(findings: list[Finding]) -> dict[int, int]:
    out: dict[int, int] = defaultdict(int)
    for f in findings:
        out[f.employee_id] += f.points
    return {k: min(100, v) for k, v in out.items()}

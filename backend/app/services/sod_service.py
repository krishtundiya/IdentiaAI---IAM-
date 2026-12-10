"""Segregation-of-duties (SoD) rules and conflict detection.

A rule names two entitlements that one identity should not hold together. Detection uses
the actual data: active group memberships -> group_entitlements -> entitlements. An
identity is in conflict when it holds both entitlements of an active rule, through any
groups (the same group or two different groups).

Rules are demonstrative policies configured in this simulator. A detected conflict means
"this identity matches the configured rule", not a regulatory compliance determination.

Detected conflicts are stored (sod_conflicts) so their investigation status and history
survive between scans:

    open -> investigating -> risk_accepted     (set by people, with a note)
    any  -> resolved                           (automatic: both entitlements no longer held)
    resolved -> open                           (automatic: detected again)
"""

from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    AccessGroup,
    Application,
    AppUser,
    Department,
    Employee,
    EmployeeGroup,
    Entitlement,
    GroupEntitlement,
    SodConflict,
    SodRule,
)
from app.services.audit_service import record_audit

SEVERITIES = ("low", "medium", "high", "critical")
SEVERITY_RANK = {s: i for i, s in enumerate(SEVERITIES)}
MANUAL_STATUSES = ("open", "investigating", "risk_accepted")

DISCLAIMER = ("Rules are demonstrative policies configured in this simulator. A match means the "
              "identity holds both entitlements named by the rule; it is not a regulatory "
              "compliance determination.")


def _now() -> datetime:
    return datetime.now(UTC)


# --- holdings ----------------------------------------------------------------------------

def holdings(db: Session, employee_ids: set[int] | None = None) -> dict[int, dict[int, list[dict]]]:
    """employee_id -> entitlement_id -> [groups (with application) granting it]."""
    q = (select(EmployeeGroup.employee_id, GroupEntitlement.entitlement_id, AccessGroup.id,
                AccessGroup.name, Application.name)
         .join(GroupEntitlement, GroupEntitlement.group_id == EmployeeGroup.group_id)
         .join(AccessGroup, AccessGroup.id == EmployeeGroup.group_id)
         .join(Application, Application.id == AccessGroup.application_id)
         .where(EmployeeGroup.status == "active"))
    if employee_ids is not None:
        q = q.where(EmployeeGroup.employee_id.in_(employee_ids or {0}))
    out: dict[int, dict[int, list[dict]]] = {}
    for emp_id, ent_id, gid, gname, app in db.execute(q):
        out.setdefault(emp_id, {}).setdefault(ent_id, []).append(
            {"group_id": gid, "group_name": gname, "application": app})
    return out


def detect(db: Session, employee_ids: set[int] | None = None) -> list[tuple[SodRule, int]]:
    """(rule, employee_id) pairs currently in conflict, from live membership data."""
    held = holdings(db, employee_ids)
    rules = db.scalars(select(SodRule).where(SodRule.is_active.is_(True))
                       .order_by(SodRule.id)).all()
    return [(rule, emp_id) for rule in rules for emp_id, ents in sorted(held.items())
            if rule.entitlement_a_id in ents and rule.entitlement_b_id in ents]


# --- persisted conflicts -----------------------------------------------------------------

def scan(db: Session, actor: AppUser | None) -> dict:
    """Synchronise stored conflicts with live data. Idempotent; audits only changes."""
    now = _now()
    current = {(r.id, e) for r, e in detect(db)}
    existing = {(c.rule_id, c.employee_id): c for c in db.scalars(select(SodConflict))}
    actor_id = actor.id if actor else None
    new = reopened = resolved = 0
    for key in current:
        c = existing.get(key)
        if c is None:
            c = SodConflict(rule_id=key[0], employee_id=key[1], status="open",
                            detected_at=now, last_seen_at=now)
            db.add(c)
            db.flush()
            new += 1
            record_audit(db, actor_user_id=actor_id, action="sod_conflict_detected",
                         target_type="sod_conflict", target_id=c.id,
                         details={"rule_id": key[0], "employee_id": key[1]})
        else:
            c.last_seen_at = now
            if c.status == "resolved":
                c.status, c.resolved_at, c.status_note = "open", None, "Detected again."
                c.updated_at = now
                reopened += 1
                record_audit(db, actor_user_id=actor_id, action="sod_conflict_reopened",
                             target_type="sod_conflict", target_id=c.id,
                             details={"rule_id": key[0], "employee_id": key[1]})
    active_rules = set(db.scalars(select(SodRule.id).where(SodRule.is_active.is_(True))))
    for key, c in existing.items():
        if key not in current and c.status != "resolved":
            before = c.status
            c.status, c.resolved_at, c.updated_at = "resolved", now, now
            c.status_note = ("Resolved automatically: the identity no longer holds both "
                             "entitlements." if key[0] in active_rules
                             else "Closed automatically: the rule was deactivated.")
            resolved += 1
            record_audit(db, actor_user_id=actor_id, action="sod_conflict_resolved",
                         target_type="sod_conflict", target_id=c.id,
                         details={"rule_id": key[0], "employee_id": key[1], "before": before})
    db.commit()
    return {"open_conflicts": len(current), "new": new, "reopened": reopened,
            "resolved": resolved}


def set_status(db: Session, actor: AppUser, conflict_id: int, new_status: str,
               note: str) -> SodConflict:
    from app.core.permissions import Permission, role_has_permission

    c = db.get(SodConflict, conflict_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conflict not found.")
    if c.status == "resolved":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Resolved conflicts reopen automatically if detected again.")
    if new_status == "risk_accepted" and not role_has_permission(actor.role,
                                                                 Permission.POLICY_MANAGE):
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Only a System Administrator can accept SoD risk.")
    emp = db.get(Employee, c.employee_id)
    if actor.employee_id is not None and actor.employee_id == emp.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot triage your own conflict.")
    before = c.status
    c.status, c.status_note = new_status, note
    c.updated_by_user_id, c.updated_at = actor.id, _now()
    record_audit(db, actor_user_id=actor.id, action="sod_conflict_status_changed",
                 target_type="sod_conflict", target_id=c.id,
                 details={"before": before, "after": new_status, "note": note})
    db.commit()
    return c


def _explain(rule: SodRule, ent_names: dict[int, str], emp_name: str,
             via_a: list[dict], via_b: list[dict]) -> tuple[str, str]:
    a, b = ent_names[rule.entitlement_a_id], ent_names[rule.entitlement_b_id]
    groups = lambda gs: ", ".join(f"{g['group_name']}" for g in gs) or "—"  # noqa: E731
    explanation = (f"{emp_name} holds {a} (via {groups(via_a)}) and {b} (via {groups(via_b)}). "
                   f"Rule '{rule.name}' says one identity should not hold both.")
    if rule.remediation:
        remediation = rule.remediation
    else:
        remediation = (f"Remove one side: revoke {groups(via_a)} or {groups(via_b)} through an "
                       "access request or a certification revoke decision. If the business "
                       "needs both, document a compensating control and have an administrator "
                       "accept the risk.")
    return explanation, remediation


def conflict_rows(db: Session, *, status_: str | None = None, rule_id: int | None = None,
                  employee_id: int | None = None, severity: str | None = None) -> list[dict]:
    q = (select(SodConflict, SodRule, Employee)
         .join(SodRule, SodRule.id == SodConflict.rule_id)
         .join(Employee, Employee.id == SodConflict.employee_id))
    if status_ == "unresolved":
        q = q.where(SodConflict.status != "resolved")
    elif status_:
        q = q.where(SodConflict.status == status_)
    if rule_id:
        q = q.where(SodConflict.rule_id == rule_id)
    if employee_id:
        q = q.where(SodConflict.employee_id == employee_id)
    if severity:
        q = q.where(SodRule.severity == severity)
    rows = db.execute(q).all()
    held = holdings(db, {e.id for _, _, e in rows})
    ent_names = dict(db.execute(select(Entitlement.id, Entitlement.name)).all())
    depts = dict(db.execute(select(Department.id, Department.name)).all())
    users = dict(db.execute(select(AppUser.id, AppUser.full_name)).all())
    out = []
    for c, rule, emp in rows:
        ents = held.get(emp.id, {})
        via_a, via_b = ents.get(rule.entitlement_a_id, []), ents.get(rule.entitlement_b_id, [])
        explanation, remediation = _explain(rule, ent_names, emp.name, via_a, via_b)
        out.append({
            "id": c.id, "status": c.status, "status_note": c.status_note,
            "detected_at": c.detected_at, "last_seen_at": c.last_seen_at,
            "resolved_at": c.resolved_at, "updated_by_name": users.get(c.updated_by_user_id),
            "rule_id": rule.id, "rule_name": rule.name, "severity": rule.severity,
            "entitlement_a": ent_names[rule.entitlement_a_id],
            "entitlement_b": ent_names[rule.entitlement_b_id],
            "employee_id": emp.id, "employee_name": emp.name,
            "employee_number": emp.employee_number, "department": depts.get(emp.department_id),
            "employment_status": emp.employment_status,
            "via_a": via_a, "via_b": via_b,
            "explanation": explanation if c.status != "resolved" else c.status_note,
            "remediation": remediation,
        })
    out.sort(key=lambda r: (r["status"] == "resolved", -SEVERITY_RANK.get(r["severity"], 0),
                            r["rule_name"], r["employee_name"]))
    return out


# --- rules -------------------------------------------------------------------------------

def list_rules(db: Session) -> list[dict]:
    ent_names = dict(db.execute(select(Entitlement.id, Entitlement.name)).all())
    counts: dict[int, int] = {}
    for rid in db.scalars(select(SodConflict.rule_id).where(SodConflict.status != "resolved")):
        counts[rid] = counts.get(rid, 0) + 1
    rules = db.scalars(select(SodRule).order_by(SodRule.name)).all()
    return [{"id": r.id, "name": r.name, "description": r.description,
             "severity": r.severity, "remediation": r.remediation, "is_active": r.is_active,
             "entitlement_a_id": r.entitlement_a_id, "entitlement_b_id": r.entitlement_b_id,
             "entitlement_a": ent_names[r.entitlement_a_id],
             "entitlement_b": ent_names[r.entitlement_b_id],
             "open_conflicts": counts.get(r.id, 0)} for r in rules]


def create_rule(db: Session, actor: AppUser, *, name: str, entitlement_a_id: int,
                entitlement_b_id: int, severity: str, description: str | None,
                remediation: str | None) -> SodRule:
    if entitlement_a_id == entitlement_b_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "A rule needs two different entitlements.")
    for eid in (entitlement_a_id, entitlement_b_id):
        if db.get(Entitlement, eid) is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown entitlement.")
    pair = db.scalar(select(SodRule).where(or_(
        (SodRule.entitlement_a_id == entitlement_a_id) & (SodRule.entitlement_b_id == entitlement_b_id),
        (SodRule.entitlement_a_id == entitlement_b_id) & (SodRule.entitlement_b_id == entitlement_a_id))))
    if pair is not None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Rule '{pair.name}' already covers these entitlements.")
    if db.scalar(select(SodRule.id).where(SodRule.name == name)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "A rule with this name already exists.")
    rule = SodRule(name=name, entitlement_a_id=entitlement_a_id,
                   entitlement_b_id=entitlement_b_id, severity=severity,
                   description=description, remediation=remediation,
                   created_by_user_id=actor.id)
    db.add(rule)
    db.flush()
    record_audit(db, actor_user_id=actor.id, action="sod_rule_created", target_type="sod_rule",
                 target_id=rule.id, details={"name": name, "severity": severity,
                                             "entitlements": [entitlement_a_id,
                                                              entitlement_b_id]})
    db.commit()
    scan(db, actor)
    return rule


def update_rule(db: Session, actor: AppUser, rule_id: int, changes: dict) -> SodRule:
    rule = db.get(SodRule, rule_id)
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rule not found.")
    before = {k: getattr(rule, k) for k in changes}
    for k, v in changes.items():
        setattr(rule, k, v)
    record_audit(db, actor_user_id=actor.id, action="sod_rule_updated", target_type="sod_rule",
                 target_id=rule.id, details={"before": before, "after": changes})
    db.commit()
    scan(db, actor)  # deactivating a rule resolves its conflicts; reactivating re-detects
    return rule


def entitlement_catalogue(db: Session) -> list[dict]:
    rows = db.execute(
        select(Entitlement, AccessGroup.name, Application.name)
        .outerjoin(GroupEntitlement, GroupEntitlement.entitlement_id == Entitlement.id)
        .outerjoin(AccessGroup, AccessGroup.id == GroupEntitlement.group_id)
        .outerjoin(Application, Application.id == AccessGroup.application_id)
        .order_by(Entitlement.name)).all()
    out: dict[int, dict] = {}
    for ent, gname, _app in rows:
        e = out.setdefault(ent.id, {"id": ent.id, "name": ent.name, "risk_level": ent.risk_level,
                                    "description": ent.description, "groups": []})
        if gname:
            e["groups"].append(gname)
    return list(out.values())

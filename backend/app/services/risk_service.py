"""Identity risk analytics: stores rule findings, serves explainable results, AI summaries.

Scores come only from `risk_rules` (deterministic). People change a finding's status;
an AI summary explains findings in words. Neither can change points or scores.
"""

import json
import logging
import re
from datetime import UTC, datetime

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers import AIProvider, AIProviderError, MockProvider, RiskContext, get_provider
from app.ai.schemas import RiskSummary
from app.models import AppUser, Department, Employee, RiskFinding
from app.services import risk_rules
from app.services.audit_service import record_audit

logger = logging.getLogger(__name__)
ACTIVE_STATUSES = ("open", "investigating", "dismissed")
DISCLAIMER = ("Scores come from documented, deterministic rules over synthetic data. AI text "
              "only explains the findings; it cannot add evidence or change a score.")


def _now() -> datetime:
    return datetime.now(UTC)


# --- persistence -------------------------------------------------------------------------

def sync(db: Session, actor: AppUser | None, as_of: datetime | None = None
         ) -> list[risk_rules.Finding]:
    """Evaluate the rules and bring stored findings in line. Idempotent."""
    as_of = risk_rules.utc(as_of) if as_of else _now()
    findings = risk_rules.evaluate(db, as_of)
    existing = {(f.employee_id, f.rule_id): f for f in db.scalars(select(RiskFinding))}
    seen = set()
    new = reopened = resolved = 0
    for f in findings:
        key = (f.employee_id, f.rule_id)
        seen.add(key)
        spec = risk_rules.RULES[f.rule_id]
        row = existing.get(key)
        if row is None:
            row = RiskFinding(employee_id=f.employee_id, rule_id=f.rule_id, status="open",
                              first_detected_at=as_of, category=spec.category)
            db.add(row)
            new += 1
        elif row.status == "resolved":
            row.status, row.resolved_at = "open", None
            row.status_note, row.updated_at = "Triggered again.", as_of
            reopened += 1
        row.category, row.severity, row.points = spec.category, f.severity, f.points
        row.summary, row.evidence_json = f.summary, json.dumps(f.evidence)
        row.last_seen_at = as_of
    for key, row in existing.items():
        if key not in seen and row.status != "resolved":
            row.status, row.resolved_at, row.updated_at = "resolved", as_of, as_of
            row.status_note = "Resolved automatically: the rule no longer triggers."
            resolved += 1
    if new or reopened or resolved:
        record_audit(db, actor_user_id=actor.id if actor else None,
                     action="risk_evaluation_changed", target_type="risk_findings",
                     target_id="-", details={"as_of": as_of.isoformat(), "new": new,
                                             "reopened": reopened, "resolved": resolved})
    db.commit()
    return findings


def set_status(db: Session, actor: AppUser, finding_id: int, new_status: str,
               note: str) -> RiskFinding:
    row = db.get(RiskFinding, finding_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found.")
    if row.status == "resolved":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Resolved findings reopen automatically if the rule triggers again.")
    if actor.employee_id is not None and actor.employee_id == row.employee_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot triage findings about yourself.")
    before = row.status
    row.status, row.status_note = new_status, note
    row.updated_by_user_id, row.updated_at = actor.id, _now()
    record_audit(db, actor_user_id=actor.id, action="risk_finding_status_changed",
                 target_type="risk_finding", target_id=row.id,
                 details={"employee_id": row.employee_id, "rule_id": row.rule_id,
                          "before": before, "after": new_status, "note": note})
    db.commit()
    return row


# --- read models -------------------------------------------------------------------------

def rule_catalogue() -> dict:
    return {
        "rules": [{"id": r.id, "name": r.name, "category": r.category, "severity": r.severity,
                   "points": r.points, "description": r.description,
                   "recommendation": r.recommendation} for r in risk_rules.RULES.values()],
        "config": {k: list(v) if isinstance(v, tuple) else v
                   for k, v in risk_rules.CONFIG.items()},
        "scoring": "Identity score = sum of the points of its triggered rules, capped at 100. "
                   "Levels: 0 none, 1-24 low, 25-49 medium, 50-74 high, 75-100 critical. "
                   "A finding's status (e.g. dismissed) does not change the score.",
        "disclaimer": DISCLAIMER,
    }


def _finding_dict(row: RiskFinding, emp: Employee, users: dict[int, str]) -> dict:
    spec = risk_rules.RULES.get(row.rule_id)
    return {
        "id": row.id, "employee_id": emp.id, "employee_name": emp.name,
        "employee_number": emp.employee_number, "rule_id": row.rule_id,
        "rule_name": spec.name if spec else row.rule_id, "category": row.category,
        "severity": row.severity, "points": row.points if row.status != "resolved" else 0,
        "summary": row.summary, "evidence": json.loads(row.evidence_json),
        "rule_description": spec.description if spec else None,
        "recommendation": spec.recommendation if spec else None,
        "status": row.status, "status_note": row.status_note,
        "first_detected_at": row.first_detected_at, "last_seen_at": row.last_seen_at,
        "resolved_at": row.resolved_at, "updated_by_name": users.get(row.updated_by_user_id),
    }


def _rows(db: Session, q) -> list[tuple[RiskFinding, Employee]]:
    return db.execute(q.join(Employee, Employee.id == RiskFinding.employee_id)).all()


def findings(db: Session, *, rule_id: str | None = None, status_: str | None = None,
             severity: str | None = None, employee_id: int | None = None) -> list[dict]:
    q = select(RiskFinding, Employee)
    if status_ == "unresolved" or status_ is None:
        q = q.where(RiskFinding.status != "resolved")
    elif status_ != "all":
        q = q.where(RiskFinding.status == status_)
    if rule_id:
        q = q.where(RiskFinding.rule_id == rule_id)
    if severity:
        q = q.where(RiskFinding.severity == severity)
    if employee_id:
        q = q.where(RiskFinding.employee_id == employee_id)
    users = dict(db.execute(select(AppUser.id, AppUser.full_name)).all())
    out = [_finding_dict(r, e, users) for r, e in _rows(db, q)]
    rank = risk_rules.SEVERITY_RANK
    return sorted(out, key=lambda f: (f["status"] == "resolved", -f["points"],
                                      -rank.get(f["severity"], 0), f["employee_name"]))


def identity_scores(db: Session) -> list[dict]:
    rows = _rows(db, select(RiskFinding, Employee).where(RiskFinding.status != "resolved"))
    depts = dict(db.execute(select(Department.id, Department.name)).all())
    by_emp: dict[int, dict] = {}
    for r, e in rows:
        d = by_emp.setdefault(e.id, {
            "employee_id": e.id, "employee_name": e.name, "employee_number": e.employee_number,
            "department": depts.get(e.department_id), "employment_status": e.employment_status,
            "raw_points": 0, "rule_ids": [], "categories": set(), "open_findings": 0,
            "top_severity": "low"})
        d["raw_points"] += r.points
        d["rule_ids"].append(r.rule_id)
        d["categories"].add(r.category)
        d["open_findings"] += r.status in ("open", "investigating")
        if risk_rules.SEVERITY_RANK.get(r.severity, 0) > risk_rules.SEVERITY_RANK[d["top_severity"]]:
            d["top_severity"] = r.severity
    out = []
    for d in by_emp.values():
        score = min(100, d.pop("raw_points"))
        out.append({**d, "score": score, "level": risk_rules.level(score),
                    "rule_ids": sorted(d["rule_ids"]), "categories": sorted(d["categories"])})
    return sorted(out, key=lambda d: (-d["score"], d["employee_name"]))


def overview(db: Session, as_of: datetime) -> dict:
    ids = identity_scores(db)
    active = findings(db)
    by = lambda key: {k: sum(1 for f in active if f[key] == k)  # noqa: E731
                      for k in sorted({f[key] for f in active})}
    return {
        "as_of": as_of,
        "identities_flagged": len(ids),
        "identities_total": db.query(Employee).count(),
        "by_level": {lv: sum(1 for i in ids if i["level"] == lv)
                     for lv in ("critical", "high", "medium", "low")},
        "by_category": by("category"),
        "by_rule": by("rule_id"),
        "by_status": by("status"),
        "top_identities": ids[:10],
        "disclaimer": DISCLAIMER,
    }


def identity_detail(db: Session, emp: Employee) -> dict:
    items = findings(db, employee_id=emp.id, status_="all")
    current = [f for f in items if f["status"] != "resolved"]
    raw = sum(f["points"] for f in current)
    score = min(100, raw)
    dept = db.get(Department, emp.department_id) if emp.department_id else None
    return {
        "employee_id": emp.id, "employee_name": emp.name,
        "employee_number": emp.employee_number, "department": dept.name if dept else None,
        "employment_status": emp.employment_status, "score": score,
        "level": risk_rules.level(score), "raw_points": raw,
        "breakdown": [{"rule_id": f["rule_id"], "rule_name": f["rule_name"],
                       "points": f["points"]} for f in current],
        "findings": items, "disclaimer": DISCLAIMER,
    }


# --- AI summary --------------------------------------------------------------------------

_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def validate_summary(raw: str, ctx: RiskContext) -> RiskSummary:
    """Reject output that cites rules that didn't trigger or states numbers not in the data."""
    try:
        out = RiskSummary.model_validate_json(raw)
    except ValidationError as exc:
        raise AIProviderError("Summary did not match the expected format.") from exc
    allowed = {f["rule_id"] for f in ctx.findings}
    unknown = set(out.cited_rules) - allowed
    if unknown:
        raise AIProviderError(f"Summary cited rules that did not trigger: {sorted(unknown)}.")
    source = json.dumps(ctx.findings) + f" {ctx.score} {ctx.employee_name}"
    invented = [n for n in _NUMBER.findall(out.summary) if n not in source]
    if invented:
        raise AIProviderError("Summary stated numbers that are not in the evidence.")
    return out


def summarize(db: Session, actor: AppUser, emp: Employee,
              provider: AIProvider | None = None) -> dict:
    detail = identity_detail(db, emp)
    current = [f for f in detail["findings"] if f["status"] != "resolved"]
    ctx = RiskContext(
        employee_name=emp.name, score=detail["score"], level=detail["level"],
        findings=[{"rule_id": f["rule_id"], "rule_name": f["rule_name"],
                   "severity": f["severity"], "points": f["points"], "summary": f["summary"],
                   "recommendation": f["recommendation"]} for f in current])
    provider = provider or get_provider()
    fallback_reason = None
    try:
        result = validate_summary(provider.summarize_risk(ctx), ctx)
        used = provider
    except AIProviderError as exc:
        logger.warning("Risk summary fell back to the mock provider: %s", exc.reason)
        fallback_reason, used = exc.reason, MockProvider()
        result = validate_summary(used.summarize_risk(ctx), ctx)
    record_audit(db, actor_user_id=actor.id, action="risk_summary_generated",
                 target_type="employee", target_id=emp.id,
                 details={"provider": used.name, "fallback_reason": fallback_reason,
                          "score": detail["score"], "cited_rules": result.cited_rules})
    db.commit()
    return {"employee_id": emp.id, "summary": result.summary, "cited_rules": result.cited_rules,
            "provider": used.name, "model_name": used.model_name,
            "fallback_reason": fallback_reason,
            # The score is the rules' score, returned alongside; the AI never produces it.
            "score": detail["score"], "level": detail["level"], "disclaimer": DISCLAIMER}

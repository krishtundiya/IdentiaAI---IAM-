"""Phase 11: deterministic risk rules, stored findings, triage and the guarded AI summary."""

import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from itertools import count

import pytest
from sqlalchemy import func, select, text

from app.ai.providers import AIProvider, RiskContext
from app.core.config import get_settings
from app.models import (
    AppUser,
    AuditLog,
    Department,
    Employee,
    RiskEvent,
    RiskFinding,
    SignInEvent,
)
from app.services import risk_rules, risk_service
from app.services.dashboard_service import build_summary

AS_OF = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)  # a Wednesday, inside business hours
API = "/api/v1/analytics"
_seq = count(1)


def _emp(db, **kw) -> Employee:
    n = next(_seq)
    emp = Employee(employee_number=f"TST-{n:04d}", name=f"Test Person {n}",
                   email=f"test{n}@identia.local", job_title="Analyst",
                   department_id=db.scalar(select(Department.id).limit(1)),
                   ad_username=f"tst_{n}", **kw)
    db.add(emp)
    db.flush()
    return emp


def _sign_in(db, emp, at, location="London, UK (Synthetic)", outcome="success"):
    db.add(SignInEvent(employee_id=emp.id, source_ip="198.51.100.7", location=location,
                       outcome=outcome, occurred_at=at))
    db.flush()


def _rules_for(db, emp, as_of=AS_OF) -> dict[str, risk_rules.Finding]:
    return {f.rule_id: f for f in risk_rules.evaluate(db, as_of) if f.employee_id == emp.id}


# --- documentation ------------------------------------------------------------------------

def test_every_rule_is_documented(client, login):
    body = client.get(f"{API}/rules", headers=login("analyst")).json()
    assert {r["id"] for r in body["rules"]} == set(risk_rules.RULES)
    for r in body["rules"]:
        assert r["description"] and r["recommendation"] and r["points"]
    assert body["scoring"] and body["config"]["inactive_days"] == 90


@pytest.mark.parametrize("role", ["employee", "manager"])
def test_analytics_is_staff_only(client, login, role):
    h = login(role)
    assert client.get(f"{API}/overview", headers=h).status_code == 403
    assert client.get(f"{API}/findings", headers=h).status_code == 403


# --- triggers and non-triggers ------------------------------------------------------------

def test_seeded_scenarios_cover_every_rule(db):
    found = {f.rule_id for f in risk_rules.evaluate(db)}
    assert found == set(risk_rules.RULES)


def test_seeded_near_miss_is_not_flagged(db):
    # The seed has one brute-force identity (7 failures) and one near miss (4 failures).
    flagged = [f for f in risk_rules.evaluate(db) if f.rule_id == "FAILED_LOGINS"]
    assert len(flagged) == 1
    assert flagged[0].summary.startswith("7 failed sign-ins")


@pytest.mark.parametrize(("failures", "spread_hours", "expected"), [
    (5, 3, True),    # threshold reached inside the window
    (4, 3, False),   # one below the threshold
    (5, 25, False),  # enough failures, but never 5 inside any 24-hour window
])
def test_failed_logins_threshold_and_window(db, failures, spread_hours, expected):
    emp = _emp(db)
    start = AS_OF - timedelta(days=2)
    for i in range(failures):
        _sign_in(db, emp, start + timedelta(hours=spread_hours * i / (failures - 1)),
                 outcome="failure")
    assert ("FAILED_LOGINS" in _rules_for(db, emp)) is expected


def test_failed_logins_outside_lookback_are_ignored(db):
    emp = _emp(db)
    for i in range(6):
        _sign_in(db, emp, AS_OF - timedelta(days=40, minutes=i), outcome="failure")
    assert "FAILED_LOGINS" not in _rules_for(db, emp)


@pytest.mark.parametrize(("days", "expected"), [(90, False), (91, True), (10, False)])
def test_inactive_boundary(db, days, expected):
    emp = _emp(db, ad_last_logon_at=AS_OF - timedelta(days=days))
    assert ("INACTIVE_ACCOUNT" in _rules_for(db, emp)) is expected


def test_inactive_ignores_disabled_accounts_and_never_logged_on(db):
    disabled = _emp(db, ad_account_enabled=False,
                    ad_last_logon_at=AS_OF - timedelta(days=200))
    never = _emp(db, ad_last_logon_at=None)
    assert not _rules_for(db, disabled) and not _rules_for(db, never)


def test_orphaned_terminated_identity_with_enabled_account(db):
    emp = _emp(db, employment_status="terminated", ad_account_enabled=True)
    hit = _rules_for(db, emp)["ORPHANED_ACCESS"]
    assert hit.points == 35 and hit.severity == "high"
    clean = _emp(db, employment_status="terminated", ad_account_enabled=False)
    assert "ORPHANED_ACCESS" not in _rules_for(db, clean)


@pytest.mark.parametrize(("baseline", "expected"), [(3, True), (2, False)])
def test_new_location_needs_a_baseline(db, baseline, expected):
    emp = _emp(db)
    for i in range(baseline):
        _sign_in(db, emp, AS_OF - timedelta(days=30 + i))
    _sign_in(db, emp, AS_OF - timedelta(days=2), location="Reykjavik, IS (Synthetic)")
    assert ("NEW_LOCATION" in _rules_for(db, emp)) is expected


def test_known_location_is_not_new(db):
    emp = _emp(db)
    for i in range(4):
        _sign_in(db, emp, AS_OF - timedelta(days=30 + i))
    _sign_in(db, emp, AS_OF - timedelta(days=1))
    assert "NEW_LOCATION" not in _rules_for(db, emp)


@pytest.mark.parametrize(("minutes", "other", "expected"), [
    (59, "Singapore, SG (Synthetic)", True),
    (61, "Singapore, SG (Synthetic)", False),
    (5, "London, UK (Synthetic)", False),  # same place
])
def test_impossible_travel_boundary(db, minutes, other, expected):
    emp = _emp(db)
    at = AS_OF - timedelta(days=1)
    _sign_in(db, emp, at)
    _sign_in(db, emp, at + timedelta(minutes=minutes), location=other)
    assert ("IMPOSSIBLE_TRAVEL" in _rules_for(db, emp)) is expected


@pytest.mark.parametrize(("severity", "points"), [("low", 5), ("medium", 15), ("critical", 35)])
def test_risk_signal_points_follow_severity(db, severity, points):
    emp = _emp(db)
    db.add(RiskEvent(employee_id=emp.id, event_type="test_sim", severity=severity,
                     description="Synthetic.", created_at=AS_OF - timedelta(days=1)))
    db.flush()
    assert _rules_for(db, emp)["RISK_SIGNAL"].points == points


def test_old_risk_signal_is_ignored(db):
    emp = _emp(db)
    db.add(RiskEvent(employee_id=emp.id, event_type="test_sim", severity="high",
                     description="Synthetic.", created_at=AS_OF - timedelta(days=45)))
    db.flush()
    assert "RISK_SIGNAL" not in _rules_for(db, emp)


@pytest.mark.parametrize(("score", "lvl"), [
    (0, "none"), (1, "low"), (24, "low"), (25, "medium"), (49, "medium"),
    (50, "high"), (74, "high"), (75, "critical"), (100, "critical"),
])
def test_score_levels(score, lvl):
    assert risk_rules.level(score) == lvl


def test_scores_are_capped_at_100():
    fs = [risk_rules.Finding(1, f"R{i}", 35, "high", "x") for i in range(4)]
    assert risk_rules.scores(fs) == {1: 100}


# --- reproducibility and evidence ---------------------------------------------------------

def test_evaluation_is_reproducible(db):
    as_of = datetime.now(UTC)
    first = [asdict(f) for f in risk_rules.evaluate(db, as_of)]
    second = [asdict(f) for f in risk_rules.evaluate(db, as_of)]
    assert first == second and first
    assert first == sorted(first, key=lambda f: (f["employee_id"], f["rule_id"]))


def test_every_evidence_item_points_at_a_real_row(db):
    findings = risk_rules.evaluate(db)
    checked = 0
    for f in findings:
        assert f.evidence, f"{f.rule_id} has no evidence"
        for ev in f.evidence:
            assert ev["source"].isidentifier()
            n = db.scalar(text(f"SELECT COUNT(*) FROM {ev['source']} WHERE id = :id"),
                          {"id": ev["id"]})
            assert n == 1, f"{f.rule_id}: {ev} does not exist"
            checked += 1
    assert checked > len(findings) - 1


# --- persistence: sync, resolve, reopen ---------------------------------------------------

def test_sync_is_idempotent_and_audited_once(db):
    risk_service.sync(db, None, AS_OF)
    audits = db.scalar(select(func.count()).select_from(AuditLog)
                       .where(AuditLog.action == "risk_evaluation_changed"))
    rows = db.scalar(select(func.count()).select_from(RiskFinding))
    risk_service.sync(db, None, AS_OF)
    assert db.scalar(select(func.count()).select_from(RiskFinding)) == rows
    assert db.scalar(select(func.count()).select_from(AuditLog)
                     .where(AuditLog.action == "risk_evaluation_changed")) == audits


def test_findings_resolve_and_reopen(db):
    emp = _emp(db)
    for i in range(5):
        _sign_in(db, emp, AS_OF - timedelta(hours=i), outcome="failure")
    risk_service.sync(db, None, AS_OF)
    row = db.scalar(select(RiskFinding).where(RiskFinding.employee_id == emp.id,
                                              RiskFinding.rule_id == "FAILED_LOGINS"))
    assert row.status == "open"
    risk_service.sync(db, None, AS_OF + timedelta(days=40))  # failures age out
    db.refresh(row)
    assert row.status == "resolved" and row.resolved_at is not None
    risk_service.sync(db, None, AS_OF)  # triggers again
    db.refresh(row)
    assert row.status == "open" and row.resolved_at is None


# --- triage via the API -------------------------------------------------------------------

def _a_finding(client, h, **params) -> dict:
    rows = client.get(f"{API}/findings", headers=h, params=params).json()
    assert rows
    return rows[0]


def test_triage_does_not_change_the_score(client, login):
    h = login("analyst")
    f = _a_finding(client, h, rule_id="FAILED_LOGINS")
    before = client.get(f"{API}/identities/{f['employee_id']}", headers=h).json()["score"]
    r = client.post(f"{API}/findings/{f['id']}/status", headers=h,
                    json={"status": "dismissed", "note": "Known pen-test traffic."})
    assert r.status_code == 200 and r.json()["status"] == "dismissed"
    after = client.get(f"{API}/identities/{f['employee_id']}", headers=h).json()
    assert after["score"] == before
    assert next(x for x in after["findings"] if x["id"] == f["id"])["status"] == "dismissed"


def test_triage_validation(client, login):
    h = login("analyst")
    f = _a_finding(client, h)
    bad = client.post(f"{API}/findings/{f['id']}/status", headers=h,
                      json={"status": "dismissed", "note": "x"})
    assert bad.status_code == 422
    resolved = client.post(f"{API}/findings/{f['id']}/status", headers=h,
                           json={"status": "resolved", "note": "Closing it."})
    assert resolved.status_code == 422  # resolution comes from the rules only


@pytest.mark.parametrize("role", ["employee", "manager"])
def test_triage_forbidden_for_non_staff(client, login, role):
    f = _a_finding(client, login("analyst"))
    r = client.post(f"{API}/findings/{f['id']}/status", headers=login(role),
                    json={"status": "investigating", "note": "Looking into it."})
    assert r.status_code == 403


def test_cannot_triage_own_finding(client, login, session_factory):
    h = login("analyst")
    with session_factory() as s:
        # A finding about an active identity (a leaver's login would be refused outright).
        f = next(x for x in client.get(f"{API}/findings", headers=h).json()
                 if (e := s.get(Employee, x["employee_id"])).employment_status == "active"
                 and e.ad_account_enabled)
        user = s.scalar(select(AppUser).where(AppUser.email == "analyst@identia.local"))
        user.employee_id = f["employee_id"]
        s.commit()
    r = client.post(f"{API}/findings/{f['id']}/status", headers=h,
                    json={"status": "dismissed", "note": "Not a problem."})
    assert r.status_code == 403


def test_resolved_finding_cannot_be_triaged(client, login, session_factory):
    h = login("analyst")
    f = _a_finding(client, h)
    with session_factory() as s:
        s.get(RiskFinding, f["id"]).status = "resolved"
        s.commit()
    r = client.post(f"{API}/findings/{f['id']}/status", headers=h,
                    json={"status": "investigating", "note": "Looking into it."})
    assert r.status_code == 409


def test_overview_and_filters(client, login):
    h = login("analyst")
    o = client.get(f"{API}/overview", headers=h).json()
    assert o["identities_flagged"] == sum(o["by_level"].values())
    assert o["disclaimer"]
    crit = client.get(f"{API}/identities", headers=h, params={"level": "critical"}).json()
    assert all(i["level"] == "critical" for i in crit)
    assert len(crit) == o["by_level"].get("critical", 0)
    scores = [i["score"] for i in client.get(f"{API}/identities", headers=h).json()]
    assert scores == sorted(scores, reverse=True)


def test_dashboard_uses_rule_findings(db):
    risk_service.sync(db, None)
    expected = sum(1 for i in risk_service.identity_scores(db)
                   if i["level"] in ("high", "critical"))
    summary = build_summary(db, db.scalar(select(AppUser).where(AppUser.role == "System Administrator")))
    assert summary["metrics"]["high_risk_identities"] == expected >= 1


# --- AI summary guardrails ----------------------------------------------------------------

class _Fake(AIProvider):
    name = "fake"
    model_name = "fake-1"

    def __init__(self, payload: dict):
        self.payload = payload

    def summarize_risk(self, ctx: RiskContext) -> str:
        return json.dumps(self.payload)


def _flagged(db) -> Employee:
    risk_service.sync(db, None)
    top = risk_service.identity_scores(db)[0]
    return db.get(Employee, top["employee_id"])


def _analyst(db) -> AppUser:
    return db.scalar(select(AppUser).where(AppUser.email == "analyst@identia.local"))


def test_valid_summary_is_used(db):
    emp = _flagged(db)
    rule = risk_service.identity_detail(db, emp)["findings"][0]["rule_id"]
    out = risk_service.summarize(db, _analyst(db), emp,
                                 _Fake({"summary": f"{emp.name} needs review.",
                                        "cited_rules": [rule]}))
    assert out["provider"] == "fake" and out["fallback_reason"] is None


@pytest.mark.parametrize("payload", [
    {"summary": "Risk score is 99 out of 100.", "cited_rules": []},     # invented number
    {"summary": "Needs review.", "cited_rules": ["NOT_A_RULE"]},         # rule never triggered
    {"summary": "Needs review.", "cited_rules": [], "score": 5},          # tries to set a score
])
def test_invalid_summary_falls_back_and_score_is_unchanged(db, payload):
    emp = _flagged(db)
    score = risk_service.identity_detail(db, emp)["score"]
    out = risk_service.summarize(db, _analyst(db), emp, _Fake(payload))
    assert out["provider"] == "mock" and out["fallback_reason"]
    assert out["score"] == score == risk_service.identity_detail(db, emp)["score"]


def test_mock_summary_passes_its_own_guard(client, login):
    h = login("analyst")
    top = client.get(f"{API}/identities", headers=h).json()[0]
    r = client.post(f"{API}/identities/{top['employee_id']}/summary", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["score"] == top["score"] and body["fallback_reason"] is None
    assert set(body["cited_rules"]) <= set(top["rule_ids"])


def test_summary_is_rate_limited(client, login, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_requests_per_minute", 2)
    h = login("analyst")
    emp_id = client.get(f"{API}/identities", headers=h).json()[0]["employee_id"]
    codes = [client.post(f"{API}/identities/{emp_id}/summary", headers=h).status_code
             for _ in range(3)]
    assert codes == [200, 200, 429]

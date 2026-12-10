"""Phase 12: append-only audit trail, audit search/export, role-restricted reports."""

import csv
import io
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.models import AccessGroup, AuditLog, Employee, EmployeeGroup, Ticket
from app.services.audit_service import AuditImmutableError
from app.services.employee_service import _scope_filter
from app.services.export_util import safe_cell

API = "/api/v1"


def _csv(resp) -> list[dict]:
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    return list(csv.DictReader(io.StringIO(resp.text)))


def _audits(db, action):
    db.expire_all()
    return db.scalars(select(AuditLog).where(AuditLog.action == action)
                      .order_by(AuditLog.id.desc())).all()


def _employee_id(db, email):
    """The workforce identity linked to a login account."""
    from app.models import AppUser
    return db.scalar(select(AppUser.employee_id).where(AppUser.email == email))


def _a_report_of_manager(db):
    from app.models import AppUser
    mgr = db.scalar(select(AppUser).where(AppUser.email == "manager@identia.local"))
    return db.scalar(select(Employee).where(Employee.manager_id == mgr.employee_id)), mgr


# --- append-only ----------------------------------------------------------------------------

def test_orm_cannot_update_or_delete_audit_entries(db):
    row = db.scalar(select(AuditLog).limit(1))
    row.action = "tampered"
    with pytest.raises(AuditImmutableError):
        db.flush()
    db.rollback()
    db.delete(db.scalar(select(AuditLog).limit(1)))
    with pytest.raises(AuditImmutableError):
        db.flush()
    db.rollback()


@pytest.mark.parametrize("sql", ["UPDATE audit_logs SET action = 'tampered'",
                                 "DELETE FROM audit_logs"])
def test_database_rejects_audit_changes(db, sql):
    before = db.scalar(select(func.count()).select_from(AuditLog))
    with pytest.raises(IntegrityError, match="append-only"):
        db.execute(text(sql))
    db.rollback()
    assert db.scalar(select(func.count()).select_from(AuditLog)) == before


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_no_api_to_change_audit_entries(client, login, method):
    r = getattr(client, method)(f"{API}/audit-logs/1", headers=login("admin"))
    assert r.status_code == 405


# --- coverage: sensitive actions produce consistent entries -------------------------------

def test_profile_change_records_actor_and_before_after(client, login, db):
    emp_id = _employee_id(db, "employee@identia.local")
    r = client.patch(f"{API}/employees/{emp_id}", json={"job_title": "Senior Analyst"},
                     headers=login("analyst"))
    assert r.status_code == 200
    e = _audits(db, "employee_updated")[0]
    assert e.result == "success" and e.employee_id == emp_id
    assert "Senior Analyst" in e.after_json and e.before_json
    entry = client.get(f"{API}/audit-logs/{e.id}", headers=login("admin")).json()
    assert entry["actor_email"] == "analyst@identia.local"
    assert entry["after"] == {"job_title": "Senior Analyst"}
    assert entry["created_at"].endswith(("Z", "+00:00"))  # explicit UTC for the browser


def test_ticket_and_request_link_related_record(client, login, db):
    h = login("employee")
    t = client.post(f"{API}/tickets", headers=h, json={
        "short_description": "Cannot open the VPN", "description": "VPN says access denied."})
    assert t.status_code == 201
    e = _audits(db, "ticket_created")[0]
    assert (e.related_type, e.related_id) == ("ticket", str(t.json()["id"]))
    held = select(EmployeeGroup.group_id).where(
        EmployeeGroup.employee_id == _employee_id(db, "employee@identia.local"),
        EmployeeGroup.status == "active")
    group = db.scalar(select(AccessGroup).where(AccessGroup.risk_level == "low",
                                                AccessGroup.id.not_in(held)))
    r = client.post(f"{API}/access-requests", headers=h, json={
        "group_id": group.id, "justification": "Need it for the quarterly report."})
    assert r.status_code in (200, 201), r.text
    e = _audits(db, "access_request_created")[0]
    assert e.related_type == "access_request" and e.employee_id == _employee_id(
        db, "employee@identia.local")


def test_failed_login_and_denied_access_are_audited(client, login, db):
    client.post(f"{API}/auth/login", json={"email": "analyst@identia.local", "password": "nope"})
    assert _audits(db, "login_failed")[0].result == "failure"
    r = client.get(f"{API}/audit-logs", headers=login("employee"))
    assert r.status_code == 403
    e = _audits(db, "access_denied")[0]
    assert e.result == "denied" and e.target_id == "/api/v1/audit-logs"
    assert "audit:view" in e.details_json


def test_seed_history_has_failures_and_links(db):
    results = set(db.scalars(select(AuditLog.result)))
    assert {"success", "failure"} <= results
    assert db.scalar(select(func.count()).select_from(AuditLog)
                     .where(AuditLog.related_type == "workflow")) > 0


# --- search, filters, detail ----------------------------------------------------------------

def test_audit_is_admin_only(client, login):
    for role in ("analyst", "manager", "employee"):
        h = login(role)
        for path in ("/audit-logs", "/audit-logs/facets", "/audit-logs/export", "/audit-logs/1"):
            assert client.get(f"{API}{path}", headers=h).status_code == 403, (role, path)


def test_audit_filters(client, login, db):
    h = login("admin")

    def total(**params):
        r = client.get(f"{API}/audit-logs", headers=h, params=params)
        assert r.status_code == 200, r.text
        return r.json()

    everything = total()["total"]
    assert everything > 0
    wf = total(action="workflow_*")
    assert wf["total"] > 0 and all(i["action"].startswith("workflow_") for i in wf["items"])
    assert all(i["result"] == "failure" for i in total(result="failure")["items"])
    today = date.today()
    assert total(date_from=str(today + timedelta(days=1)))["total"] == 0
    assert total(date_from=str(today - timedelta(days=1)), date_to=str(today))["total"] > 0
    emp_id = _employee_id(db, "employee@identia.local")
    for i in total(employee_id=emp_id, limit=100)["items"]:
        assert i["employee_id"] == emp_id
    assert total(q="seed_database")["items"][0]["action"] == "seed_database"
    assert total(q="%")["total"] == 0  # wildcards are literal, not SQL patterns
    bad = client.get(f"{API}/audit-logs", headers=h,
                     params={"date_from": "2026-12-10", "date_to": "2026-12-01"})
    assert bad.status_code == 422
    assert client.get(f"{API}/audit-logs", headers=h,
                      params={"result": "maybe"}).status_code == 422


def test_entry_detail_shows_entity_and_related_history(client, login, db):
    h = login("admin")
    wf_entry = db.scalar(select(AuditLog).where(AuditLog.related_type == "workflow")
                         .order_by(AuditLog.id.desc()))
    d = client.get(f"{API}/audit-logs/{wf_entry.id}", headers=h).json()
    assert d["related_type"] == "workflow"
    assert all(x["related_id"] == wf_entry.related_id for x in d["related_history"])
    assert client.get(f"{API}/audit-logs/999999", headers=h).status_code == 404
    f = client.get(f"{API}/audit-logs/facets", headers=h).json()
    assert "seed_database" in f["actions"] and "failure" in f["results"]


def test_audit_export_matches_filter_and_is_audited(client, login, db):
    h = login("admin")
    params = {"action": "workflow_*"}
    expected = client.get(f"{API}/audit-logs", headers=h, params=params).json()["total"]
    rows = _csv(client.get(f"{API}/audit-logs/export", headers=h, params=params))
    assert len(rows) == expected
    assert {"timestamp", "actor", "action", "result", "previous_state", "new_state",
            "related_type", "related_id"} <= set(rows[0])
    assert all(r["action"].startswith("workflow_") for r in rows)
    e = _audits(db, "audit_exported")[0]
    assert f'"rows": {expected}' in e.details_json


def test_csv_cells_are_formula_safe():
    assert safe_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert safe_cell("@SUM(1)") == "'@SUM(1)"
    assert safe_cell(-5) == "-5"  # numbers stay numbers
    assert safe_cell(None) == "" and safe_cell(True) == "true"


# --- reports --------------------------------------------------------------------------------

def test_report_catalogue_by_role(client, login):
    staff = client.get(f"{API}/reports", headers=login("analyst")).json()
    assert len(staff) == 10 and {r["scope"] for r in staff} == {"organisation"}
    mgr = client.get(f"{API}/reports", headers=login("manager")).json()
    assert [r["id"] for r in mgr] == ["identity_inventory", "group_membership",
                                     "pending_access_requests"]
    assert client.get(f"{API}/reports", headers=login("employee")).status_code == 403
    assert client.get(f"{API}/reports/identity_inventory/export",
                      headers=login("employee")).status_code == 403


@pytest.mark.parametrize("report", ["application_access", "provisioning_failures",
                                    "ticket_status", "sod_conflicts", "risk_events",
                                    "jml_workflows", "access_review_completion", "nope"])
def test_managers_cannot_run_staff_reports(client, login, report):
    h = login("manager")
    assert client.get(f"{API}/reports/{report}", headers=h).status_code == 404
    assert client.get(f"{API}/reports/{report}/export", headers=h).status_code == 404


@pytest.mark.parametrize("report", ["identity_inventory", "group_membership",
                                    "pending_access_requests"])
def test_manager_exports_only_their_team(client, login, db, report):
    _, mgr = _a_report_of_manager(db)
    allowed = {e.employee_number for e in db.scalars(_scope_filter(mgr, select(Employee)))}
    rows = _csv(client.get(f"{API}/reports/{report}/export", headers=login("manager")))
    seen = {r["Employee number"] for r in rows}
    assert seen <= allowed
    if report == "identity_inventory":
        assert seen == allowed
    e = _audits(db, "report_exported")[0]
    assert e.target_id == report and '"scope": "team"' in e.details_json


def test_identity_inventory_is_complete_and_filterable(client, login, db):
    h = login("analyst")
    r = client.get(f"{API}/reports/identity_inventory", headers=h, params={"limit": 500}).json()
    assert r["total"] == db.scalar(select(func.count()).select_from(Employee))
    dept = db.scalar(select(Employee.department_id).limit(1))
    by_dept = client.get(f"{API}/reports/identity_inventory", headers=h,
                         params={"department_id": dept, "limit": 500}).json()
    assert by_dept["total"] == db.scalar(select(func.count()).select_from(Employee)
                                         .where(Employee.department_id == dept))
    term = client.get(f"{API}/reports/identity_inventory", headers=h,
                      params={"status": "terminated", "limit": 500}).json()
    assert term["total"] > 0
    assert {x["employment_status"] for x in term["rows"]} == {"terminated"}


def test_export_matches_json_view(client, login, db):
    h = login("analyst")
    view = client.get(f"{API}/reports/group_membership", headers=h,
                      params={"status": "high", "limit": 500}).json()
    rows = _csv(client.get(f"{API}/reports/group_membership/export", headers=h,
                           params={"status": "high"}))
    assert len(rows) == view["total"] > 0
    assert list(rows[0]) == [c["label"] for c in view["columns"]]
    assert {r["Risk level"] for r in rows} == {"high"}
    active = db.scalar(select(func.count()).select_from(EmployeeGroup)
                       .join(AccessGroup, AccessGroup.id == EmployeeGroup.group_id)
                       .where(EmployeeGroup.status == "active",
                              AccessGroup.risk_level == "high"))
    assert len(rows) == active


def test_export_neutralises_formulas(client, login, db):
    emp_id = _employee_id(db, "employee@identia.local")
    client.patch(f"{API}/employees/{emp_id}", json={"job_title": "=HYPERLINK(\"x\")"},
                 headers=login("analyst"))
    rows = _csv(client.get(f"{API}/reports/identity_inventory/export", headers=login("admin")))
    number = db.get(Employee, emp_id).employee_number
    row = next(r for r in rows if r["Employee number"] == number)
    assert row["Job title"].startswith("'=")


def test_ticket_report_totals(client, login, db):
    r = client.get(f"{API}/reports/ticket_status", headers=login("analyst")).json()
    assert sum(x["total"] for x in r["rows"]) == db.scalar(select(func.count())
                                                          .select_from(Ticket))
    future = client.get(f"{API}/reports/ticket_status", headers=login("analyst"),
                        params={"date_from": str(date.today() + timedelta(days=1))}).json()
    assert future["total"] == 0


def test_provisioning_failures_come_from_the_audit_trail(client, login):
    r = client.get(f"{API}/reports/provisioning_failures", headers=login("analyst")).json()
    sources = {x["source"] for x in r["rows"]}
    assert sources == {"JML workflow", "Access request"}
    assert all(x["error"] and x["audit_id"] for x in r["rows"])


def test_pending_requests_and_review_reports(client, login):
    h = login("analyst")
    pending = client.get(f"{API}/reports/pending_access_requests", headers=h).json()
    assert pending["total"] > 0
    assert {x["status"] for x in pending["rows"]} <= {"pending", "approved", "provisioning_failed"}
    reviews = client.get(f"{API}/reports/access_review_completion", headers=h).json()
    assert {x["status"] for x in reviews["rows"]} == {"active", "completed"}
    done = next(x for x in reviews["rows"] if x["status"] == "completed")
    assert done["percent_complete"] == 100.0

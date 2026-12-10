import pytest
from sqlalchemy import select

from app.models import (
    AccessGroup,
    AccessRequest,
    Application,
    AuditLog,
    Department,
    Employee,
    EmployeeGroup,
    Workflow,
)
from app.services import role_mapping

API = "/api/v1/workflows"


def _dept(db, name):
    return db.scalar(select(Department).where(Department.name == name))


def _head(db, dept):
    return db.scalar(select(Employee).where(Employee.department_id == dept.id,
                                            Employee.manager_id.is_(None)))


def _group(db, name):
    return db.scalar(select(AccessGroup).where(AccessGroup.name == name))


def _joiner(db, n=1, dept="Engineering", extra=()):
    d = _dept(db, dept)
    return {"employee_number": f"SYN-90{n:02d}", "name": f"Test Joiner {n}",
            "email": f"joiner{n}@identia.local", "job_title": "Engineer",
            "department_id": d.id, "manager_id": _head(db, d).id,
            "ad_username": f"syn_joiner_{n}", "start_date": "2027-02-01",
            "reason": "New hire for testing", "additional_group_ids": list(extra)}


def _active(db, emp_id):
    return role_mapping.active_group_ids(db, emp_id)


def _set_connector(client, login, app_name, status, db):
    app = db.scalar(select(Application).where(Application.name == app_name))
    r = client.post(f"{API}/connectors/{app.id}", json={"status": status}, headers=login("admin"))
    assert r.status_code == 200


# --- joiner -------------------------------------------------------------------------------

def test_joiner_creates_identity_account_and_birthright_access(client, login, db):
    r = client.post(f"{API}/joiner", json=_joiner(db), headers=login("analyst"))
    assert r.status_code == 201, r.text
    wf = r.json()
    assert wf["status"] == "completed" and wf["steps_done"] == wf["steps_total"]
    names = [s["step_name"] for s in wf["steps"]]
    assert names[:5] == ["Receive new identity", "Validate mandatory attributes",
                         "Identify department and manager", "Create directory account",
                         "Generate access recommendations"]
    emp = db.get(Employee, wf["employee_id"])
    assert emp.ad_account_enabled and emp.ad_must_change_password
    expected = role_mapping.department_groups(db, emp.department_id)
    assert expected and _active(db, emp.id) == expected
    assert sorted(wf["report"]["outcome"]["granted"]) == sorted(
        g["group_name"] for g in role_mapping.describe_groups(db, expected))
    recs = next(s for s in wf["steps"] if s["step_name"] == "Generate access recommendations")
    assert "Engineer" in recs["result"]["roles"]


def test_joiner_privileged_access_waits_for_approval_then_provisions(client, login, db):
    admin_group = _group(db, "CloudVault - Administrator")
    analyst = login("analyst")
    wf = client.post(f"{API}/joiner", json=_joiner(db, 2, extra=[admin_group.id]),
                     headers=analyst).json()
    assert wf["status"] == "awaiting_approval"
    approval = next(s for s in wf["steps"] if s["step_type"] == "approval")
    gated = next(s for s in wf["steps"] if s["step_type"] == "grant" and s["access_request_id"])
    assert approval["status"] == "awaiting_approval" and gated["status"] == "pending"
    assert admin_group.id not in _active(db, wf["employee_id"])

    # The analyst who started the workflow raised the request: no self-approval.
    rid = approval["access_request_id"]
    r = client.post(f"/api/v1/access-requests/{rid}/decision", json={"decision": "approved"},
                    headers=analyst)
    assert r.status_code == 403

    # Privileged: the joiner's line manager approves first, then a separate IAM approver.
    head = db.get(Employee, db.get(Employee, wf["employee_id"]).manager_id)
    r = client.post(f"/api/v1/access-requests/{rid}/decision", json={"decision": "approved"},
                    headers=login.as_email(head.email))
    assert r.status_code == 200 and r.json()["current_stage"] == "iam"
    assert client.get(f"{API}/{wf['id']}", headers=analyst).json()["status"] == "awaiting_approval"
    r = client.post(f"/api/v1/access-requests/{rid}/decision", json={"decision": "approved"},
                    headers=login("admin"))
    assert r.status_code == 200
    done = client.get(f"{API}/{wf['id']}", headers=analyst).json()
    assert done["status"] == "completed"
    db.expire_all()
    assert admin_group.id in _active(db, wf["employee_id"])
    assert db.get(AccessRequest, rid).status == "fulfilled"


def test_rejected_request_is_never_provisioned(client, login, db):
    admin_group = _group(db, "CloudVault - Administrator")
    wf = client.post(f"{API}/joiner", json=_joiner(db, 3, extra=[admin_group.id]),
                     headers=login("analyst")).json()
    rid = next(s["access_request_id"] for s in wf["steps"] if s["step_type"] == "approval")
    client.post(f"/api/v1/access-requests/{rid}/decision",
                json={"decision": "rejected", "comments": "Not needed"}, headers=login("admin"))
    done = client.get(f"{API}/{wf['id']}", headers=login("analyst")).json()
    assert done["status"] == "completed"
    statuses = {s["step_type"]: s["status"] for s in done["steps"] if s["access_request_id"]}
    assert statuses == {"approval": "rejected", "grant": "skipped"}
    assert done["report"]["outcome"]["not_provisioned"]
    db.expire_all()
    assert admin_group.id not in _active(db, wf["employee_id"])


def test_joiner_validation_and_duplicates(client, login, db):
    h = login("analyst")
    assert client.post(f"{API}/joiner", json=_joiner(db, 4), headers=h).status_code == 201
    dup = _joiner(db, 4)
    assert client.post(f"{API}/joiner", json=dup, headers=h).status_code == 409
    bad = {**_joiner(db, 5), "department_id": 9999}
    assert client.post(f"{API}/joiner", json=bad, headers=h).status_code == 422
    missing = _joiner(db, 6)
    del missing["start_date"]
    assert client.post(f"{API}/joiner", json=missing, headers=h).status_code == 422
    terminated_mgr = db.scalar(select(Employee).where(Employee.employment_status == "terminated"))
    r = client.post(f"{API}/joiner", json={**_joiner(db, 7), "manager_id": terminated_mgr.id},
                    headers=h)
    assert r.status_code == 422


def test_idempotency_key_prevents_duplicate_workflows(client, login, db):
    h = {**login("analyst"), "Idempotency-Key": "joiner-test-key-1"}
    first = client.post(f"{API}/joiner", json=_joiner(db, 8), headers=h)
    second = client.post(f"{API}/joiner", json=_joiner(db, 8), headers=h)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert db.query(Employee).filter(Employee.employee_number == "SYN-9008").count() == 1
    assert db.query(Workflow).filter(Workflow.idempotency_key == "joiner-test-key-1").count() == 1


# --- mover --------------------------------------------------------------------------------

def _engineer(db):
    eng = _dept(db, "Engineering")
    return db.scalar(select(Employee).where(
        Employee.department_id == eng.id, Employee.employment_status == "active",
        Employee.manager_id.is_not(None)).order_by(Employee.id.desc()))


def test_mover_preview_and_access_difference(client, login, db):
    emp = _engineer(db)
    fin = _dept(db, "Finance")
    before = _active(db, emp.id)
    body = {"employee_id": emp.id, "department_id": fin.id, "manager_id": _head(db, fin).id,
            "job_title": "Finance Specialist", "reason": "Transfer to Finance"}
    h = login("analyst")
    diff = client.post(f"{API}/mover/preview", json=body, headers=h).json()
    names = {k: {g["group_name"] for g in v} for k, v in diff.items() if k != "target_roles"}
    assert "CodeForge - Standard User" in names["remove"]
    assert "LedgerFlow - Standard User" in names["request"]
    assert "IdentiaCore Directory - Standard User" in names["retain"]  # baseline role
    assert db.get(Employee, emp.id).department_id != fin.id  # preview changes nothing

    wf = client.post(f"{API}/mover", json=body, headers=h).json()
    assert wf["status"] == "completed"
    db.expire_all()
    moved = db.get(Employee, emp.id)
    assert moved.department_id == fin.id and moved.job_title == "Finance Specialist"
    after = _active(db, emp.id)
    removed = {g["group_id"] for g in diff["remove"]}
    requested = {g["group_id"] for g in diff["request"]}
    review = {g["group_id"] for g in diff["review"]}
    assert after == (before - removed) | requested
    assert review <= after  # individually requested access is kept for review
    assert wf["report"]["difference"]["remove"] == diff["remove"]


def test_mover_rules(client, login, db):
    h = login("analyst")
    emp = _engineer(db)
    same = {"employee_id": emp.id, "department_id": emp.department_id,
            "manager_id": emp.manager_id, "reason": "No real change"}
    assert client.post(f"{API}/mover", json=same, headers=h).status_code == 422
    term = db.scalar(select(Employee).where(Employee.employment_status == "terminated"))
    fin = _dept(db, "Finance")
    r = client.post(f"{API}/mover", json={"employee_id": term.id, "department_id": fin.id,
                                          "reason": "Should fail"}, headers=h)
    assert r.status_code == 409


# --- leaver, failures and retries ---------------------------------------------------------

def _clinical_employee(db):
    clin = _dept(db, "Clinical Operations")
    return db.scalar(select(Employee).where(
        Employee.department_id == clin.id, Employee.employment_status == "active",
        Employee.manager_id.is_not(None)).order_by(Employee.id.desc()))


def test_leaver_disables_and_revokes_but_keeps_history(client, login, db):
    emp = _clinical_employee(db)
    held = _active(db, emp.id)
    assert held
    wf = client.post(f"{API}/leaver", json={"employee_id": emp.id,
                                            "termination_date": "2026-12-31",
                                            "reason": "Resigned"}, headers=login("analyst")).json()
    assert wf["status"] == "completed"
    db.expire_all()
    gone = db.get(Employee, emp.id)
    assert gone is not None  # never deleted
    assert gone.employment_status == "terminated" and not gone.ad_account_enabled
    assert _active(db, emp.id) == set()
    rows = db.scalars(select(EmployeeGroup).where(EmployeeGroup.employee_id == emp.id)).all()
    assert {r.group_id for r in rows} >= held and all(r.status == "removed" for r in rows)
    assert len(wf["report"]["outcome"]["revoked"]) == len(held)
    actions = [a.action for a in db.scalars(select(AuditLog).where(
        AuditLog.target_type == "workflow", AuditLog.target_id == str(wf["id"])))]
    assert actions[0] == "workflow_started" and "workflow_completed" in actions


def test_failure_is_visible_and_retry_is_idempotent(client, login, db):
    emp = _clinical_employee(db)
    care = _group(db, "CareChart Sim - Standard User")
    assert care.id in _active(db, emp.id)
    h = login("analyst")
    _set_connector(client, login, "CareChart Sim", "offline", db)
    wf = client.post(f"{API}/leaver", json={"employee_id": emp.id,
                                            "termination_date": "2026-12-31",
                                            "reason": "Contract ended"}, headers=h).json()
    assert wf["status"] == "failed"
    failed = [s for s in wf["steps"] if s["status"] == "failed"]
    assert len(failed) == 1 and "offline" in failed[0]["error_message"]
    assert failed[0]["can_retry"]
    # Other revocations continued despite the failure; the report is pending completion.
    others = [s for s in wf["steps"] if s["step_type"] == "revoke" and s["status"] == "completed"]
    assert others
    assert wf["steps"][-1]["status"] == "pending"

    # Retry while still offline: fails again, attempt counted.
    r = client.post(f"{API}/{wf['id']}/steps/{failed[0]['id']}/retry", headers=h).json()
    step = next(s for s in r["steps"] if s["id"] == failed[0]["id"])
    assert step["status"] == "failed" and step["attempts"] == 2

    _set_connector(client, login, "CareChart Sim", "online", db)
    r = client.post(f"{API}/{wf['id']}/steps/{failed[0]['id']}/retry", headers=h).json()
    assert r["status"] == "completed"
    db.expire_all()
    assert care.id not in _active(db, emp.id)

    # Completed steps can never be re-run, so provisioning is never duplicated.
    assert client.post(f"{API}/{wf['id']}/steps/{failed[0]['id']}/retry",
                       headers=h).status_code == 409
    revokes = [a for a in db.scalars(select(AuditLog).where(
        AuditLog.action == "access_revoked", AuditLog.target_id == str(emp.id)))
        if f'"group_id": {care.id}' in a.details_json]
    assert len(revokes) == 1


def test_retry_limit(client, login, db):
    emp = _clinical_employee(db)
    h = login("analyst")
    _set_connector(client, login, "CareChart Sim", "offline", db)
    wf = client.post(f"{API}/leaver", json={"employee_id": emp.id,
                                            "termination_date": "2026-12-31",
                                            "reason": "Contract ended"}, headers=h).json()
    sid = next(s["id"] for s in wf["steps"] if s["status"] == "failed")
    for _ in range(2):
        client.post(f"{API}/{wf['id']}/steps/{sid}/retry", headers=h)
    r = client.post(f"{API}/{wf['id']}/steps/{sid}/retry", headers=h)
    assert r.status_code == 409 and "limit" in r.json()["message"]


def test_one_open_workflow_per_identity(client, login, db):
    emp = _clinical_employee(db)
    h = login("analyst")
    _set_connector(client, login, "CareChart Sim", "offline", db)
    body = {"employee_id": emp.id, "termination_date": "2026-12-31", "reason": "Contract ended"}
    assert client.post(f"{API}/leaver", json=body, headers=h).json()["status"] == "failed"
    assert client.post(f"{API}/leaver", json=body, headers=h).status_code == 409


def test_cancel_withdraws_pending_requests(client, login, db):
    admin_group = _group(db, "CloudVault - Administrator")
    h = login("analyst")
    wf = client.post(f"{API}/joiner", json=_joiner(db, 9, extra=[admin_group.id]),
                     headers=h).json()
    rid = next(s["access_request_id"] for s in wf["steps"] if s["step_type"] == "approval")
    r = client.post(f"{API}/{wf['id']}/cancel", json={"reason": "Offer withdrawn"}, headers=h)
    assert r.json()["status"] == "cancelled"
    db.expire_all()
    assert db.get(AccessRequest, rid).status == "cancelled"
    assert client.post(f"{API}/{wf['id']}/cancel", json={"reason": "Again please"},
                       headers=h).status_code == 409


def test_leaver_cannot_target_self(client, login, db):
    from app.models import AppUser
    mgr_user = db.scalar(select(AppUser).where(AppUser.email == "admin@identia.local"))
    linked = select(AppUser.employee_id).where(AppUser.employee_id.is_not(None))
    me = db.scalar(select(Employee).where(Employee.employment_status == "active",
                                          Employee.id.notin_(linked)))
    mgr_user.employee_id = me.id
    db.commit()
    r = client.post(f"{API}/leaver", json={"employee_id": me.id, "termination_date": "2026-12-31",
                                           "reason": "Self offboarding"}, headers=login("admin"))
    assert r.status_code == 403


@pytest.mark.parametrize("role", ["employee", "manager"])
def test_workflows_require_staff(client, login, role):
    h = login(role)
    assert client.get(API, headers=h).status_code == 403
    assert client.post(f"{API}/leaver", json={"employee_id": 1, "termination_date": "2026-12-31",
                                              "reason": "Not allowed"}, headers=h).status_code == 403


def test_only_admin_controls_connectors(client, login, db):
    app = db.scalar(select(Application))
    r = client.post(f"{API}/connectors/{app.id}", json={"status": "offline"},
                    headers=login("analyst"))
    assert r.status_code == 403
    assert client.get(f"{API}/connectors", headers=login("analyst")).status_code == 200


def test_seeded_workflows_cover_each_outcome(client, login):
    page = client.get(f"{API}?limit=100", headers=login("analyst")).json()
    seen = {(w["workflow_type"], w["status"]) for w in page["items"]}
    assert {("joiner", "completed"), ("joiner", "awaiting_approval"), ("mover", "completed"),
            ("leaver", "completed"), ("leaver", "failed")} <= seen
    failed = next(w for w in page["items"] if w["status"] == "failed")
    detail = client.get(f"{API}/{failed['id']}", headers=login("analyst")).json()
    step = next(s for s in detail["steps"] if s["status"] == "failed")
    r = client.post(f"{API}/{failed['id']}/steps/{step['id']}/retry", headers=login("analyst"))
    assert r.json()["status"] == "completed"  # connector is back online after seeding

from sqlalchemy import select

from app.models import (
    AccessGroup,
    AccessRequest,
    AppUser,
    AuditLog,
    Employee,
    EmployeeGroup,
)
from app.services.approval_service import stages_for

API = "/api/v1/access-requests"


def _ids(db):
    users = {u.email.split("@")[0]: u for u in db.scalars(select(AppUser)).all()}
    standard = db.scalar(select(AccessGroup).where(AccessGroup.risk_level == "low"))
    privileged = db.scalar(select(AccessGroup).where(AccessGroup.risk_level == "high"))
    return users, standard, privileged


def _request(db, *, employee_id, requested_by, group, status="pending"):
    req = AccessRequest(employee_id=employee_id, requested_by=requested_by.id,
                        group_id=group.id, justification="synthetic test", status=status,
                        current_stage="manager" if status == "pending" else None,
                        required_stages=stages_for("grant", group))
    db.add(req)
    db.commit()
    return req.id


def _report_of_manager(db, users):
    return db.scalar(select(Employee).where(Employee.manager_id == users["manager"].employee_id))


def decide(client, headers, req_id, decision="approved", comments="Reviewed (test)."):
    return client.post(f"{API}/{req_id}/decision",
                       json={"decision": decision, "comments": comments}, headers=headers)


def test_manager_approves_standard_request_for_direct_report(client, login, db):
    users, standard, _ = _ids(db)
    report = _report_of_manager(db, users)
    rid = _request(db, employee_id=report.id, requested_by=users["analyst"], group=standard)
    r = decide(client, login("manager"), rid)
    assert r.status_code == 200 and r.json()["status"] == "approved"


def test_approval_does_not_provision_access(client, login, db):
    users, standard, _ = _ids(db)
    report = _report_of_manager(db, users)
    rid = _request(db, employee_id=report.id, requested_by=users["analyst"], group=standard)
    before = db.query(EmployeeGroup).count()
    assert decide(client, login("manager"), rid).status_code == 200
    db.expire_all()
    assert db.query(EmployeeGroup).count() == before


def test_requester_cannot_approve_own_privileged_request(client, login, db):
    users, _, privileged = _ids(db)
    report = _report_of_manager(db, users)
    rid = _request(db, employee_id=report.id, requested_by=users["analyst"], group=privileged)
    assert decide(client, login("analyst"), rid).status_code == 403
    db.expire_all()
    assert db.get(AccessRequest, rid).status == "pending"
    assert "approval_denied" in {a.action for a in db.scalars(select(AuditLog)).all()}


def test_privileged_request_needs_manager_then_separate_iam_approval(client, login, db):
    users, _, privileged = _ids(db)
    report = _report_of_manager(db, users)
    rid = _request(db, employee_id=report.id, requested_by=users["employee"], group=privileged)
    r = decide(client, login("manager"), rid)
    assert r.status_code == 200
    assert r.json()["status"] == "pending" and r.json()["current_stage"] == "iam"
    # The manager cannot also give the IAM approval.
    assert decide(client, login("manager"), rid).status_code == 403
    r = decide(client, login("analyst"), rid)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    stages = [a["stage"] for a in r.json()["approvals"]]
    assert stages == ["manager", "iam"]


def test_same_person_cannot_approve_both_stages(client, login, db):
    users, _, privileged = _ids(db)
    report = _report_of_manager(db, users)
    rid = _request(db, employee_id=report.id, requested_by=users["manager"], group=privileged)
    h = login("analyst")
    assert decide(client, h, rid).json()["current_stage"] == "iam"
    assert decide(client, h, rid).status_code == 403
    r = decide(client, login("admin"), rid)
    assert r.status_code == 200 and r.json()["status"] == "approved"


def test_rejection_requires_comment(client, login, db):
    users, standard, _ = _ids(db)
    report = _report_of_manager(db, users)
    rid = _request(db, employee_id=report.id, requested_by=users["analyst"], group=standard)
    assert decide(client, login("manager"), rid, "rejected", comments="  ").status_code == 422


def test_user_cannot_approve_access_to_own_identity(client, login, db):
    users, standard, _ = _ids(db)
    rid = _request(db, employee_id=users["manager"].employee_id,
                   requested_by=users["analyst"], group=standard)
    assert decide(client, login("manager"), rid).status_code == 403


def test_manager_cannot_decide_outside_reporting_scope(client, login, db):
    users, standard, _ = _ids(db)
    outsider = db.scalar(
        select(Employee).where(Employee.manager_id != users["manager"].employee_id,
                               Employee.id != users["manager"].employee_id)
    )
    rid = _request(db, employee_id=outsider.id, requested_by=users["analyst"], group=standard)
    assert decide(client, login("manager"), rid).status_code == 403


def test_employee_cannot_approve(client, login, db):
    users, standard, _ = _ids(db)
    report = _report_of_manager(db, users)
    rid = _request(db, employee_id=report.id, requested_by=users["analyst"], group=standard)
    assert decide(client, login("employee"), rid).status_code == 403


def test_decision_is_final(client, login, db):
    users, standard, _ = _ids(db)
    report = _report_of_manager(db, users)
    rid = _request(db, employee_id=report.id, requested_by=users["analyst"], group=standard)
    h = login("manager")
    assert decide(client, h, rid, "rejected").status_code == 200
    assert decide(client, h, rid, "approved").status_code == 409
    db.expire_all()
    assert db.get(AccessRequest, rid).status == "rejected"


def test_invalid_decision_and_missing_request(client, login):
    h = login("analyst")
    assert client.post(f"{API}/1/decision", json={"decision": "maybe"}, headers=h).status_code == 422
    assert decide(client, h, 99999).status_code == 404

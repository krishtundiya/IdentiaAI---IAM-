import json

from sqlalchemy import select

from app.models import (
    AccessGroup,
    AccessRequest,
    Application,
    AppUser,
    AuditLog,
    Employee,
    EmployeeGroup,
    GroupEntitlement,
    SodRule,
    WorkflowStep,
)
from app.services import role_mapping

API = "/api/v1/access-requests"


def _user(db, prefix):
    return db.scalar(select(AppUser).where(AppUser.email.startswith(prefix + "@")))


def _other_report(db, mgr):
    """A direct report of the manager login that is not the employee login."""
    me = _user(db, "employee").employee_id
    return db.scalar(select(Employee).where(Employee.manager_id == mgr.employee_id,
                                            Employee.id != me,
                                            Employee.employment_status == "active"))


def _free_group(db, emp_id, risk="low"):
    held = role_mapping.active_group_ids(db, emp_id)
    return db.scalar(select(AccessGroup).where(AccessGroup.risk_level == risk,
                                               AccessGroup.id.notin_(held or {0}))
                     .order_by(AccessGroup.id))


def _submit(client, headers, group_id, employee_id=None, request_type="grant"):
    body = {"group_id": group_id, "request_type": request_type,
            "justification": "Needed for synthetic test work."}
    if employee_id is not None:
        body["employee_id"] = employee_id
    return client.post(API, json=body, headers=headers)


def _approve(client, headers, rid):
    return client.post(f"{API}/{rid}/decision",
                       json={"decision": "approved", "comments": "ok"}, headers=headers)


def _approved_request(client, login, db, risk="low"):
    """Employee requests a standard group for themself; the analyst approves it."""
    emp_id = _user(db, "employee").employee_id
    group = _free_group(db, emp_id, risk)
    r = _submit(client, login("employee"), group.id)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert _approve(client, login("analyst"), rid).json()["status"] == "approved"
    return rid, emp_id, group


def _active(db, emp_id):
    db.expire_all()
    return role_mapping.active_group_ids(db, emp_id)


def test_employee_requests_access_for_self(client, login, db):
    emp_id = _user(db, "employee").employee_id
    group = _free_group(db, emp_id)
    r = _submit(client, login("employee"), group.id)
    assert r.status_code == 201
    body = r.json()
    assert body["employee_id"] == emp_id and body["status"] == "pending"
    assert body["current_stage"] == "manager" and body["required_stages"] == 1
    assert body["can_cancel"] and not body["can_decide"] and not body["can_provision"]


def test_privileged_request_requires_two_stages(client, login, db):
    emp_id = _user(db, "employee").employee_id
    group = _free_group(db, emp_id, "high")
    r = _submit(client, login("employee"), group.id)
    assert r.json()["required_stages"] == 2 and r.json()["privileged"]


def test_employee_cannot_request_for_someone_else(client, login, db):
    other = db.scalar(select(Employee).where(Employee.id != _user(db, "employee").employee_id,
                                             Employee.employment_status == "active"))
    r = _submit(client, login("employee"), _free_group(db, other.id).id, employee_id=other.id)
    assert r.status_code == 403


def test_manager_requests_for_direct_report(client, login, db):
    mgr = _user(db, "manager")
    report = _other_report(db, mgr)
    r = _submit(client, login("manager"), _free_group(db, report.id).id, employee_id=report.id)
    assert r.status_code == 201
    # It shows up in the manager's own list and is visible to the subject's manager.
    items = client.get(API, params={"scope": "mine"}, headers=login("manager")).json()["items"]
    assert r.json()["id"] in {i["id"] for i in items}


def test_duplicate_and_already_held_requests_are_refused(client, login, db):
    emp_id = _user(db, "employee").employee_id
    group = _free_group(db, emp_id)
    h = login("employee")
    assert _submit(client, h, group.id).status_code == 201
    assert _submit(client, h, group.id).status_code == 409
    held = next(iter(role_mapping.active_group_ids(db, emp_id)))
    assert _submit(client, h, held).status_code == 409
    # Revoking something not held is refused too.
    assert _submit(client, h, _free_group(db, emp_id, "high").id,
                   request_type="revoke").status_code == 409


def test_request_scope_is_enforced(client, login, db):
    mgr = _user(db, "manager")
    report = _other_report(db, mgr)
    rid = _submit(client, login("analyst"), _free_group(db, report.id).id,
                  employee_id=report.id).json()["id"]
    assert client.get(f"{API}/{rid}", headers=login("employee")).status_code == 404
    assert client.get(f"{API}/{rid}", headers=login("manager")).status_code == 200
    mine = client.get(API, params={"scope": "all"}, headers=login("employee")).json()["items"]
    emp = _user(db, "employee")
    assert all(i["employee_id"] == emp.employee_id or i["requested_by_name"] == emp.full_name
               for i in mine)
    queue = client.get(API, params={"scope": "approvals"}, headers=login("manager")).json()
    assert rid in {i["id"] for i in queue["items"]}
    detail = client.get(f"{API}/{rid}", headers=login("manager")).json()
    assert detail["can_decide"]


def test_approval_alone_does_not_provision_then_provision_fulfils(client, login, db):
    rid, emp_id, group = _approved_request(client, login, db)
    assert group.id not in _active(db, emp_id)
    assert client.post(f"{API}/{rid}/provision", headers=login("employee")).status_code == 403
    assert client.post(f"{API}/{rid}/provision", headers=login("manager")).status_code == 403
    r = client.post(f"{API}/{rid}/provision", headers=login("analyst"))
    assert r.status_code == 200
    assert r.json()["status"] == "fulfilled" and r.json()["provisioned_at"]
    assert all(c["passed"] for c in r.json()["policy_checks"])
    assert group.id in _active(db, emp_id)
    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.target_id == str(rid))))
    assert {"access_request_created", "access_request_approved",
            "access_request_fulfilled"} <= actions
    # Fulfilled is final.
    assert client.post(f"{API}/{rid}/provision", headers=login("analyst")).status_code == 409


def test_pending_rejected_and_cancelled_requests_never_provision(client, login, db):
    emp_id = _user(db, "employee").employee_id
    groups = db.scalars(select(AccessGroup).where(
        AccessGroup.risk_level == "low",
        AccessGroup.id.notin_(role_mapping.active_group_ids(db, emp_id))).limit(3)).all()
    h, analyst = login("employee"), login("analyst")
    pending = _submit(client, h, groups[0].id).json()["id"]
    rejected = _submit(client, h, groups[1].id).json()["id"]
    client.post(f"{API}/{rejected}/decision",
                json={"decision": "rejected", "comments": "Not justified"}, headers=analyst)
    cancelled = _submit(client, h, groups[2].id).json()["id"]
    r = client.post(f"{API}/{cancelled}/cancel", json={"reason": "No longer needed"}, headers=h)
    assert r.json()["status"] == "cancelled"
    for rid in (pending, rejected, cancelled):
        assert client.post(f"{API}/{rid}/provision", headers=analyst).status_code == 409
    assert not {g.id for g in groups} & _active(db, emp_id)


def test_only_requester_or_subject_can_cancel(client, login, db):
    mgr = _user(db, "manager")
    report = _other_report(db, mgr)
    rid = _submit(client, login("manager"), _free_group(db, report.id).id,
                  employee_id=report.id).json()["id"]
    # The employee login can't even see it; IAM staff may cancel.
    assert client.post(f"{API}/{rid}/cancel", json={"reason": "x" * 5},
                       headers=login("employee")).status_code == 404
    r = client.post(f"{API}/{rid}/cancel", json={"reason": "Raised in error"},
                    headers=login("manager"))
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert client.post(f"{API}/{rid}/cancel", json={"reason": "again"},
                       headers=login("manager")).status_code == 409


def test_connector_offline_fails_then_retry_fulfils(client, login, db):
    rid, emp_id, group = _approved_request(client, login, db)
    app = db.get(Application, group.application_id)
    admin, analyst = login("admin"), login("analyst")
    client.post(f"/api/v1/workflows/connectors/{app.id}", json={"status": "offline"}, headers=admin)
    r = client.post(f"{API}/{rid}/provision", headers=analyst)
    assert r.json()["status"] == "provisioning_failed" and r.json()["provisioning_error"]
    assert r.json()["can_provision"]
    assert group.id not in _active(db, emp_id)
    client.post(f"/api/v1/workflows/connectors/{app.id}", json={"status": "online"}, headers=admin)
    r = client.post(f"{API}/{rid}/provision", headers=analyst)
    assert r.json()["status"] == "fulfilled"
    assert group.id in _active(db, emp_id)


def test_disabled_account_blocks_provisioning(client, login, db):
    rid, emp_id, group = _approved_request(client, login, db)
    emp = db.get(Employee, emp_id)
    emp.ad_account_enabled = False
    db.commit()
    r = client.post(f"{API}/{rid}/provision", headers=login("analyst"))
    body = r.json()
    assert body["status"] == "policy_blocked"
    failed = [c["check"] for c in body["policy_checks"] if not c["passed"]]
    assert failed == ["Directory account is enabled"]
    assert group.id not in _active(db, emp_id)
    # policy_blocked is final.
    assert client.post(f"{API}/{rid}/provision", headers=login("analyst")).status_code == 409


def test_sod_conflict_blocks_provisioning(client, login, db):
    rule = db.scalar(select(SodRule).order_by(SodRule.id))
    group_a = db.scalar(select(GroupEntitlement.group_id)
                        .where(GroupEntitlement.entitlement_id == rule.entitlement_a_id))
    group_b = db.scalar(select(GroupEntitlement.group_id).where(
        GroupEntitlement.entitlement_id == rule.entitlement_b_id,
        GroupEntitlement.group_id != group_a))
    assert group_a and group_b, "seed must map SoD entitlements to separate groups"
    emp_id = _user(db, "employee").employee_id
    for gid in (group_a, group_b):  # start from a clean state for these two groups
        for m in db.scalars(select(EmployeeGroup).where(EmployeeGroup.employee_id == emp_id,
                                                        EmployeeGroup.group_id == gid)):
            db.delete(m)
    db.add(EmployeeGroup(employee_id=emp_id, group_id=group_a, status="active"))
    db.commit()
    r = _submit(client, login("employee"), group_b)
    rid = r.json()["id"]
    analyst = login("analyst")
    _approve(client, analyst, rid)
    if r.json()["required_stages"] == 2:
        _approve(client, login("admin"), rid)
    r = client.post(f"{API}/{rid}/provision", headers=analyst)
    assert r.json()["status"] == "policy_blocked"
    assert rule.name in r.json()["provisioning_error"]
    assert group_b not in _active(db, emp_id)


def test_revoke_request_removes_access_after_approval(client, login, db):
    emp_id = _user(db, "employee").employee_id
    held = sorted(role_mapping.active_group_ids(db, emp_id))[0]
    r = _submit(client, login("employee"), held, request_type="revoke")
    assert r.status_code == 201 and r.json()["required_stages"] == 1
    rid = r.json()["id"]
    analyst = login("analyst")
    _approve(client, analyst, rid)
    r = client.post(f"{API}/{rid}/provision", headers=analyst)
    assert r.json()["status"] == "fulfilled"
    assert held not in _active(db, emp_id)


def test_workflow_managed_request_cannot_be_provisioned_manually(client, login, db):
    rid = db.scalar(select(AccessRequest.id).join(
        WorkflowStep, WorkflowStep.access_request_id == AccessRequest.id))
    req = db.get(AccessRequest, rid)
    req.status = "approved"
    db.commit()
    r = client.post(f"{API}/{rid}/provision", headers=login("analyst"))
    assert r.status_code == 409 and "workflow" in r.json()["message"].lower()


def test_policy_results_are_stored(client, login, db):
    rid, _, _ = _approved_request(client, login, db)
    client.post(f"{API}/{rid}/provision", headers=login("analyst"))
    db.expire_all()
    checks = json.loads(db.get(AccessRequest, rid).policy_result_json)
    assert {c["check"] for c in checks} >= {"Request is approved", "Identity is active"}


def test_policy_failure_message_names_the_failed_check():
    """Phase 14: the bare check name ("No segregation-of-duties conflict: ...") read as a pass."""
    from app.services.access_request_service import policy_failure_message
    msg = policy_failure_message([
        {"check": "Identity is active", "passed": True, "detail": "active"},
        {"check": "No segregation-of-duties conflict", "passed": False,
         "detail": "Payment Creation vs Payment Approval"},
    ])
    assert msg == ("Policy check failed: No segregation-of-duties conflict "
                   "(Payment Creation vs Payment Approval)")

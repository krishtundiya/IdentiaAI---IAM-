from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import (
    AccessGroup,
    AccessRequest,
    AppUser,
    AuditLog,
    Employee,
    EmployeeGroup,
    OrganizationalUnit,
)
from app.services.nl_directory_search import UnsupportedQuery, parse

API = "/api/v1/directory"
R = {"reason": "synthetic test"}


def _active_user(db, **extra) -> Employee:
    stmt = select(Employee).where(Employee.employment_status == "active",
                                  Employee.ad_account_enabled.is_(True),
                                  Employee.ad_account_locked.is_(False))
    for k, v in extra.items():
        stmt = stmt.where(getattr(Employee, k) == v)
    return db.scalar(stmt)


def _actions(db, emp_id) -> list[str]:
    return [a.action for a in db.scalars(
        select(AuditLog).where(AuditLog.target_type == "employee",
                               AuditLog.target_id == str(emp_id))
        .order_by(AuditLog.id)).all()]


# --- permissions -----------------------------------------------------------------------

def test_directory_requires_iam_staff(client, login):
    for role in ("employee", "manager"):
        h = login(role)
        assert client.get(f"{API}/users", headers=h).status_code == 403
        assert client.post(f"{API}/users/1/unlock", json=R, headers=h).status_code == 403
    assert client.get(f"{API}/users").status_code == 401
    assert client.get(f"{API}/users", headers=login("analyst")).status_code == 200


# --- listing and filters ----------------------------------------------------------------

def test_seeded_directory_shape(client, login, db):
    h = login("analyst")
    ous = client.get(f"{API}/ous", headers=h).json()
    assert {"IDENTIA", "Users", "Disabled Accounts"} <= {o["name"] for o in ous}
    assert sum(o["user_count"] for o in ous) == db.query(Employee).count()
    terminated = db.scalars(select(Employee).where(
        Employee.employment_status == "terminated")).all()
    assert terminated and all(not e.ad_account_enabled for e in terminated)


def test_filters_distinguish_locked_and_disabled(client, login, db):
    h = login("analyst")
    locked = client.get(f"{API}/users?locked=true&limit=100", headers=h).json()
    assert locked["total"] > 0 and all(u["ad_account_locked"] for u in locked["items"])
    disabled = client.get(f"{API}/users?enabled=false&limit=100", headers=h).json()
    assert disabled["total"] > 0 and all(not u["ad_account_enabled"] for u in disabled["items"])
    assert {u["id"] for u in locked["items"]} != {u["id"] for u in disabled["items"]}


def test_group_and_privileged_filters(client, login, db):
    h = login("analyst")
    priv_group = db.scalar(select(AccessGroup).where(AccessGroup.risk_level == "high"))
    members = client.get(f"{API}/groups/{priv_group.id}/members", headers=h).json()
    by_group = client.get(f"{API}/users?group_id={priv_group.id}&limit=100", headers=h).json()
    assert {m["employee_id"] for m in members} == {u["id"] for u in by_group["items"]}
    priv = client.get(f"{API}/users?privileged=true&limit=100", headers=h).json()
    assert {u["id"] for u in by_group["items"]} <= {u["id"] for u in priv["items"]}
    groups = client.get(f"{API}/groups?privileged=true", headers=h).json()
    assert groups and all(g["privileged"] for g in groups)


def test_inactive_account_detection(client, login, db):
    h = login("analyst")
    emp = _active_user(db)
    emp.ad_last_logon_at = datetime.now(UTC) - timedelta(days=400)
    fresh = db.scalar(select(Employee).where(Employee.ad_account_enabled.is_(True),
                                             Employee.id != emp.id))
    fresh.ad_last_logon_at = datetime.now(UTC)
    db.commit()
    page = client.get(f"{API}/inactive?days=365&limit=100", headers=h).json()
    ids = {u["id"]: u for u in page["items"]}
    assert emp.id in ids and ids[emp.id]["days_since_logon"] >= 399
    assert fresh.id not in ids
    assert all(u["ad_account_enabled"] for u in page["items"])  # disabled accounts excluded


# --- account state transitions -------------------------------------------------------------

def test_lock_unlock_does_not_change_enabled(client, login, db):
    h = login("analyst")
    emp = _active_user(db)
    r = client.post(f"{API}/users/{emp.id}/lock", json=R, headers=h).json()
    assert r["ad_account_locked"] and r["ad_account_enabled"]
    assert client.post(f"{API}/users/{emp.id}/lock", json=R, headers=h).status_code == 409
    r = client.post(f"{API}/users/{emp.id}/disable", json=R, headers=h).json()
    assert r["ad_account_locked"] and not r["ad_account_enabled"]  # still locked
    r = client.post(f"{API}/users/{emp.id}/unlock", json=R, headers=h).json()
    assert not r["ad_account_locked"] and not r["ad_account_enabled"]  # unlock != enable
    r = client.post(f"{API}/users/{emp.id}/enable", json=R, headers=h).json()
    assert r["ad_account_enabled"]
    assert _actions(db, emp.id)[-4:] == ["directory_account_locked", "directory_account_disabled",
                                          "directory_account_unlocked",
                                          "directory_account_enabled"]


def test_reason_is_mandatory(client, login, db):
    emp = _active_user(db)
    r = client.post(f"{API}/users/{emp.id}/disable", json={}, headers=login("analyst"))
    assert r.status_code == 422


def test_terminated_identity_cannot_be_enabled_without_override(client, login, db):
    emp = db.scalar(select(Employee).where(Employee.employment_status == "terminated"))
    analyst = login("analyst")
    assert client.post(f"{API}/users/{emp.id}/enable", json=R,
                       headers=analyst).status_code == 409
    denied = client.post(f"{API}/users/{emp.id}/enable", json={**R, "override": True},
                         headers=analyst)
    assert denied.status_code == 403
    ok = client.post(f"{API}/users/{emp.id}/enable", json={**R, "override": True},
                     headers=login("admin"))
    assert ok.status_code == 200 and ok.json()["ad_account_enabled"]
    log = db.scalars(select(AuditLog).where(AuditLog.action == "directory_account_enabled",
                                            AuditLog.target_id == str(emp.id))).one()
    assert '"override": true' in log.details_json
    assert "directory_enable_override_denied" in _actions(db, emp.id)


def test_password_reset_never_reveals_a_password(client, login, db):
    emp = _active_user(db)
    before = emp.ad_password_last_set
    r = client.post(f"{API}/users/{emp.id}/reset-password", json=R, headers=login("analyst"))
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"message", "must_change_password", "password_last_set"}
    assert body["must_change_password"] is True
    db.expire_all()
    assert db.get(Employee, emp.id).ad_password_last_set != before
    log = db.scalars(select(AuditLog).where(AuditLog.action == "directory_password_reset")).one()
    assert "password\"" not in log.details_json.replace("password_reset", "")


def test_password_reset_rejected_for_disabled_account(client, login, db):
    emp = db.scalar(select(Employee).where(Employee.ad_account_enabled.is_(False)))
    r = client.post(f"{API}/users/{emp.id}/reset-password", json=R, headers=login("analyst"))
    assert r.status_code == 409


# --- create / modify --------------------------------------------------------------------

def test_create_and_modify_directory_user(client, login, db):
    h = login("analyst")
    ou = db.scalar(select(OrganizationalUnit).where(OrganizationalUnit.name == "Finance"))
    body = {"employee_number": "SYN-7001", "name": "New Hire", "email": "new.hire@identia.local",
            "job_title": "Analyst", "department_id": 1, "ad_username": "syn_new_hire",
            "ou_id": ou.id}
    r = client.post(f"{API}/users", json=body, headers=h)
    assert r.status_code == 201
    user = r.json()
    assert user["ou_distinguished_name"].startswith("OU=Finance")
    assert user["ad_must_change_password"] and user["ad_account_enabled"]
    assert client.post(f"{API}/users", json=body, headers=h).status_code == 409
    assert client.post(f"{API}/users", json={**body, "employee_number": "SYN-7002",
                                             "email": "x@identia.local", "ad_username": "x2",
                                             "ou_id": 9999}, headers=h).status_code == 422
    other_ou = db.scalar(select(OrganizationalUnit).where(OrganizationalUnit.name == "Engineering"))
    r = client.patch(f"{API}/users/{user['id']}", json={"ou_id": other_ou.id}, headers=h)
    assert r.json()["ou_id"] == other_ou.id
    assert client.patch(f"{API}/users/{user['id']}", json={"ad_account_enabled": False},
                        headers=h).status_code == 422
    assert {"directory_user_created", "directory_user_modified"} <= set(_actions(db, user["id"]))


# --- group membership -------------------------------------------------------------------

def _standard_group_not_held(db, emp):
    held = set(db.scalars(select(EmployeeGroup.group_id).where(
        EmployeeGroup.employee_id == emp.id, EmployeeGroup.status == "active")).all())
    return db.scalar(select(AccessGroup).where(AccessGroup.risk_level == "low",
                                               AccessGroup.id.not_in(held)))


def test_add_and_remove_standard_group_with_history(client, login, db):
    h = login("analyst")
    emp = _active_user(db)
    group = _standard_group_not_held(db, emp)
    url = f"{API}/users/{emp.id}/groups"
    assert client.post(url, json={**R, "group_id": group.id}, headers=h).status_code == 201
    assert client.post(url, json={**R, "group_id": group.id}, headers=h).status_code == 409
    assert client.post(f"{url}/{group.id}/remove", json=R, headers=h).status_code == 204
    assert client.post(f"{url}/{group.id}/remove", json=R, headers=h).status_code == 404
    db.expire_all()
    m = db.scalar(select(EmployeeGroup).where(EmployeeGroup.employee_id == emp.id,
                                              EmployeeGroup.group_id == group.id))
    assert m.status == "removed" and m.removed_at is not None  # row kept as history
    assert client.post(url, json={**R, "group_id": group.id}, headers=h).status_code == 201
    history = client.get(f"{API}/users/{emp.id}/group-history", headers=h).json()
    assert [e["action"] for e in history] == ["group_member_added", "group_member_removed",
                                              "group_member_added"]
    assert history[0]["details"]["group_name"] == group.name


def test_deactivated_identity_cannot_receive_access(client, login, db):
    h = login("analyst")
    emp = _active_user(db)
    group = _standard_group_not_held(db, emp)
    client.post(f"/api/v1/employees/{emp.id}/deactivate", json=R, headers=h)
    r = client.post(f"{API}/users/{emp.id}/groups", json={**R, "group_id": group.id}, headers=h)
    assert r.status_code == 409


def test_disabled_account_cannot_receive_access(client, login, db):
    h = login("analyst")
    emp = _active_user(db)
    group = _standard_group_not_held(db, emp)
    client.post(f"{API}/users/{emp.id}/disable", json=R, headers=h)
    r = client.post(f"{API}/users/{emp.id}/groups", json={**R, "group_id": group.id}, headers=h)
    assert r.status_code == 409


def test_privileged_group_requires_approved_matching_request(client, login, db):
    h = login("analyst")
    emp = _active_user(db)
    held = set(db.scalars(select(EmployeeGroup.group_id).where(
        EmployeeGroup.employee_id == emp.id)).all())
    group = db.scalar(select(AccessGroup).where(AccessGroup.risk_level == "high",
                                                AccessGroup.id.not_in(held)))
    url = f"{API}/users/{emp.id}/groups"
    assert client.post(url, json={**R, "group_id": group.id}, headers=h).status_code == 409

    requester = db.scalar(select(AppUser).where(AppUser.email == "manager@identia.local"))
    pending = AccessRequest(employee_id=emp.id, requested_by=requester.id, group_id=group.id,
                            justification="t", status="pending")
    other = AccessRequest(employee_id=emp.id, requested_by=requester.id,
                          group_id=_standard_group_not_held(db, emp).id, justification="t",
                          status="approved")
    approved = AccessRequest(employee_id=emp.id, requested_by=requester.id, group_id=group.id,
                             justification="t", status="approved")
    db.add_all([pending, other, approved])
    db.commit()
    for bad in (pending.id, other.id, 99999):
        r = client.post(url, json={**R, "group_id": group.id, "access_request_id": bad},
                        headers=h)
        assert r.status_code == 409
    r = client.post(url, json={**R, "group_id": group.id, "access_request_id": approved.id},
                    headers=h)
    assert r.status_code == 201
    db.expire_all()
    assert db.get(AccessRequest, approved.id).status == "fulfilled"
    # A fulfilled request cannot be replayed after removal.
    client.post(f"{url}/{group.id}/remove", json=R, headers=h)
    r = client.post(url, json={**R, "group_id": group.id, "access_request_id": approved.id},
                    headers=h)
    assert r.status_code == 409


# --- natural-language search ----------------------------------------------------------------

@pytest.mark.parametrize(
    ("query", "intents", "keys"),
    [
        ("Find inactive Finance users", ["inactive_accounts"], {"inactive_days", "department_id"}),
        ("show users inactive for 30 days", ["inactive_accounts"], {"inactive_days"}),
        ("Show locked accounts", ["locked_accounts"], {"locked"}),
        ("disabled accounts in Engineering", ["disabled_accounts"], {"enabled", "department_id"}),
        ("Find users with privileged group membership", ["privileged_members"], {"privileged"}),
        ("Show users belonging to group CloudVault - Administrator", ["group_members"],
         {"group_id"}),
    ],
)
def test_nl_parser_maps_to_filters(db, query, intents, keys):
    parsed = parse(db, query)
    assert parsed.intents == intents
    assert set(parsed.filters) == keys


@pytest.mark.parametrize("query", [
    "DROP TABLE employees; --",
    "give me admin rights",
    "run powershell Get-ADUser",
    "inactive for 99999 days",
])
def test_nl_parser_rejects_unsupported(db, query):
    with pytest.raises(UnsupportedQuery):
        parse(db, query)


def test_nl_search_endpoint_returns_database_results(client, login, db):
    h = login("analyst")
    r = client.post(f"{API}/search", json={"query": "Show locked accounts"}, headers=h)
    assert r.status_code == 200
    body = r.json()
    expected = db.query(Employee).filter(Employee.ad_account_locked.is_(True)).count()
    assert body["results"]["total"] == expected
    assert body["explanation"] == "Users where account is locked"
    bad = client.post(f"{API}/search", json={"query": "delete all users"}, headers=h)
    assert bad.status_code == 422 and "Try:" in bad.json()["message"]
    assert db.query(Employee).count() >= 100  # nothing was executed


def test_group_history_includes_workflow_grants_and_removals(client, login, db):
    """Regression (Phase 14): access changed by a workflow was missing from the history."""
    from app.models import Department
    h = login("analyst")
    eng = db.scalar(select(Department).where(Department.name == "Engineering"))
    fin = db.scalar(select(Department).where(Department.name == "Finance"))
    emp = db.scalar(select(Employee).where(Employee.department_id == eng.id,
                                           Employee.employment_status == "active",
                                           Employee.manager_id.isnot(None)).order_by(Employee.id))
    url = f"{API}/users/{emp.id}/group-history"
    before = {e["id"] for e in client.get(url, headers=h).json()}
    wf = client.post("/api/v1/workflows/mover", headers=h, json={
        "employee_id": emp.id, "department_id": fin.id, "reason": "History regression"}).json()
    new = [e for e in client.get(url, headers=h).json() if e["id"] not in before]
    assert {e["action"] for e in new} == {"access_provisioned", "access_revoked"}
    assert all(e["details"]["reference"].startswith(f"workflow:{wf['id']}:") for e in new)

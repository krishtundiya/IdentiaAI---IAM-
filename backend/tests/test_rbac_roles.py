from sqlalchemy import select

from app.models import AccessGroup, AppUser, AuditLog, Employee, EmployeeGroup, Role
from app.services import role_mapping

API = "/api/v1/rbac"


def _employee(db):
    uid = db.scalar(select(AppUser.employee_id).where(AppUser.email.startswith("employee@")))
    return db.get(Employee, uid)


def test_roles_list_shows_groups_and_departments(client, login):
    roles = client.get(f"{API}/roles", headers=login("employee")).json()
    by_name = {r["name"]: r for r in roles}
    assert "All Staff Baseline" in by_name
    assert len(by_name["All Staff Baseline"]["departments"]) >= 5
    assert by_name["Engineer"]["groups"]


def test_requestable_group_catalogue(client, login):
    groups = client.get(f"{API}/groups", headers=login("employee")).json()
    assert len(groups) == 16 and {"group_id", "application", "risk_level"} <= set(groups[0])


def test_effective_access_explains_every_membership(client, login, db):
    emp = _employee(db)
    r = client.get(f"{API}/employees/{emp.id}/effective-access", headers=login("employee"))
    assert r.status_code == 200
    body = r.json()
    assert body["department_roles"]
    actual = {g["group_id"]: g for g in body["actual"]}
    assert set(actual) == role_mapping.active_group_ids(db, emp.id)
    for gid in role_mapping.department_groups(db, emp.department_id) & set(actual):
        assert actual[gid]["basis"] == "role" and actual[gid]["roles"]


def test_unexplained_access_is_reported_as_excess(client, login, db):
    emp = _employee(db)
    extra = db.scalar(select(AccessGroup).where(
        AccessGroup.risk_level == "high",
        AccessGroup.id.notin_(role_mapping.active_group_ids(db, emp.id))))
    db.add(EmployeeGroup(employee_id=emp.id, group_id=extra.id, status="active"))
    db.commit()
    body = client.get(f"{API}/employees/{emp.id}/effective-access",
                      headers=login("analyst")).json()
    assert extra.id in {g["group_id"] for g in body["excess"]}
    report = client.get(f"{API}/excessive-access", params={"high_risk_only": True},
                        headers=login("analyst")).json()
    assert any(r["employee_id"] == emp.id and r["group_id"] == extra.id for r in report)
    assert all(r["risk_level"] in ("high", "critical") for r in report)


def test_missing_role_access_is_reported(client, login, db):
    emp = _employee(db)
    gid = sorted(role_mapping.department_groups(db, emp.department_id))[0]
    m = db.scalar(select(EmployeeGroup).where(EmployeeGroup.employee_id == emp.id,
                                              EmployeeGroup.group_id == gid))
    m.status = "removed"
    db.commit()
    body = client.get(f"{API}/employees/{emp.id}/effective-access",
                      headers=login("analyst")).json()
    assert gid in {g["group_id"] for g in body["missing"]}


def test_effective_access_respects_identity_scope(client, login, db):
    other = db.scalar(select(Employee).where(Employee.id != _employee(db).id))
    r = client.get(f"{API}/employees/{other.id}/effective-access", headers=login("employee"))
    assert r.status_code in (403, 404)
    assert client.get(f"{API}/excessive-access", headers=login("manager")).status_code == 403


def test_assigning_a_role_changes_expected_access(client, login, db):
    emp = _employee(db)
    role = db.scalar(select(Role).where(Role.name == "Security Analyst"))
    analyst = login("analyst")
    url = f"{API}/employees/{emp.id}/roles"
    assert client.post(url, json={"role_id": role.id, "reason": "Covering on-call"},
                       headers=login("employee")).status_code == 403
    assert client.post(url, json={"role_id": role.id, "reason": "Covering on-call"},
                       headers=analyst).status_code == 204
    assert client.post(url, json={"role_id": role.id, "reason": "again"},
                       headers=analyst).status_code == 409
    body = client.get(f"{API}/employees/{emp.id}/effective-access", headers=analyst).json()
    assert "Security Analyst" in {r["name"] for r in body["assigned_roles"]}
    role_groups = role_mapping.groups_for_roles(db, [role.id])
    held = role_mapping.active_group_ids(db, emp.id)
    assert role_groups - held <= {g["group_id"] for g in body["missing"]}
    r = client.delete(f"{url}/{role.id}", params={"reason": "Cover ended"}, headers=analyst)
    assert r.status_code == 204
    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.target_id == str(emp.id))))
    assert {"role_assigned", "role_removed"} <= actions

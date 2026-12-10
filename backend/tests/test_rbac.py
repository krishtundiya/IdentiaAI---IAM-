from sqlalchemy import select

from app.models import AuditLog, Employee

API = "/api/v1"
NEW_EMP = {
    "employee_number": "SYN-5001", "name": "Test Person", "email": "Test.Person@identia.local",
    "job_title": "Analyst", "department_id": 1, "ad_username": "syn_test_person",
}


def test_unauthenticated_requests_are_rejected(client):
    for path in ("/employees", "/employees/me", "/audit-logs", "/admin/users", "/tickets"):
        assert client.get(f"{API}{path}").status_code == 401


def test_employee_cannot_reach_admin_or_staff_endpoints(client, login):
    h = login("employee")
    for path in ("/audit-logs", "/admin/users"):
        assert client.get(f"{API}{path}", headers=h).status_code == 403
    assert client.post(f"{API}/employees", json=NEW_EMP, headers=h).status_code == 403
    assert client.patch(f"{API}/employees/1", json={"name": "x"}, headers=h).status_code == 403


def test_manager_and_analyst_cannot_view_audit_or_manage_users(client, login):
    for role in ("manager", "analyst"):
        h = login(role)
        assert client.get(f"{API}/audit-logs", headers=h).status_code == 403
        assert client.get(f"{API}/admin/users", headers=h).status_code == 403


def test_admin_can_view_audit_and_users(client, login):
    h = login("admin")
    audit = client.get(f"{API}/audit-logs", headers=h)
    assert audit.status_code == 200 and audit.json()["total"] >= 1
    users = client.get(f"{API}/admin/users", headers=h).json()
    # 4 demo personas + a manager login for each other department head
    assert users["total"] == 9
    assert all("password_hash" not in u for u in users["items"])


def test_analyst_can_process_tickets(client, login):
    r = client.get(f"{API}/tickets", headers=login("analyst"))
    assert r.status_code == 200 and r.json()["total"] >= 1


def test_employee_sees_only_own_record(client, login, db):
    h = login("employee")
    page = client.get(f"{API}/employees", headers=h).json()
    assert page["total"] == 1
    me = client.get(f"{API}/employees/me", headers=h).json()
    assert page["items"][0]["id"] == me["id"]
    other = db.scalar(select(Employee.id).where(Employee.id != me["id"]))
    assert client.get(f"{API}/employees/{other}", headers=h).status_code == 404


def test_manager_scope_is_self_plus_direct_reports(client, login, db):
    h = login("manager")
    page = client.get(f"{API}/employees?limit=100", headers=h).json()
    me = client.get(f"{API}/employees/me", headers=h).json()
    ids = {e["id"] for e in page["items"]}
    assert me["id"] in ids
    assert all(e["id"] == me["id"] or e["manager_id"] == me["id"] for e in page["items"])
    outsider = db.scalar(
        select(Employee.id).where(Employee.manager_id != me["id"], Employee.id != me["id"])
    )
    assert client.get(f"{API}/employees/{outsider}", headers=h).status_code == 404
    report = next(e for e in page["items"] if e["manager_id"] == me["id"])
    assert client.get(f"{API}/employees/{report['id']}", headers=h).status_code == 200


def test_analyst_sees_all_employees_with_pagination(client, login):
    h = login("analyst")
    page = client.get(f"{API}/employees?limit=10&offset=5", headers=h).json()
    assert page["total"] >= 100 and len(page["items"]) == 10 and page["offset"] == 5
    assert client.get(f"{API}/employees?limit=1000", headers=h).status_code == 422


def test_search_param_is_parameterised(client, login):
    h = login("analyst")
    r = client.get(f"{API}/employees", params={"search": "' OR 1=1 --"}, headers=h)
    assert r.status_code == 200 and r.json()["total"] == 0


def test_analyst_creates_and_updates_employee_with_audit(client, login, db):
    h = login("analyst")
    r = client.post(f"{API}/employees", json=NEW_EMP, headers=h)
    assert r.status_code == 201
    assert r.json()["email"] == "test.person@identia.local"
    assert r.json()["employment_status"] == "active"
    emp_id = r.json()["id"]
    u = client.patch(f"{API}/employees/{emp_id}", json={"job_title": "Senior Analyst"}, headers=h)
    assert u.status_code == 200 and u.json()["job_title"] == "Senior Analyst"
    actions = {a.action for a in db.scalars(select(AuditLog)).all()}
    assert {"employee_created", "employee_updated"} <= actions


def test_employee_write_validation(client, login):
    h = login("analyst")
    assert client.post(f"{API}/employees", json=NEW_EMP, headers=h).status_code == 201
    assert client.post(f"{API}/employees", json=NEW_EMP, headers=h).status_code == 409
    bad_dept = {**NEW_EMP, "employee_number": "SYN-5002", "email": "a@b.co",
                "ad_username": "x1", "department_id": 9999}
    assert client.post(f"{API}/employees", json=bad_dept, headers=h).status_code == 422
    bad_email = {**NEW_EMP, "email": "not-an-email"}
    assert client.post(f"{API}/employees", json=bad_email, headers=h).status_code == 422
    assert client.patch(f"{API}/employees/1", json={"employment_status": "bogus"},
                        headers=h).status_code == 422
    assert client.patch(f"{API}/employees/1", json={"manager_id": 1}, headers=h).status_code == 422
    assert client.patch(f"{API}/employees/99999", json={"name": "x"}, headers=h).status_code == 404


def test_unknown_role_string_has_no_permissions():
    from app.core.permissions import Permission, role_has_permission

    assert not role_has_permission("Root", Permission.EMPLOYEE_READ_SELF)

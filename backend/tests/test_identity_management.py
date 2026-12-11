from sqlalchemy import func, select

from app.models import AuditLog, Employee, EmployeeGroup, Ticket

API = "/api/v1"


def test_dashboard_metrics_come_from_database(client, login, db):
    h = login("analyst")
    r = client.get(f"{API}/dashboard/summary", headers=h)
    assert r.status_code == 200
    body = r.json()
    m = body["metrics"]
    assert m["total_identities"] == db.scalar(select(func.count(Employee.id)))
    assert m["active_identities"] + m["inactive_identities"] == m["total_identities"]
    assert m["applications"] == 8
    assert sum(b["count"] for b in body["charts"]["department_identities"]) == m[
        "total_identities"
    ]
    assert sum(b["count"] for b in body["charts"]["ticket_categories"]) == db.scalar(
        select(func.count(Ticket.id))
    )
    assert m["failed_workflows"] >= 1 and m["high_risk_identities"] >= 1
    assert body["recent_activity"] is None  # analysts lack audit:view


def test_dashboard_reflects_changes(client, login):
    h = login("analyst")
    before = client.get(f"{API}/dashboard/summary", headers=h).json()["metrics"]
    emp = client.get(f"{API}/employees?status=active&limit=1", headers=h).json()["items"][0]
    assert client.post(f"{API}/employees/{emp['id']}/deactivate", json={"reason": "test leave"},
                       headers=h).status_code == 200
    after = client.get(f"{API}/dashboard/summary", headers=h).json()["metrics"]
    assert after["active_identities"] == before["active_identities"] - 1
    assert after["inactive_identities"] == before["inactive_identities"] + 1


def test_dashboard_role_restrictions(client, login):
    for role in ("employee", "manager"):
        assert client.get(f"{API}/dashboard/summary", headers=login(role)).status_code == 403
    admin = client.get(f"{API}/dashboard/summary", headers=login("admin")).json()
    assert isinstance(admin["recent_activity"], list) and admin["recent_activity"]
    # Entries name who acted: the newest is the administrator's own sign-in.
    newest = admin["recent_activity"][0]
    assert newest["action"] == "login_success"
    assert newest["actor_name"] == "Synthetic SysAdmin"


def test_pending_approvals_respect_rules(client, login):
    mgr = client.get(f"{API}/dashboard/summary", headers=login("analyst")).json()
    # The seeded privileged pending request was raised by the manager account, so the
    # analyst may decide it.
    assert mgr["metrics"]["pending_approvals"] >= 1


def test_filters_and_sorting(client, login, db):
    h = login("analyst")
    dept_total = db.scalar(select(func.count(Employee.id)).where(Employee.department_id == 2))
    r = client.get(f"{API}/employees?department_id=2&limit=100", headers=h).json()
    assert r["total"] == dept_total and all(e["department_id"] == 2 for e in r["items"])
    term = client.get(f"{API}/employees?status=terminated&limit=100", headers=h).json()
    assert term["total"] > 0 and all(e["employment_status"] == "terminated" for e in term["items"])
    names = [e["name"] for e in client.get(f"{API}/employees?sort=name&order=desc&limit=20",
                                           headers=h).json()["items"]]
    assert names == sorted(names, reverse=True)
    assert client.get(f"{API}/employees?status=bogus", headers=h).status_code == 422
    by_number = client.get(f"{API}/employees?search=SYN-1001", headers=h).json()
    assert by_number["total"] == 1


def test_departments_list(client, login):
    r = client.get(f"{API}/departments", headers=login("employee"))
    assert r.status_code == 200 and len(r.json()) >= 5


def test_employee_detail_and_related_views(client, login, db):
    h = login("analyst")
    member = db.scalar(select(EmployeeGroup))
    detail = client.get(f"{API}/employees/{member.employee_id}", headers=h).json()
    assert detail["department_name"] and "direct_report_count" in detail
    access = client.get(f"{API}/employees/{member.employee_id}/access", headers=h).json()
    assert any(a["group_id"] == member.group_id and a["application_name"] for a in access)
    ticket = db.scalar(select(Ticket))
    tickets = client.get(f"{API}/employees/{ticket.employee_id}/tickets", headers=h).json()
    assert tickets[0]["ticket_number"] == ticket.ticket_number
    assert client.get(f"{API}/employees/{ticket.employee_id}/requests",
                      headers=h).status_code == 200


def test_related_views_respect_scope(client, login, db):
    h = login("employee")
    me = client.get(f"{API}/employees/me", headers=h).json()
    assert client.get(f"{API}/employees/{me['id']}/access", headers=h).status_code == 200
    other = db.scalar(select(Employee.id).where(Employee.id != me["id"]))
    for suffix in ("", "/access", "/requests", "/tickets"):
        assert client.get(f"{API}/employees/{other}{suffix}", headers=h).status_code == 404
    assert client.get(f"{API}/employees/{me['id']}/history", headers=h).status_code == 403


def test_deactivation_keeps_record_and_history(client, login, db):
    h = login("analyst")
    emp_id = client.get(f"{API}/employees?status=active&limit=1",
                        headers=h).json()["items"][0]["id"]
    client.patch(f"{API}/employees/{emp_id}", json={"job_title": "Lead"}, headers=h)
    r = client.post(f"{API}/employees/{emp_id}/deactivate", json={"reason": "contract ended"},
                    headers=h)
    assert r.status_code == 200 and r.json()["employment_status"] == "inactive"
    assert client.post(f"{API}/employees/{emp_id}/deactivate", json={"reason": "again"},
                       headers=h).status_code == 409
    assert client.get(f"{API}/employees/{emp_id}", headers=h).status_code == 200
    history = client.get(f"{API}/employees/{emp_id}/history", headers=h).json()
    actions = [e["action"] for e in history]
    assert actions[:2] == ["employee_deactivated", "employee_updated"]
    assert history[0]["details"]["reason"] == "contract ended"
    r = client.post(f"{API}/employees/{emp_id}/activate", json={"reason": "rehired"}, headers=h)
    assert r.json()["employment_status"] == "active"
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.target_id == str(emp_id),
                                                         AuditLog.target_type == "employee")) == 3


def test_status_change_requires_reason_and_permission(client, login):
    h = login("analyst")
    assert client.post(f"{API}/employees/1/deactivate", json={}, headers=h).status_code == 422
    assert client.post(f"{API}/employees/1/deactivate", json={"reason": "x y z"},
                       headers=login("manager")).status_code == 403


def test_status_not_editable_through_patch(client, login):
    h = login("analyst")
    r = client.patch(f"{API}/employees/1", json={"employment_status": "terminated"}, headers=h)
    assert r.status_code == 422


def test_manager_change_rejects_reporting_loop(client, login, db):
    h = login("analyst")
    report = db.scalar(select(Employee).where(Employee.manager_id.is_not(None)))
    r = client.patch(f"{API}/employees/{report.manager_id}", json={"manager_id": report.id},
                     headers=h)
    assert r.status_code == 422
    other_head = db.scalar(select(Employee).where(Employee.manager_id.is_(None),
                                                  Employee.id != report.manager_id))
    r = client.patch(f"{API}/employees/{report.id}",
                     json={"manager_id": other_head.id, "department_id": other_head.department_id},
                     headers=h)
    assert r.status_code == 200 and r.json()["manager_id"] == other_head.id


def test_identity_requests_name_the_access_and_history_names_the_actor(client, login, db):
    from app.models import AccessGroup, AccessRequest, Application

    h = login("analyst")
    req = db.scalar(select(AccessRequest))
    rows = client.get(f"{API}/employees/{req.employee_id}/requests", headers=h).json()
    row = next(r for r in rows if r["id"] == req.id)
    group = db.get(AccessGroup, req.group_id)
    assert row["group_name"] == group.name
    assert row["application_name"] == db.get(Application, group.application_id).name
    assert row["request_type"] == req.request_type and "current_stage" in row

    emp_id = client.get(f"{API}/employees?status=active&limit=1", headers=h).json()["items"][0]["id"]
    client.patch(f"{API}/employees/{emp_id}", json={"job_title": "Lead"}, headers=h)
    history = client.get(f"{API}/employees/{emp_id}/history", headers=h).json()
    me = client.get(f"{API}/auth/me", headers=h).json()
    assert history[0]["actor_name"] == me["full_name"]

"""Phase 13: security regression suite across the whole API.

Covers the Phase 13 checklist: unauthorised access, privilege escalation, horizontal
access to other employees, manager scope, self-approval, disabled users, secret exposure,
SQL injection and unsafe input. (Uploads and malformed AI output have dedicated tests in
test_knowledge.py, test_tickets.py and test_analytics.py.)
"""

import re

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.main import app
from app.models import AccessGroup, AccessRequest, AppUser, Employee, Ticket
from app.seed.seed_data import DEMO_PASSWORDS

API = "/api/v1"
PUBLIC = {("POST", "/api/v1/auth/login"), ("GET", "/api/v1/health")}


def _operations():
    for path, item in app.openapi()["paths"].items():
        for method in item:
            if method in ("get", "post", "put", "patch", "delete"):
                yield method.upper(), path


OPERATIONS = sorted(set(_operations()))


def _fill(path: str, value: str = "1") -> str:
    return re.sub(r"\{[^}]+\}", value, path)


def _user(db, email) -> AppUser:
    return db.scalar(select(AppUser).where(AppUser.email == email))


# --- unauthorised access ------------------------------------------------------------------

def test_every_operation_is_enumerated():
    assert len(OPERATIONS) > 100


@pytest.mark.parametrize(("method", "path"), [op for op in OPERATIONS if op not in PUBLIC])
def test_every_endpoint_requires_authentication(client, method, path):
    r = client.request(method, _fill(path), json={})
    assert r.status_code == 401, f"{method} {path} -> {r.status_code}"


@pytest.mark.parametrize("token", ["", "not-a-jwt", "Bearer", "a.b.c"])
def test_garbage_tokens_are_rejected(client, token):
    assert client.get(f"{API}/auth/me",
                      headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_tokens_signed_with_another_key_or_alg_none_are_rejected(client):
    import time

    import jwt

    claims = {"sub": "1", "jti": "forged", "exp": int(time.time()) + 600}
    for token in (jwt.encode(claims, "another-key-another-key-another-key", algorithm="HS256"),
                  jwt.encode(claims, key=None, algorithm="none")):
        assert client.get(f"{API}/auth/me",
                          headers={"Authorization": f"Bearer {token}"}).status_code == 401


# --- robustness: no role and no input produces a server error -----------------------------

@pytest.mark.parametrize("role", ["employee", "manager", "analyst", "admin"])
def test_no_endpoint_errors_for_any_role(client, login, role):
    h = login(role)
    failures = []
    for method, path in OPERATIONS:
        if path.endswith("/auth/logout"):
            continue  # would end this session
        for value in ("1", "999999", "abc%27%20OR%20%271%27%3D%271"):
            body = None if method == "GET" else {}
            r = client.request(method, _fill(path, value), json=body, headers=h)
            if r.status_code >= 500:
                failures.append(f"{method} {path} [{value}] -> {r.status_code}")
    assert not failures, failures


# --- privilege escalation -----------------------------------------------------------------

STAFF_ONLY = [
    ("GET", "/directory/users"), ("POST", "/directory/users/1/disable"),
    ("POST", "/workflows/joiner"), ("POST", "/workflows/leaver"),
    ("POST", "/access-requests/1/provision"), ("POST", "/rbac/employees/1/roles"),
    ("POST", "/certifications"), ("POST", "/sod/scan"), ("GET", "/analytics/overview"),
    ("GET", "/reports/sod_conflicts"), ("POST", "/tickets/1/analyze"),
    ("GET", "/rbac/applications"),
]
ADMIN_ONLY = [("GET", "/audit-logs"), ("GET", "/admin/users"), ("POST", "/sod/rules"),
              ("POST", "/workflows/connectors/1"), ("POST", "/knowledge/documents"),
              ("PATCH", "/admin/users/1"), ("POST", "/admin/users/1/reset-password")]


@pytest.mark.parametrize("role", ["employee", "manager"])
def test_non_staff_cannot_use_staff_functions(client, login, role):
    h = login(role)
    for method, path in STAFF_ONLY + ADMIN_ONLY:
        r = client.request(method, f"{API}{path}", json={}, headers=h)
        assert r.status_code in (403, 404), f"{role} {method} {path} -> {r.status_code}"


def test_analyst_cannot_use_admin_functions(client, login):
    h = login("analyst")
    for method, path in ADMIN_ONLY:
        r = client.request(method, f"{API}{path}", json={}, headers=h)
        assert r.status_code == 403, f"{method} {path} -> {r.status_code}"


def test_role_and_status_cannot_be_set_through_profile_updates(client, login, db):
    h = login("analyst")
    emp_id = _user(db, "employee@identia.local").employee_id
    for field, value in (("role", "System Administrator"), ("employment_status", "active"),
                         ("is_active", True), ("employee_number", "SYN-0001")):
        r = client.patch(f"{API}/employees/{emp_id}", json={field: value}, headers=h)
        assert r.status_code == 422, (field, r.status_code)


def test_refusals_are_audited(client, login, db):
    client.get(f"{API}/admin/users", headers=login("manager"))
    from app.models import AuditLog
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "access_denied")
                      .order_by(AuditLog.id.desc()))
    assert entry and entry.result == "denied" and entry.target_id == "/api/v1/admin/users"


# --- horizontal access and manager scope --------------------------------------------------

def _not_mine(db, user: AppUser) -> Employee:
    return db.scalar(select(Employee).where(Employee.id != user.employee_id,
                                            Employee.manager_id != user.employee_id))


@pytest.mark.parametrize("role", ["employee", "manager"])
def test_no_access_to_other_peoples_records(client, login, db, role):
    me = _user(db, f"{role}@identia.local")
    other = _not_mine(db, me)
    h = login(role)
    for path in (f"/employees/{other.id}", f"/rbac/employees/{other.id}/effective-access",
                 f"/employees/{other.id}/requests", f"/employees/{other.id}/tickets"):
        r = client.get(f"{API}{path}", headers=h)
        assert r.status_code in (403, 404), f"{role} {path} -> {r.status_code}"
    ticket = db.scalar(select(Ticket).where(Ticket.employee_id == other.id,
                                            Ticket.reported_by_user_id != me.id))
    if ticket:
        assert client.get(f"{API}/tickets/{ticket.id}", headers=h).status_code == 404
    req = db.scalar(select(AccessRequest).where(AccessRequest.employee_id == other.id,
                                                AccessRequest.requested_by != me.id))
    if req:
        assert client.get(f"{API}/access-requests/{req.id}", headers=h).status_code == 404


@pytest.mark.parametrize("role", ["employee", "manager"])
def test_lists_only_return_records_in_scope(client, login, db, role):
    me = _user(db, f"{role}@identia.local")
    allowed = {me.employee_id} | set(db.scalars(select(Employee.id).where(
        Employee.manager_id == me.employee_id)))
    h = login(role)
    emps = client.get(f"{API}/employees", params={"limit": 100}, headers=h).json()["items"]
    assert {e["id"] for e in emps} <= allowed
    tickets = client.get(f"{API}/tickets", params={"limit": 100}, headers=h).json()["items"]
    for t in tickets:  # in scope, or a ticket this user reported themselves
        assert t["employee_id"] in allowed or db.get(Ticket, t["id"]).reported_by_user_id == me.id
    # Campaigns are listed only where the user has review items (none for these accounts).
    assert client.get(f"{API}/certifications", headers=h).json() == []


def test_employee_cannot_raise_requests_for_others(client, login, db):
    me = _user(db, "employee@identia.local")
    other = _not_mine(db, me)
    group = db.scalar(select(AccessGroup).where(AccessGroup.risk_level == "low"))
    r = client.post(f"{API}/access-requests", headers=login("employee"), json={
        "employee_id": other.id, "group_id": group.id, "justification": "Asking for a colleague."})
    assert r.status_code in (403, 404)


# --- self-approval ------------------------------------------------------------------------

def test_requester_cannot_approve_own_request(client, login, db):
    me = _user(db, "manager@identia.local")
    held = select(AccessGroup.id).join(AccessGroup.employee_memberships).where(
        AccessGroup.employee_memberships.any(employee_id=me.employee_id))
    group = db.scalar(select(AccessGroup).where(AccessGroup.risk_level == "low",
                                                AccessGroup.id.not_in(held)))
    h = login("manager")
    req = client.post(f"{API}/access-requests", headers=h, json={
        "group_id": group.id, "justification": "Needed for my own reporting."})
    assert req.status_code == 201, req.text
    r = client.post(f"{API}/access-requests/{req.json()['id']}/decision",
                    json={"decision": "approved"}, headers=h)
    assert r.status_code == 403


# --- disabled users and leavers -----------------------------------------------------------

def _login(client, role):
    return client.post(f"{API}/auth/login", json={"email": f"{role}@identia.local",
                                                   "password": DEMO_PASSWORDS[role]})


def test_disabled_app_user_is_locked_out(client, login, session_factory):
    h = login("analyst")
    with session_factory() as s:
        _user(s, "analyst@identia.local").is_active = False
        s.commit()
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401
    assert _login(client, "analyst").status_code == 401


@pytest.mark.parametrize("change", ["terminated", "inactive", "directory_disabled"])
def test_leaver_login_stops_working(client, login, session_factory, change):
    """Regression (Phase 13): a login linked to a terminated identity kept working."""
    h = login("employee")
    with session_factory() as s:
        emp = s.get(Employee, _user(s, "employee@identia.local").employee_id)
        if change == "directory_disabled":
            emp.ad_account_enabled = False
        else:
            emp.employment_status = change
        s.commit()
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401  # existing session
    r = _login(client, "employee")
    assert r.status_code == 401 and "password" in r.json()["message"].lower()  # generic


def test_on_leave_identity_can_still_sign_in(client, session_factory):
    with session_factory() as s:
        s.get(Employee, _user(s, "employee@identia.local").employee_id).employment_status = \
            "on_leave"
        s.commit()
    assert _login(client, "employee").status_code == 200


# --- secret exposure ------------------------------------------------------------------------

def test_no_secrets_in_any_readable_response(client, login):
    secret = get_settings().secret_key
    h = login("admin")
    leaks = []
    for method, path in OPERATIONS:
        if method != "GET" or "{" in path or path.endswith("/export"):
            continue
        body = client.get(path, headers=h).text
        for needle in (secret, "$argon2", "password_hash", *DEMO_PASSWORDS.values()):
            if needle in body:
                leaks.append((path, needle[:12]))
    assert not leaks, leaks


def test_errors_do_not_leak_internals(client, login):
    r = client.get(f"{API}/employees/abc", headers=login("analyst"))
    assert r.status_code == 422
    assert "Traceback" not in r.text and "sqlalchemy" not in r.text.lower()


# --- injection and unsafe input -------------------------------------------------------------

INJECTIONS = ["' OR '1'='1", "1; DROP TABLE employees; --", "%' OR 1=1 --", "\" OR \"\"=\"",
              "' UNION SELECT password_hash FROM app_users --"]


@pytest.mark.parametrize("payload", INJECTIONS)
def test_sql_injection_in_search_is_treated_as_text(client, login, db, payload):
    h = login("analyst")
    for path, params in (("/employees", {"search": payload}), ("/tickets", {"search": payload}),
                         ("/directory/users", {"search": payload})):
        r = client.get(f"{API}{path}", params=params, headers=h)
        assert r.status_code == 200, (path, r.status_code)
        assert r.json()["total"] == 0, (path, payload)
    r = client.post(f"{API}/knowledge/ask", json={"question": payload}, headers=h)
    assert r.status_code in (200, 422)
    from sqlalchemy import func
    assert client.get(f"{API}/employees", headers=h).json()["total"] == db.scalar(
        select(func.count()).select_from(Employee))  # table intact


def test_markup_is_stored_as_plain_text(client, login):
    h = login("employee")
    script = "<script>alert('x')</script>"
    r = client.post(f"{API}/tickets", headers=h, json={
        "short_description": f"Help {script}", "description": f"Details {script} here"})
    assert r.status_code == 201
    assert r.json()["short_description"] == f"Help {script}"  # rendered as text by React
    assert r.headers["content-type"].startswith("application/json")


@pytest.mark.parametrize("field,value", [("short_description", "x" * 201),
                                         ("description", "y" * 4001),
                                         ("short_description", "    "),
                                         ("category", "Not a category")])
def test_out_of_range_input_is_rejected(client, login, field, value):
    body = {"short_description": "Valid summary", "description": "A valid description.",
            field: value}
    assert client.post(f"{API}/tickets", headers=login("employee"),
                       json=body).status_code == 422


def test_security_headers_on_api_responses(client):
    r = client.get(f"{API}/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Cache-Control"] == "no-store"
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]


def test_unreadable_stored_ai_result_does_not_break_the_ticket(client, login, session_factory):
    """Regression (Phase 13): a legacy-format AI result made the AI results view fail."""
    from app.models import TicketAIResult
    with session_factory() as s:
        t = s.scalar(select(Ticket).order_by(Ticket.id))
        s.add(TicketAIResult(ticket_id=t.id, provider="mock", classification="x",
                             confidence=0.5, result_json='{"legacy": true}'))
        s.commit()
        tid = t.id
    r = client.get(f"{API}/tickets/{tid}/ai-results", headers=login("analyst"))
    assert r.status_code == 200
    assert all(x["analysis"] for x in r.json())


def test_api_timestamps_are_explicit_utc(client, login):
    """Regression (Phase 14): naive UTC timestamps were shown as local time in the browser."""
    h = login("analyst")
    emp = client.get(f"{API}/employees?limit=1", headers=h).json()["items"][0]
    t = client.post(f"{API}/tickets", headers=h, json={
        "short_description": "Timestamp check", "description": "Checking timestamp format here.",
        "category": "Password Reset", "employee_id": emp["id"]}).json()
    wf = client.get(f"{API}/workflows?limit=1", headers=h).json()["items"][0]
    for value in (t["created_at"], client.get(f"{API}/employees/{emp['id']}", headers=h).json()["created_at"],
                  wf["created_at"]):
        assert value.endswith(("Z", "+00:00")), value

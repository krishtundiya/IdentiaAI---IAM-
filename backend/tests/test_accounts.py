"""Transformation Phase 5: login account administration and the applications catalogue."""

import json

from sqlalchemy import select

from app.models import AppUser, AuditLog
from app.seed.seed_data import DEMO_PASSWORDS

API = "/api/v1"
NEW_PASSWORD = "Correct-Horse-Battery-77"


def _user(db, email) -> AppUser:
    return db.scalar(select(AppUser).where(AppUser.email == email))


def _audits(session_factory, action):
    with session_factory() as s:
        return s.scalars(select(AuditLog).where(AuditLog.action == action)).all()


# --- changing your own password -----------------------------------------------------------

def test_password_change_ends_other_sessions_and_keeps_this_one(client, login, session_factory):
    other = login("employee")
    this = login("employee")
    r = client.post(f"{API}/auth/change-password", headers=this, json={
        "current_password": DEMO_PASSWORDS["employee"], "new_password": NEW_PASSWORD})
    assert r.status_code == 200, r.text
    fresh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get(f"{API}/auth/me", headers=fresh).status_code == 200
    assert client.get(f"{API}/auth/me", headers=other).status_code == 401
    assert client.get(f"{API}/auth/me", headers=this).status_code == 401
    # The new password works and the old one does not.
    assert client.post(f"{API}/auth/login", json={
        "email": "employee@identia.local", "password": NEW_PASSWORD}).status_code == 200
    assert client.post(f"{API}/auth/login", json={
        "email": "employee@identia.local",
        "password": DEMO_PASSWORDS["employee"]}).status_code == 401
    entries = _audits(session_factory, "password_change")
    assert len(entries) == 1
    assert NEW_PASSWORD not in entries[0].details_json
    assert DEMO_PASSWORDS["employee"] not in entries[0].details_json


def test_password_change_needs_the_current_password(client, login, session_factory):
    h = login("manager")
    r = client.post(f"{API}/auth/change-password", headers=h, json={
        "current_password": "wrong-password", "new_password": NEW_PASSWORD})
    assert r.status_code == 400
    assert client.get(f"{API}/auth/me", headers=h).status_code == 200
    failed = _audits(session_factory, "password_change")
    assert [e.result for e in failed] == ["failure"]


def test_weak_new_passwords_are_refused(client, login):
    h = login("employee")
    for new, fragment in [("short-1", "at least 12"), ("employee-is-my-name", "email name"),
                          (" padded-password-1 ", "spaces"),
                          (DEMO_PASSWORDS["employee"], "different")]:
        r = client.post(f"{API}/auth/change-password", headers=h, json={
            "current_password": DEMO_PASSWORDS["employee"], "new_password": new})
        assert r.status_code == 422, new
        assert fragment in r.json()["message"], r.json()


def test_password_change_attempts_are_rate_limited(client, login):
    h = login("employee")
    codes = [client.post(f"{API}/auth/change-password", headers=h, json={
        "current_password": "guess", "new_password": NEW_PASSWORD}).status_code
        for _ in range(6)]
    assert codes[:5] == [400] * 5
    assert codes[5] == 429


# --- administering other accounts ---------------------------------------------------------

def test_admin_disables_and_reenables_an_account(client, login, db, session_factory):
    admin = login("admin")
    employee = login("employee")
    target = _user(db, "employee@identia.local")
    r = client.patch(f"{API}/admin/users/{target.id}", headers=admin,
                     json={"is_active": False, "reason": "Security investigation"})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert client.get(f"{API}/auth/me", headers=employee).status_code == 401
    r = client.patch(f"{API}/admin/users/{target.id}", headers=admin,
                     json={"is_active": True, "reason": "Investigation closed"})
    assert r.json()["is_active"] is True
    entry = _audits(session_factory, "account_update")[0]
    assert json.loads(entry.before_json) == {"is_active": True, "role": "Employee"}
    assert json.loads(entry.after_json) == {"is_active": False, "role": "Employee"}
    assert "Security investigation" in entry.details_json


def test_admin_changes_a_role_and_it_applies_at_once(client, login, db):
    admin = login("admin")
    analyst = login("analyst")
    target = _user(db, "analyst@identia.local")
    assert client.get(f"{API}/analytics/overview", headers=analyst).status_code == 200
    r = client.patch(f"{API}/admin/users/{target.id}", headers=admin,
                     json={"role": "Manager", "reason": "Moved team"})
    # Operator accounts have no workforce identity, so they cannot hold Manager/Employee.
    assert r.status_code == 422
    r = client.patch(f"{API}/admin/users/{target.id}", headers=admin,
                     json={"role": "System Administrator", "reason": "Cover for leave"})
    assert r.status_code == 200
    assert client.get(f"{API}/admin/users", headers=analyst).status_code == 200


def test_guard_rails_on_account_changes(client, login, db):
    admin = login("admin")
    me = _user(db, "admin@identia.local")
    for body in ({"is_active": False, "reason": "testing"},
                 {"role": "IAM Analyst", "reason": "testing"}):
        r = client.patch(f"{API}/admin/users/{me.id}", headers=admin, json=body)
        assert r.status_code == 409
    target = _user(db, "employee@identia.local")
    assert client.patch(f"{API}/admin/users/{target.id}", headers=admin,
                        json={"role": "Root", "reason": "testing"}).status_code == 422
    assert client.patch(f"{API}/admin/users/{target.id}", headers=admin,
                        json={"is_active": True, "reason": "testing"}).status_code == 422
    assert client.patch(f"{API}/admin/users/{target.id}", headers=admin,
                        json={"is_active": False}).status_code == 422  # reason required
    assert client.patch(f"{API}/admin/users/999999", headers=admin,
                        json={"is_active": False, "reason": "testing"}).status_code == 404


def test_last_active_admin_cannot_be_removed(client, login, db):
    admin = login("admin")
    analyst_id = _user(db, "analyst@identia.local").id
    # Promote the analyst, who then demotes the original admin: allowed (one admin remains).
    client.patch(f"{API}/admin/users/{analyst_id}", headers=admin,
                 json={"role": "System Administrator", "reason": "Second admin"})
    second = login("analyst")
    admin_id = _user(db, "admin@identia.local").id
    assert client.patch(f"{API}/admin/users/{admin_id}", headers=second,
                        json={"role": "IAM Analyst", "reason": "Rotation"}).status_code == 200
    # Now the promoted account is the only active admin; nobody else can remove it, and it
    # cannot remove itself.
    assert client.patch(f"{API}/admin/users/{analyst_id}", headers=second,
                        json={"is_active": False, "reason": "testing"}).status_code == 409


def test_password_reset_returns_a_one_time_password_and_ends_sessions(
        client, login, db, session_factory):
    admin = login("admin")
    manager = login("manager")
    target = _user(db, "manager@identia.local")
    r = client.post(f"{API}/admin/users/{target.id}/reset-password", headers=admin,
                    json={"reason": "Forgotten password, identity verified by phone"})
    assert r.status_code == 200
    temporary = r.json()["temporary_password"]
    assert len(temporary) >= 16
    assert client.get(f"{API}/auth/me", headers=manager).status_code == 401
    assert client.post(f"{API}/auth/login", json={
        "email": "manager@identia.local", "password": temporary}).status_code == 200
    entry = _audits(session_factory, "password_reset")[0]
    assert temporary not in entry.details_json
    # Nothing readable afterwards exposes the temporary password or a hash.
    listing = client.get(f"{API}/admin/users", headers=admin).text
    assert temporary not in listing and "argon2" not in listing


def test_only_admins_administer_accounts(client, login, db):
    target = _user(db, "employee@identia.local").id
    for role in ("analyst", "manager", "employee"):
        h = login(role)
        assert client.patch(f"{API}/admin/users/{target}", headers=h,
                            json={"is_active": False, "reason": "testing"}).status_code == 403
        assert client.post(f"{API}/admin/users/{target}/reset-password", headers=h,
                           json={"reason": "testing"}).status_code == 403


# --- applications catalogue ---------------------------------------------------------------

def test_catalogue_lists_applications_groups_entitlements_and_holders(client, login):
    r = client.get(f"{API}/rbac/applications", headers=login("analyst"))
    assert r.status_code == 200
    apps = r.json()
    assert apps and all({"name", "connector_status", "groups"} <= set(a) for a in apps)
    groups = [g for a in apps for g in a["groups"]]
    assert groups and all(isinstance(g["holders"], int) for g in groups)
    assert any(g["holders"] > 0 for g in groups)
    assert any(g["entitlements"] for g in groups)


def test_catalogue_is_staff_only(client, login):
    for role in ("manager", "employee"):
        assert client.get(f"{API}/rbac/applications", headers=login(role)).status_code == 403

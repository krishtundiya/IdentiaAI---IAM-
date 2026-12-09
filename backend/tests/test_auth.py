from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.models import AppUser, AuditLog
from app.seed.seed_data import DEMO_PASSWORDS

URL = "/api/v1/auth"


def test_login_success_returns_token_and_user(client):
    r = client.post(f"{URL}/login", json={"email": "analyst@identia.local",
                                          "password": DEMO_PASSWORDS["analyst"]})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["access_token"]
    assert body["user"]["role"] == "IAM Analyst"
    assert "password_hash" not in body["user"]


def test_email_is_case_insensitive(client):
    r = client.post(f"{URL}/login", json={"email": "ANALYST@Identia.Local",
                                          "password": DEMO_PASSWORDS["analyst"]})
    assert r.status_code == 200


def test_wrong_password_and_unknown_user_fail_identically(client):
    bad_pw = client.post(f"{URL}/login", json={"email": "admin@identia.local", "password": "x"})
    unknown = client.post(f"{URL}/login", json={"email": "nobody@identia.local", "password": "x"})
    assert bad_pw.status_code == unknown.status_code == 401
    assert bad_pw.json() == unknown.json()


def test_inactive_user_cannot_log_in(client, db):
    user = db.scalar(select(AppUser).where(AppUser.email == "employee@identia.local"))
    user.is_active = False
    db.commit()
    r = client.post(f"{URL}/login", json={"email": "employee@identia.local",
                                          "password": DEMO_PASSWORDS["employee"]})
    assert r.status_code == 401
    assert r.json() == client.post(
        f"{URL}/login", json={"email": "admin@identia.local", "password": "wrong"}
    ).json()


def test_existing_token_stops_working_when_user_deactivated(client, db, login):
    headers = login("employee")
    assert client.get(f"{URL}/me", headers=headers).status_code == 200
    user = db.scalar(select(AppUser).where(AppUser.email == "employee@identia.local"))
    user.is_active = False
    db.commit()
    assert client.get(f"{URL}/me", headers=headers).status_code == 401


def test_passwords_are_hashed_with_argon2(db):
    users = db.scalars(select(AppUser)).all()
    assert users
    plaintexts = set(DEMO_PASSWORDS.values())
    for u in users:
        assert u.password_hash.startswith("$argon2id$")
        assert u.password_hash not in plaintexts


def test_hash_is_salted_and_verifies():
    h1, h2 = hash_password("Correct-Horse-1!"), hash_password("Correct-Horse-1!")
    assert h1 != h2
    assert verify_password("Correct-Horse-1!", h1)
    assert not verify_password("wrong", h1)
    assert not verify_password("anything", "not-a-valid-hash")


def test_login_lockout_after_repeated_failures(client):
    for _ in range(get_settings().login_max_failures):
        assert client.post(f"{URL}/login", json={"email": "admin@identia.local",
                                                 "password": "bad"}).status_code == 401
    r = client.post(f"{URL}/login", json={"email": "admin@identia.local",
                                          "password": DEMO_PASSWORDS["admin"]})
    assert r.status_code == 429


def test_validation_error_does_not_echo_password(client):
    r = client.post(f"{URL}/login", json={"email": "a@b.c", "password": ""})
    assert r.status_code == 422
    assert "input" not in r.text


def test_me_requires_valid_token(client):
    assert client.get(f"{URL}/me").status_code == 401
    assert client.get(f"{URL}/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_tampered_and_expired_tokens_rejected(client):
    s = get_settings()
    now = datetime.now(UTC)
    claims = {"sub": "1", "jti": "abc", "iat": now}
    expired = jwt.encode({**claims, "exp": now - timedelta(minutes=1)}, s.secret_key, "HS256")
    forged = jwt.encode({**claims, "exp": now + timedelta(hours=1)}, "wrong-key" * 5, "HS256")
    unsigned = jwt.encode({**claims, "exp": now + timedelta(hours=1)}, None, "none")
    for tok in (expired, forged, unsigned):
        assert client.get(f"{URL}/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


def test_logout_revokes_token(client, login):
    headers = login("manager")
    assert client.get(f"{URL}/me", headers=headers).status_code == 200
    assert client.post(f"{URL}/logout", headers=headers).status_code == 204
    assert client.get(f"{URL}/me", headers=headers).status_code == 401


def test_login_events_are_audited_without_secrets(client, db):
    client.post(f"{URL}/login", json={"email": "admin@identia.local", "password": "nope-nope"})
    client.post(f"{URL}/login", json={"email": "admin@identia.local",
                                      "password": DEMO_PASSWORDS["admin"]})
    actions = [a.action for a in db.scalars(select(AuditLog)).all()]
    assert "login_failed" in actions and "login_success" in actions
    blob = " ".join(a.details_json for a in db.scalars(select(AuditLog)).all())
    assert "nope-nope" not in blob

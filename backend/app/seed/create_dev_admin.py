"""Create (or reset) a local development System Administrator.

Usage (from backend/):
    python -m app.seed.create_dev_admin --email you@identia.local
    (the password is prompted for; it is never echoed or stored in plaintext)

Refuses to run unless ENVIRONMENT=development.
"""

import argparse
import getpass
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.permissions import Role
from app.core.security import hash_password
from app.models import AppUser
from app.services.audit_service import record_audit

MIN_PASSWORD_LENGTH = 12


def create_or_update_admin(db, email: str, password: str, full_name: str = "Dev Administrator"):
    if not get_settings().is_development:
        raise PermissionError("Admin bootstrap is only allowed when ENVIRONMENT=development.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    email = email.strip().lower()
    user = db.scalar(select(AppUser).where(AppUser.email == email))
    if user is None:
        user = AppUser(email=email, full_name=full_name, role=Role.SYSTEM_ADMIN.value,
                       password_hash=hash_password(password))
        db.add(user)
        action = "dev_admin_created"
    else:
        user.password_hash = hash_password(password)
        user.role = Role.SYSTEM_ADMIN.value
        user.is_active = True
        action = "dev_admin_reset"
    db.flush()
    record_audit(db, actor_user_id=None, action=action, target_type="app_user",
                 target_id=user.id)
    db.commit()
    return user


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a local development administrator.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="Dev Administrator")
    args = parser.parse_args()
    password = getpass.getpass("Password (min 12 chars): ")
    if password != getpass.getpass("Confirm password: "):
        sys.exit("Passwords do not match.")
    try:
        with SessionLocal() as db:
            user = create_or_update_admin(db, args.email, password, args.name)
    except (PermissionError, ValueError) as exc:
        sys.exit(str(exc))
    print(f"Administrator ready: {user.email}")


if __name__ == "__main__":
    main()

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.models import AppUser
from app.seed import create_dev_admin


def test_bootstrap_creates_hashed_admin(db):
    user = create_dev_admin.create_or_update_admin(db, "Boot@identia.local", "A-long-dev-password-1")
    assert user.role == "System Administrator"
    assert user.password_hash.startswith("$argon2id$")
    again = create_dev_admin.create_or_update_admin(db, "boot@identia.local", "Another-long-pass-2")
    assert again.id == user.id
    assert len(db.scalars(select(AppUser).where(AppUser.email == "boot@identia.local")).all()) == 1


def test_bootstrap_rejects_short_password(db):
    with pytest.raises(ValueError):
        create_dev_admin.create_or_update_admin(db, "x@identia.local", "short")


def test_bootstrap_refuses_outside_development(db, monkeypatch):
    monkeypatch.setattr(create_dev_admin, "get_settings",
                        lambda: Settings(environment="production", secret_key="k" * 40))
    with pytest.raises(PermissionError):
        create_dev_admin.create_or_update_admin(db, "x@identia.local", "A-long-dev-password-1")


def test_default_secret_rejected_outside_development(monkeypatch):
    from app.core import config

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    config.get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError):
            config.get_settings()
    finally:
        monkeypatch.undo()
        config.get_settings.cache_clear()

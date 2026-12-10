import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.rate_limit import reset_rate_limits
from app.main import app
from app.seed.seed_data import DEMO_PASSWORDS, seed_database
from app.services.auth_service import reset_login_throttle


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def _pragma(dbapi_conn, _rec) -> None:  # type: ignore[no-untyped-def]
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    with factory() as db:
        seed_database(db)
    return factory


@pytest.fixture()
def db(session_factory):
    with session_factory() as session:
        yield session


@pytest.fixture()
def client(session_factory):
    def _get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _get_db
    reset_login_throttle()
    reset_rate_limits()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    reset_login_throttle()


EMAILS = {
    "admin": "admin@identia.local",
    "analyst": "analyst@identia.local",
    "manager": "manager@identia.local",
    "employee": "employee@identia.local",
}


@pytest.fixture()
def login(client):
    def _login(role: str) -> dict[str, str]:
        r = client.post(
            "/api/v1/auth/login",
            json={"email": EMAILS[role], "password": DEMO_PASSWORDS[role]},
        )
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def _as(email: str, role: str = "manager") -> dict[str, str]:
        """Log in as another seeded account (e.g. a department head's manager login)."""
        r = client.post("/api/v1/auth/login",
                        json={"email": email, "password": DEMO_PASSWORDS[role]})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    _login.as_email = _as

    return _login

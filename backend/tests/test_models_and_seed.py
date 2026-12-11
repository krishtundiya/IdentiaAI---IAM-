import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base
from app.models import (
    Application,
    Department,
    Employee,
    Entitlement,
    SodRule,
)
from app.seed.seed_data import reset_database, seed_database


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _set_pragma(dbapi_conn, _record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    with TestingSession() as session:
        yield session


def test_foreign_key_enforcement(db_session: Session) -> None:
    emp = Employee(
        employee_number="SYN-9999",
        name="Invalid Dept User",
        email="invalid@identia.local",
        job_title="Analyst",
        department_id=9999,
        ad_username="syn_invalid",
    )
    db_session.add(emp)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_unique_and_sod_constraints(db_session: Session) -> None:
    ent = Entitlement(name="ent:test:only", risk_level="low")
    db_session.add(ent)
    db_session.flush()

    bad_sod = SodRule(
        name="Self Conflict",
        entitlement_a_id=ent.id,
        entitlement_b_id=ent.id,
        severity="high",
    )
    db_session.add(bad_sod)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_seed_is_repeatable_and_meets_counts(db_session: Session) -> None:
    first = seed_database(db_session)
    assert first["status"] == 1
    assert first["employees"] >= 100

    second = seed_database(db_session)
    assert second["status"] == 0
    assert second["employees"] == first["employees"]

    assert db_session.query(Department).count() >= 5
    assert db_session.query(Application).count() >= 8
    assert db_session.query(Employee).filter(Employee.is_synthetic.is_(True)).count() >= 100

    reset_database(db_session)
    assert db_session.query(Employee).count() == 0


def test_seeded_tickets_read_like_a_real_queue(db):
    """Transformation Phase 6: varied wording, spread-out dates, numbers follow dates."""
    from app.models import Ticket

    seeded = db.scalars(select(Ticket).where(Ticket.ticket_number.like("INC-SYN-11%"))
                        .order_by(Ticket.ticket_number)).all()
    assert len(seeded) == 18
    assert len({t.short_description for t in seeded}) == 18
    opened = [t.created_at for t in seeded]
    assert opened == sorted(opened)
    assert len({d.date() for d in opened}) >= 10
    for t in seeded:
        if t.status in ("resolved", "closed"):
            assert t.resolved_at and t.resolved_at >= t.created_at
        if t.status == "closed":
            assert t.closed_at
        if t.status == "open":
            assert t.resolved_at is None

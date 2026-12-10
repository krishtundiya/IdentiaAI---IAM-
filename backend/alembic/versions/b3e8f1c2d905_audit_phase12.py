"""audit_phase12: consistent audit fields and append-only audit_logs

Revision ID: b3e8f1c2d905
Revises: a7d3e9b2c614
Create Date: 2026-12-14 10:00:00.000000

"""
import json
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b3e8f1c2d905"
down_revision: str | None = "a7d3e9b2c614"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TRIGGERS = {
    "audit_logs_no_update": "CREATE TRIGGER audit_logs_no_update BEFORE UPDATE ON audit_logs "
                            "BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END",
    "audit_logs_no_delete": "CREATE TRIGGER audit_logs_no_delete BEFORE DELETE ON audit_logs "
                            "BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END",
}
DENIED = {"login_throttled", "knowledge_upload_rejected", "access_request_policy_blocked"}
RELATED_KEYS = {"access_request_id": "access_request", "request_id": "access_request",
                "ticket_id": "ticket", "workflow_id": "workflow"}


def _backfill(conn) -> None:
    """Derive the new fields for existing rows the same way record_audit does."""
    rows = conn.execute(sa.text(
        "SELECT id, action, target_type, target_id, details_json FROM audit_logs")).all()
    for rid, action, ttype, tid, raw in rows:
        try:
            d = json.loads(raw or "{}")
        except ValueError:
            d = {}
        result = ("denied" if action.endswith("_denied") or action in DENIED
                  else "failure" if "failed" in action else "success")
        before, after = d.get("before"), d.get("after", d.get("changes"))
        if ttype in ("access_request", "ticket", "workflow"):
            related = (ttype, tid)
        else:
            related = next(((t, d[k]) for k, t in RELATED_KEYS.items()
                            if d.get(k) is not None), (None, None))
        emp = (int(tid) if ttype == "employee" and str(tid).isdigit()
               else d.get("employee_id") if isinstance(d.get("employee_id"), int) else None)
        conn.execute(sa.text(
            "UPDATE audit_logs SET result=:r, before_json=:b, after_json=:a, "
            "related_type=:rt, related_id=:ri, employee_id=:e WHERE id=:id"),
            {"r": result, "b": None if before is None else json.dumps(before),
             "a": None if after is None else json.dumps(after), "rt": related[0],
             "ri": None if related[1] is None else str(related[1]), "e": emp, "id": rid})


def upgrade() -> None:
    with op.batch_alter_table("audit_logs") as batch:
        batch.add_column(sa.Column("result", sa.String(20), server_default="success",
                                   nullable=False))
        batch.add_column(sa.Column("before_json", sa.Text(), nullable=True))
        batch.add_column(sa.Column("after_json", sa.Text(), nullable=True))
        batch.add_column(sa.Column("related_type", sa.String(40), nullable=True))
        batch.add_column(sa.Column("related_id", sa.String(80), nullable=True))
        batch.add_column(sa.Column("employee_id", sa.Integer(), nullable=True))
        batch.create_index("ix_audit_logs_result", ["result"])
        batch.create_index("ix_audit_logs_related_type", ["related_type"])
        batch.create_index("ix_audit_logs_employee_id", ["employee_id"])
    conn = op.get_bind()
    _backfill(conn)
    if conn.dialect.name == "sqlite":
        # Created last: batch operations recreate the table and would drop them.
        for ddl in TRIGGERS.values():
            op.execute(ddl)


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        for name in TRIGGERS:
            op.execute(f"DROP TRIGGER IF EXISTS {name}")
    with op.batch_alter_table("audit_logs") as batch:
        batch.drop_index("ix_audit_logs_employee_id")
        batch.drop_index("ix_audit_logs_related_type")
        batch.drop_index("ix_audit_logs_result")
        for col in ("employee_id", "related_id", "related_type", "after_json", "before_json",
                    "result"):
            batch.drop_column(col)

"""analytics_phase11: stored risk findings with investigation status

Revision ID: a7d3e9b2c614
Revises: f5c1a8d9e342
Create Date: 2026-12-13 10:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7d3e9b2c614"
down_revision: str | None = "f5c1a8d9e342"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "risk_findings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("employee_id", sa.Integer(),
                  sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_id", sa.String(60), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("severity", sa.String(30), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("status_note", sa.Text(), nullable=True),
        sa.Column("first_detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by_user_id", sa.Integer(),
                  sa.ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("employee_id", "rule_id", name="uq_risk_finding"),
    )
    op.create_index("ix_risk_findings_employee_id", "risk_findings", ["employee_id"])
    op.create_index("ix_risk_findings_rule_id", "risk_findings", ["rule_id"])
    op.create_index("ix_risk_findings_status", "risk_findings", ["status"])


def downgrade() -> None:
    op.drop_table("risk_findings")

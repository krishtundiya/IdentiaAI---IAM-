"""access_phase9: multi-stage approvals, provisioning state, employee roles

Revision ID: e2b7c9d41f58
Revises: d8a3f5b21c07
Create Date: 2026-12-11 14:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e2b7c9d41f58"
down_revision: str | None = "d8a3f5b21c07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("access_requests") as batch:
        batch.add_column(sa.Column("request_type", sa.String(20), nullable=False,
                                   server_default="grant"))
        batch.add_column(sa.Column("required_stages", sa.Integer(), nullable=False,
                                   server_default="1"))
        batch.add_column(sa.Column("current_stage", sa.String(20), nullable=True))
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("provisioned_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("provisioning_error", sa.Text(), nullable=True))
        batch.add_column(sa.Column("policy_result_json", sa.Text(), nullable=True))
        batch.create_index("ix_access_requests_request_type", ["request_type"])
    with op.batch_alter_table("approvals") as batch:
        batch.add_column(sa.Column("stage", sa.String(20), nullable=False,
                                   server_default="manager"))
    # Existing data: privileged grants need two approvals; pending ones start at "manager".
    op.execute("UPDATE access_requests SET required_stages = 2 WHERE group_id IN "
               "(SELECT id FROM access_groups WHERE risk_level IN ('high', 'critical'))")
    op.execute("UPDATE access_requests SET current_stage = 'manager' WHERE status = 'pending'")

    op.create_table(
        "employee_roles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("employee_id", sa.Integer(),
                  sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("assigned_by_user_id", sa.Integer(),
                  sa.ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.UniqueConstraint("employee_id", "role_id", name="uq_employee_role"),
    )
    op.create_index("ix_employee_roles_employee_id", "employee_roles", ["employee_id"])
    op.create_index("ix_employee_roles_role_id", "employee_roles", ["role_id"])


def downgrade() -> None:
    op.drop_table("employee_roles")
    with op.batch_alter_table("approvals") as batch:
        batch.drop_column("stage")
    with op.batch_alter_table("access_requests") as batch:
        batch.drop_index("ix_access_requests_request_type")
        for col in ("policy_result_json", "provisioning_error", "provisioned_at", "updated_at",
                    "current_stage", "required_stages", "request_type"):
            batch.drop_column(col)

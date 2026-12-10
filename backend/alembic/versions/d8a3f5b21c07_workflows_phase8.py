"""workflows_phase8: role mappings, connector status, workflow engine fields

Revision ID: d8a3f5b21c07
Revises: c41d8e2f6a90
Create Date: 2026-12-11 10:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d8a3f5b21c07"
down_revision: str | None = "c41d8e2f6a90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
    )
    op.create_index("ix_roles_name", "roles", ["name"], unique=True)
    op.create_table(
        "role_groups",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("group_id", sa.Integer(),
                  sa.ForeignKey("access_groups.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("role_id", "group_id", name="uq_role_group"),
    )
    op.create_index("ix_role_groups_role_id", "role_groups", ["role_id"])
    op.create_index("ix_role_groups_group_id", "role_groups", ["group_id"])
    op.create_table(
        "department_roles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("department_id", sa.Integer(),
                  sa.ForeignKey("departments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"),
                  nullable=False),
        sa.UniqueConstraint("department_id", "role_id", name="uq_department_role"),
    )
    op.create_index("ix_department_roles_department_id", "department_roles", ["department_id"])
    op.create_index("ix_department_roles_role_id", "department_roles", ["role_id"])

    with op.batch_alter_table("applications") as batch:
        batch.add_column(sa.Column("connector_status", sa.String(20), nullable=False,
                                   server_default="online"))

    with op.batch_alter_table("workflows") as batch:
        batch.add_column(sa.Column("reason", sa.Text(), nullable=True))
        batch.add_column(sa.Column("params_json", sa.Text(), nullable=True))
        batch.add_column(sa.Column("report_json", sa.Text(), nullable=True))
        batch.add_column(sa.Column("idempotency_key", sa.String(100), nullable=True))
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_unique_constraint("uq_workflows_idempotency_key", ["idempotency_key"])

    with op.batch_alter_table("workflow_steps") as batch:
        batch.add_column(sa.Column("step_type", sa.String(40), nullable=False,
                                   server_default="record"))
        batch.add_column(sa.Column("group_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("access_request_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("error_message", sa.Text(), nullable=True))
        batch.add_column(sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key("fk_workflow_steps_group", "access_groups", ["group_id"], ["id"],
                                 ondelete="SET NULL")
        batch.create_foreign_key("fk_workflow_steps_access_request", "access_requests",
                                 ["access_request_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    with op.batch_alter_table("workflow_steps") as batch:
        batch.drop_constraint("fk_workflow_steps_access_request", type_="foreignkey")
        batch.drop_constraint("fk_workflow_steps_group", type_="foreignkey")
        for col in ("completed_at", "started_at", "error_message", "attempts",
                    "access_request_id", "group_id", "step_type"):
            batch.drop_column(col)
    with op.batch_alter_table("workflows") as batch:
        batch.drop_constraint("uq_workflows_idempotency_key", type_="unique")
        for col in ("completed_at", "updated_at", "idempotency_key", "report_json",
                    "params_json", "reason"):
            batch.drop_column(col)
    with op.batch_alter_table("applications") as batch:
        batch.drop_column("connector_status")
    op.drop_table("department_roles")
    op.drop_table("role_groups")
    op.drop_table("roles")

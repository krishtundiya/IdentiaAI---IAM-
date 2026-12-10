"""governance_phase10: certification campaigns, review decisions, SoD rules and conflicts

Revision ID: f5c1a8d9e342
Revises: e2b7c9d41f58
Create Date: 2026-12-12 10:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f5c1a8d9e342"
down_revision: str | None = "e2b7c9d41f58"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("access_review_campaigns") as batch:
        batch.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch.add_column(sa.Column("scope_type", sa.String(30), nullable=False,
                                   server_default="all"))
        batch.add_column(sa.Column("scope_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("reviewer_strategy", sa.String(20), nullable=False,
                                   server_default="manager"))
        batch.add_column(sa.Column("fallback_reviewer_user_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("created_by_user_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=True,
                                   server_default=sa.func.now()))
        batch.add_column(sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key("fk_campaign_fallback_reviewer", "app_users",
                                 ["fallback_reviewer_user_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_campaign_created_by", "app_users",
                                 ["created_by_user_id"], ["id"], ondelete="SET NULL")

    with op.batch_alter_table("access_review_items") as batch:
        batch.add_column(sa.Column("employee_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("group_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("basis", sa.String(30), nullable=True))
        batch.add_column(sa.Column("comments", sa.Text(), nullable=True))
        batch.add_column(sa.Column("decided_by_user_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("access_request_id", sa.Integer(), nullable=True))
        batch.create_index("ix_access_review_items_employee_id", ["employee_id"])
        batch.create_foreign_key("fk_review_item_employee", "employees", ["employee_id"],
                                 ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_review_item_group", "access_groups", ["group_id"], ["id"],
                                 ondelete="CASCADE")
        batch.create_foreign_key("fk_review_item_decided_by", "app_users",
                                 ["decided_by_user_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_review_item_request", "access_requests",
                                 ["access_request_id"], ["id"], ondelete="SET NULL")
    # Existing items: snapshot subject and group from the membership.
    op.execute("UPDATE access_review_items SET "
               "employee_id = (SELECT employee_id FROM employee_groups eg "
               "WHERE eg.id = access_review_items.employee_group_id), "
               "group_id = (SELECT group_id FROM employee_groups eg "
               "WHERE eg.id = access_review_items.employee_group_id)")

    with op.batch_alter_table("sod_rules") as batch:
        batch.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch.add_column(sa.Column("remediation", sa.Text(), nullable=True))
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False,
                                   server_default=sa.true()))
        batch.add_column(sa.Column("created_by_user_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=True,
                                   server_default=sa.func.now()))
        batch.create_foreign_key("fk_sod_rule_created_by", "app_users",
                                 ["created_by_user_id"], ["id"], ondelete="SET NULL")

    op.create_table(
        "sod_conflicts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("rule_id", sa.Integer(), sa.ForeignKey("sod_rules.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("employee_id", sa.Integer(),
                  sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("status_note", sa.Text(), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by_user_id", sa.Integer(),
                  sa.ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("rule_id", "employee_id", name="uq_sod_conflict"),
    )
    op.create_index("ix_sod_conflicts_rule_id", "sod_conflicts", ["rule_id"])
    op.create_index("ix_sod_conflicts_employee_id", "sod_conflicts", ["employee_id"])
    op.create_index("ix_sod_conflicts_status", "sod_conflicts", ["status"])


def downgrade() -> None:
    op.drop_table("sod_conflicts")
    with op.batch_alter_table("sod_rules") as batch:
        batch.drop_constraint("fk_sod_rule_created_by", type_="foreignkey")
        for col in ("created_at", "created_by_user_id", "is_active", "remediation", "description"):
            batch.drop_column(col)
    with op.batch_alter_table("access_review_items") as batch:
        for fk in ("fk_review_item_request", "fk_review_item_decided_by", "fk_review_item_group",
                   "fk_review_item_employee"):
            batch.drop_constraint(fk, type_="foreignkey")
        batch.drop_index("ix_access_review_items_employee_id")
        for col in ("access_request_id", "decided_by_user_id", "comments", "basis", "group_id",
                    "employee_id"):
            batch.drop_column(col)
    with op.batch_alter_table("access_review_campaigns") as batch:
        batch.drop_constraint("fk_campaign_created_by", type_="foreignkey")
        batch.drop_constraint("fk_campaign_fallback_reviewer", type_="foreignkey")
        for col in ("completed_at", "created_at", "created_by_user_id",
                    "fallback_reviewer_user_id", "reviewer_strategy", "scope_id", "scope_type",
                    "description"):
            batch.drop_column(col)

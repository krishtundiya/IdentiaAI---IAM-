"""auth_phase3: link app_users to employees, add revoked_tokens

Revision ID: a3f9c1d27b10
Revises: 041f71e45873
Create Date: 2026-12-10 10:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a3f9c1d27b10"
down_revision: str | Sequence[str] | None = "041f71e45873"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("app_users") as batch:
        batch.add_column(sa.Column("employee_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_app_users_employee_id", "employees", ["employee_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_unique_constraint("uq_app_users_employee_id", ["employee_id"])
    op.create_table(
        "revoked_tokens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_revoked_tokens_jti"), "revoked_tokens", ["jti"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_revoked_tokens_jti"), table_name="revoked_tokens")
    op.drop_table("revoked_tokens")
    with op.batch_alter_table("app_users") as batch:
        batch.drop_constraint("uq_app_users_employee_id", type_="unique")
        batch.drop_constraint("fk_app_users_employee_id", type_="foreignkey")
        batch.drop_column("employee_id")

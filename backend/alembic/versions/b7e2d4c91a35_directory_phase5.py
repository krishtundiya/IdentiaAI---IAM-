"""directory_phase5: organizational units, directory account state, membership removal

Revision ID: b7e2d4c91a35
Revises: a3f9c1d27b10
Create Date: 2026-12-11 09:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b7e2d4c91a35"
down_revision: str | Sequence[str] | None = "a3f9c1d27b10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "organizational_units",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("distinguished_name", sa.String(length=400), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("description", sa.String(length=300), nullable=True),
        sa.ForeignKeyConstraint(["parent_id"], ["organizational_units.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_organizational_units_distinguished_name"), "organizational_units",
                    ["distinguished_name"], unique=True)
    op.create_index(op.f("ix_organizational_units_parent_id"), "organizational_units",
                    ["parent_id"], unique=False)

    with op.batch_alter_table("employees") as batch:
        batch.add_column(sa.Column("ad_account_enabled", sa.Boolean(), server_default=sa.true(),
                                   nullable=False))
        batch.add_column(sa.Column("ad_must_change_password", sa.Boolean(),
                                   server_default=sa.false(), nullable=False))
        batch.add_column(sa.Column("ad_password_last_set", sa.DateTime(timezone=True),
                                   nullable=True))
        batch.add_column(sa.Column("ad_last_logon_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("ou_id", sa.Integer(), nullable=True))
        batch.create_index(batch.f("ix_employees_ad_account_enabled"), ["ad_account_enabled"])
        batch.create_index(batch.f("ix_employees_ad_last_logon_at"), ["ad_last_logon_at"])
        batch.create_index(batch.f("ix_employees_ou_id"), ["ou_id"])
        batch.create_foreign_key("fk_employees_ou_id", "organizational_units", ["ou_id"], ["id"],
                                 ondelete="SET NULL")

    with op.batch_alter_table("employee_groups") as batch:
        batch.add_column(sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("employee_groups") as batch:
        batch.drop_column("removed_at")
    with op.batch_alter_table("employees") as batch:
        batch.drop_constraint("fk_employees_ou_id", type_="foreignkey")
        batch.drop_index(batch.f("ix_employees_ou_id"))
        batch.drop_index(batch.f("ix_employees_ad_last_logon_at"))
        batch.drop_index(batch.f("ix_employees_ad_account_enabled"))
        for col in ("ou_id", "ad_last_logon_at", "ad_password_last_set",
                    "ad_must_change_password", "ad_account_enabled"):
            batch.drop_column(col)
    op.drop_index(op.f("ix_organizational_units_parent_id"), table_name="organizational_units")
    op.drop_index(op.f("ix_organizational_units_distinguished_name"),
                  table_name="organizational_units")
    op.drop_table("organizational_units")

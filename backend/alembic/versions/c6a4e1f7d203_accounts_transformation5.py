"""accounts_transformation5: credentials_changed_at on app_users

Revision ID: c6a4e1f7d203
Revises: b3e8f1c2d905
Create Date: 2026-12-11 22:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c6a4e1f7d203"
down_revision: str | None = "b3e8f1c2d905"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("app_users") as batch:
        batch.add_column(sa.Column("credentials_changed_at", sa.DateTime(timezone=True),
                                   nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("app_users") as batch:
        batch.drop_column("credentials_changed_at")

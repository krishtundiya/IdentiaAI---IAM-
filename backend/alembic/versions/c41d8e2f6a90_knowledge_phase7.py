"""knowledge_phase7: document metadata, audience, chunk page/section

Revision ID: c41d8e2f6a90
Revises: 5f11a59143c5
Create Date: 2026-12-10 12:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c41d8e2f6a90"
down_revision: str | None = "5f11a59143c5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("knowledge_documents") as batch:
        batch.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch.add_column(sa.Column("audience", sa.String(20), nullable=False, server_default="all"))
        batch.add_column(sa.Column("file_type", sa.String(10), nullable=False, server_default="text"))
        batch.add_column(sa.Column("original_filename", sa.String(255), nullable=True))
        batch.add_column(sa.Column("storage_name", sa.String(80), nullable=True))
        batch.add_column(sa.Column("file_size", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("sha256", sa.String(64), nullable=True))
        batch.add_column(sa.Column("page_count", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("uploaded_by_user_id", sa.Integer(), nullable=True))
        batch.create_index("ix_knowledge_documents_audience", ["audience"])
        batch.create_unique_constraint("uq_knowledge_documents_sha256", ["sha256"])
        batch.create_foreign_key("fk_knowledge_documents_uploaded_by", "app_users",
                                 ["uploaded_by_user_id"], ["id"], ondelete="SET NULL")
    with op.batch_alter_table("knowledge_chunks") as batch:
        batch.add_column(sa.Column("page_number", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("section", sa.String(200), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("knowledge_chunks") as batch:
        batch.drop_column("section")
        batch.drop_column("page_number")
    with op.batch_alter_table("knowledge_documents") as batch:
        batch.drop_constraint("fk_knowledge_documents_uploaded_by", type_="foreignkey")
        batch.drop_constraint("uq_knowledge_documents_sha256", type_="unique")
        batch.drop_index("ix_knowledge_documents_audience")
        for col in ("uploaded_by_user_id", "page_count", "sha256", "file_size", "storage_name",
                    "original_filename", "file_type", "audience", "description"):
            batch.drop_column(col)

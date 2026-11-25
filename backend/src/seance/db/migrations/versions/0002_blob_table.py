"""Add blob table for PostgresBlobStore.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "blob",
        sa.Column("sha256", sa.String(64), primary_key=True),
        sa.Column("data", sa.LargeBinary, nullable=False),
    )
    # Grant to seance_app (best-effort)
    bind = op.get_bind()
    try:
        bind.execute(sa.text("GRANT SELECT, INSERT ON blob TO seance_app"))
    except Exception:
        pass


def downgrade() -> None:
    op.drop_table("blob")

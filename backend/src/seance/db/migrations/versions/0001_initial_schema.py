"""Initial schema: source, capture tables, triggers, role (optional).

Revision ID: 0001
Revises:
Create Date: 2026-11-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- source table ---
    op.create_table(
        "source",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("url", sa.Text, nullable=False, unique=True),
        sa.Column("label", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.Column("watch_schedule", sa.Text, nullable=True),
    )

    # --- capture table ---
    op.create_table(
        "capture",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("source_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("source.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requested_url", sa.Text, nullable=False),
        sa.Column("final_url", sa.Text, nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("adapter", sa.String(64), nullable=False),
        sa.Column("status_code", sa.Integer, nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("error_reason", sa.Text, nullable=True),
        sa.Column("content_type", sa.Text, nullable=True),
        sa.Column("raw_sha256", sa.String(64), nullable=True),
        sa.Column("normalized_sha256", sa.String(64), nullable=True),
        sa.Column("normalizer_version", sa.Text, nullable=True),
        sa.Column("normalization_fallback", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("truncated", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("storage_path", sa.Text, nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_index(
        "ix_capture_source_normalized",
        "capture",
        ["source_id", "normalized_sha256"],
    )

    # --- seance_app role (optional — skipped if role creation is not permitted) ---
    # Import settings here to get the password
    _create_app_role()


def _create_app_role() -> None:
    """Create seance_app role and grant privileges. Skip if already exists or no permission."""
    import os
    password = os.environ.get("SEANCE_APP_DB_PASSWORD", "")
    if not password:
        return

    bind = op.get_bind()
    # Check if role exists
    result = bind.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'seance_app'")
    )
    if result.fetchone() is None:
        try:
            bind.execute(
                sa.text(f"CREATE ROLE seance_app WITH LOGIN PASSWORD :pw"),
                {"pw": password},
            )
        except Exception:
            pass  # role creation not permitted — skip

    # Grants (best-effort)
    try:
        bind.execute(sa.text(
            "GRANT SELECT, INSERT, UPDATE ON source TO seance_app"
        ))
        bind.execute(sa.text(
            "GRANT SELECT, INSERT ON capture TO seance_app"
        ))
    except Exception:
        pass


def downgrade() -> None:
    op.drop_index("ix_capture_source_normalized", table_name="capture")
    op.drop_table("capture")
    op.drop_table("source")

"""Add append-only triggers and revoke privileges.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # --- capture: immutable ---
    bind.execute(sa.text("""
        CREATE OR REPLACE FUNCTION capture_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'capture rows are append-only';
        END;
        $$
    """))
    bind.execute(sa.text("""
        DROP TRIGGER IF EXISTS trg_capture_immutable ON capture;
        CREATE TRIGGER trg_capture_immutable
            BEFORE UPDATE OR DELETE ON capture
            FOR EACH ROW EXECUTE FUNCTION capture_immutable()
    """))
    bind.execute(sa.text("""
        DROP TRIGGER IF EXISTS trg_capture_no_truncate ON capture;
        CREATE TRIGGER trg_capture_no_truncate
            BEFORE TRUNCATE ON capture
            EXECUTE FUNCTION capture_immutable()
    """))

    # --- source: guard immutable fields, block delete ---
    bind.execute(sa.text("""
        CREATE OR REPLACE FUNCTION source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'source rows cannot be deleted';
            END IF;
            IF NEW.id         IS DISTINCT FROM OLD.id         OR
               NEW.url        IS DISTINCT FROM OLD.url        OR
               NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                RAISE EXCEPTION 'source.id, url, and created_at are immutable';
            END IF;
            RETURN NEW;
        END;
        $$
    """))
    bind.execute(sa.text("""
        DROP TRIGGER IF EXISTS trg_source_guard ON source;
        CREATE TRIGGER trg_source_guard
            BEFORE UPDATE OR DELETE ON source
            FOR EACH ROW EXECUTE FUNCTION source_guard()
    """))

    # Revoke privileges from seance_app (best-effort)
    for stmt in [
        "REVOKE UPDATE, DELETE ON capture FROM seance_app",
        "REVOKE DELETE ON source FROM seance_app",
    ]:
        try:
            bind.execute(sa.text(stmt))
        except Exception:
            pass


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("DROP TRIGGER IF EXISTS trg_capture_immutable ON capture"))
    bind.execute(sa.text("DROP TRIGGER IF EXISTS trg_capture_no_truncate ON capture"))
    bind.execute(sa.text("DROP TRIGGER IF EXISTS trg_source_guard ON source"))
    bind.execute(sa.text("DROP FUNCTION IF EXISTS capture_immutable"))
    bind.execute(sa.text("DROP FUNCTION IF EXISTS source_guard"))

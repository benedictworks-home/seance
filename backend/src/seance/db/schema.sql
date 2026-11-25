-- Séance reference DDL
-- This file is for reference only; Alembic manages the actual schema.

CREATE TABLE IF NOT EXISTS source (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    url             TEXT NOT NULL UNIQUE,
    label           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    watch_schedule  TEXT
);

CREATE TABLE IF NOT EXISTS capture (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id              UUID NOT NULL REFERENCES source(id) ON DELETE RESTRICT,
    requested_url          TEXT NOT NULL,
    final_url              TEXT NOT NULL,
    captured_at            TIMESTAMPTZ NOT NULL,
    adapter                TEXT NOT NULL,
    status_code            INTEGER NOT NULL,
    status                 TEXT NOT NULL,
    error_reason           TEXT,
    content_type           TEXT,
    raw_sha256             CHAR(64),
    normalized_sha256      CHAR(64),
    normalizer_version     TEXT,
    normalization_fallback BOOLEAN NOT NULL DEFAULT FALSE,
    truncated              BOOLEAN NOT NULL DEFAULT FALSE,
    storage_path           TEXT,
    archived_at            TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_capture_source_normalized
    ON capture (source_id, normalized_sha256);

-- Append-only triggers (TASK-13)
CREATE OR REPLACE FUNCTION capture_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'capture rows are append-only';
END;
$$;

CREATE TRIGGER trg_capture_immutable
    BEFORE UPDATE OR DELETE ON capture
    FOR EACH ROW EXECUTE FUNCTION capture_immutable();

CREATE TRIGGER trg_capture_no_truncate
    BEFORE TRUNCATE ON capture
    EXECUTE FUNCTION capture_immutable();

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
$$;

CREATE TRIGGER trg_source_guard
    BEFORE UPDATE OR DELETE ON source
    FOR EACH ROW EXECUTE FUNCTION source_guard();

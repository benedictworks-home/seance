# Spec: seance-app — Design

## Modules added

- `backend/src/seance/core/diff.py` — diff engine
- `backend/src/seance/core/certificate.py` — certificate builder + verify
- `backend/src/seance/adapters/postgres_blob_store.py` — PostgresBlobStore
- `backend/src/seance/adapters/wayback_adapter.py` — WaybackArchiveAdapter
- `backend/src/seance/api/main.py` — FastAPI app
- `backend/src/seance/api/schemas.py` — Pydantic response schemas
- `backend/src/seance/db/migrations/versions/0002_blob_table.py` — blob table migration
- `backend/src/seance/db/migrations/versions/0003_capture_archived_at.py` — archived_at column (already in 0001)
- `backend/src/seance/db/migrations/versions/0004_append_only_triggers.py` — triggers

## Settings additions

- `SEANCE_BLOB_STORE_BACKEND` = "file" | "postgres" (default "file")
- `SEANCE_CORS_ORIGINS` = comma-separated list (default "*")
- `SEANCE_WAYBACK_FALLBACK` = true | false (default true)

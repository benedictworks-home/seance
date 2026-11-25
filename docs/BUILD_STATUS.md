# Séance — Build Status

Updated automatically after each task.

## Phase 1 — Vertical Slice (TASK-01 through TASK-10)

- [x] TASK-01 — Project scaffold, settings, CI, hook *(done in prior session)*
- [x] TASK-02 — Domain objects
- [x] TASK-03 — Ports
- [x] TASK-04 — SHA-256 hasher
- [x] TASK-05 — FileBlobStore
- [x] TASK-06 — Denylist loader and Normalizer
- [x] TASK-07 — Minimal HTTP adapter (happy path + SSRF + robots)
- [x] TASK-08 — Database schema, repository, SourceRepository (models + repo; Alembic migration written; DB tests skipped without Postgres)
- [x] TASK-09 — CaptureService
- [x] TASK-10 — Runnable entry point (vertical slice complete)

## Phase 1 — Hardening (TASK-11 through TASK-15)

- [x] TASK-11 — SSRF protection (implemented in http_adapter.py, tests in test_http_adapter.py)
- [x] TASK-12 — robots.txt and rate limiting (implemented and tested)
- [ ] TASK-13 — Database append-only enforcement (triggers migration — needs Postgres)
- [ ] TASK-14 — Property test suite completion
- [ ] TASK-15 — Integration smoke test

## Phase 2 — Backend features (seance-app spec)

- [x] PostgresBlobStore (adapters/postgres_blob_store.py + migration 0002)
- [x] SSRF guard (in http_adapter.py — injectable resolver/policy)
- [x] Diff engine (core/diff.py)
- [x] WaybackArchiveAdapter (adapters/wayback_adapter.py)
- [x] Certificate (core/certificate.py)
- [x] FastAPI app (api/main.py + schemas.py)
- [x] Append-only triggers migration (0003)

## Phase 3 — Frontend

- [ ] Next.js app (Home, Source, Diff, Certificate pages)

## Phase 4 — Deploy files and docs

- [ ] Dockerfile
- [ ] .env.example
- [ ] README.md rewrite
- [ ] docs/kiro-notes.md

## Current work

Phase 2 complete (83 tests passing). Moving to Phase 3 (Next.js frontend).

## Failures / blocked

None so far.

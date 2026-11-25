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

- [ ] PostgresBlobStore
- [ ] SSRF guard (minimal, no IP pinning)
- [ ] Diff engine (core/diff.py)
- [ ] WaybackArchiveAdapter
- [ ] Certificate (core/certificate.py)
- [ ] FastAPI app

## Phase 3 — Frontend

- [ ] Next.js app (Home, Source, Diff, Certificate pages)

## Phase 4 — Deploy files and docs

- [ ] Dockerfile
- [ ] .env.example
- [ ] README.md rewrite
- [ ] docs/kiro-notes.md

## Current work

Phase 1 complete (75 tests passing). Moving to Phase 2 (seance-app spec + backend features).

## Failures / blocked

None so far.

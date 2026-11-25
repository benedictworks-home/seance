# Spec: seance-app — Requirements

> Status: APPROVED

## REQ-01 — PostgresBlobStore
WHEN a blob is stored THEN the system SHALL write content to a `blob` table (bytea column)
using the sha256 as the key, selectable via `SEANCE_BLOB_STORE_BACKEND=postgres`.

## REQ-02 — SSRF guard
WHEN a live URL is fetched THEN the system SHALL resolve the host, block non-global addresses
(including 100.64.0.0/10 and ::ffff:0:0/96), and re-check on every redirect hop.

## REQ-03 — Diff engine
WHEN two captures are compared THEN the system SHALL return "unchanged" if hashes match,
a unified diff with line counts for text, or changed paths for JSON.

## REQ-04 — WaybackArchiveAdapter
WHEN a live fetch ends as http_error or fetch_error THEN the system SHALL query the Wayback
availability API and return the most recent archived snapshot as a RawCapture with
adapter="wayback" and archived_at set.

## REQ-05 — Certificate
WHEN a certificate is requested for an ok capture THEN the system SHALL compute a canonical
JSON certificate and return a certificate_id (SHA-256 of the JSON).

## REQ-06 — Certificate verify
WHEN verify is called THEN the system SHALL re-read the blob, re-hash it, and return
pass/fail.

## REQ-07 — FastAPI app
WHEN the app starts THEN it SHALL expose: POST /sources, POST /sources/{id}/capture,
GET /sources, GET /sources/{id}/captures, GET /captures/{id}/diff,
GET /captures/{id}/content, GET /captures/{id}/certificate, GET /certificates/verify,
GET /health.

## REQ-08 — CORS
WHEN an API request arrives with an Origin header THEN the system SHALL allow origins
configured by SEANCE_CORS_ORIGINS.

## REQ-09 — Ghost captures flagged
WHEN a capture has adapter="wayback" THEN all API responses for that capture SHALL include
is_ghost=true and archived_at.

## REQ-10 — Certificate refuses truncated/non-ok
WHEN a certificate is requested for a non-ok or truncated capture THEN the system SHALL
return HTTP 422.

"""
Certificate — produce and verify citation certificates for captures.

A certificate is computed on demand from a CaptureRecord. It is a
canonical JSON object (sorted keys, compact) whose SHA-256 hash is the
certificate_id.

Refuses to certify:
- Non-ok captures (status != "ok")
- Truncated captures
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime

from seance.core.domain import CaptureRecord
from seance.core.exceptions import SeanceError
from seance.core.hasher import sha256_hex


class CertificateError(SeanceError):
    """Raised when a certificate cannot be produced for a capture."""


@dataclass(frozen=True)
class Certificate:
    certificate_id: str       # SHA-256 of the canonical JSON
    source_url: str
    capture_id: str
    captured_at: str          # ISO 8601 UTC
    raw_sha256: str
    normalized_sha256: str
    previous_normalized_sha256: str | None
    adapter: str
    normalization_fallback: bool
    archived_at: str | None   # ISO 8601 UTC or None


def build_certificate(
    record: CaptureRecord,
    previous_normalized_sha256: str | None = None,
) -> Certificate:
    """Build a Certificate from a CaptureRecord.

    Raises CertificateError for non-ok or truncated captures.
    """
    if record.status != "ok":
        raise CertificateError(
            f"Cannot certify capture with status={record.status!r} "
            f"(only 'ok' captures can be certified)"
        )
    if record.truncated:
        raise CertificateError(
            "Cannot certify a truncated capture (body was cut off)"
        )
    if not record.normalized_sha256:
        raise CertificateError("Capture has no normalized_sha256; cannot certify")

    # Canonical payload (sorted keys, compact)
    payload = {
        "adapter": record.adapter,
        "archived_at": record.archived_at.isoformat() if record.archived_at else None,
        "capture_id": str(record.id),
        "captured_at": record.captured_at.isoformat(),
        "normalization_fallback": record.normalization_fallback,
        "normalized_sha256": record.normalized_sha256,
        "previous_normalized_sha256": previous_normalized_sha256,
        "raw_sha256": record.raw_sha256 or "",
        "source_url": record.requested_url,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    certificate_id = sha256_hex(canonical.encode("utf-8"))

    return Certificate(
        certificate_id=certificate_id,
        source_url=record.requested_url,
        capture_id=str(record.id),
        captured_at=record.captured_at.isoformat(),
        raw_sha256=record.raw_sha256 or "",
        normalized_sha256=record.normalized_sha256,
        previous_normalized_sha256=previous_normalized_sha256,
        adapter=record.adapter,
        normalization_fallback=record.normalization_fallback,
        archived_at=record.archived_at.isoformat() if record.archived_at else None,
    )


def verify_certificate(
    record: CaptureRecord,
    store,  # BlobStore
    previous_normalized_sha256: str | None = None,
) -> bool:
    """Re-read the blob, re-hash it, and check it matches the record.

    Returns True if verification passes, False otherwise.
    """
    if not record.normalized_sha256:
        return False
    try:
        blob = store.get(record.normalized_sha256)
    except Exception:
        return False
    actual = sha256_hex(blob)
    return actual == record.normalized_sha256

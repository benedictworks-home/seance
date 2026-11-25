"""
Séance core domain objects.

All objects are frozen dataclasses — immutable after construction.
No imports from outside core/.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class Source:
    """A web source registered for monitoring."""

    id: UUID
    url: str
    label: str | None = None
    watch_schedule: str | None = None


@dataclass(frozen=True)
class RawCapture:
    """The raw result of one fetch attempt."""

    # Identity
    source_id: UUID
    requested_url: str
    final_url: str

    # Timing
    fetched_at: datetime

    # HTTP outcome
    status_code: int        # 0 when no HTTP response (timeout, network error, etc.)
    adapter: str            # e.g. "live_http", "wayback"

    # Body
    raw_body: bytes
    content_type: str | None   # bare MIME type, lowercased; None when no response
    charset: str | None        # charset parameter from Content-Type, or None
    truncated: bool

    # Error info
    error_reason: str | None   # "timeout", "network_error", "robots_forbidden", etc.

    # Archive info (populated by WaybackArchiveAdapter)
    archived_at: datetime | None = None


@dataclass(frozen=True)
class NormalizerResult:
    """Output of the normalizer for one RawCapture."""

    normalized_body: bytes
    normalizer_version: str
    normalization_fallback: bool


@dataclass(frozen=True)
class CaptureRecord:
    """Value object written to CaptureRepository. Mirrors the capture DB table."""

    # Identity
    id: UUID | None             # None before DB insert; set by DB default
    source_id: UUID
    requested_url: str
    final_url: str

    # Timing
    captured_at: datetime

    # Adapter
    adapter: str

    # HTTP outcome
    status_code: int
    status: str                 # "ok", "http_error", "fetch_error", etc.
    error_reason: str | None

    # Content metadata
    content_type: str | None
    raw_sha256: str | None
    normalized_sha256: str | None
    normalizer_version: str | None
    normalization_fallback: bool
    truncated: bool
    storage_path: str | None    # relative key returned by BlobStore.put

    # Archive info (populated by WaybackArchiveAdapter)
    archived_at: datetime | None = None

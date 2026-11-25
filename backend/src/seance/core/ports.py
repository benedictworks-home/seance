"""
Séance port interfaces (Protocols).

The core domain depends only on these interfaces; no concrete adapters
are imported anywhere in core/.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from seance.core.domain import CaptureRecord, RawCapture, Source


@runtime_checkable
class FetchPort(Protocol):
    """Fetch a URL and return a RawCapture. Never raises; errors are encoded
    in the returned RawCapture (status_code=0, error_reason set)."""

    def fetch(self, source: Source) -> RawCapture:
        ...


@runtime_checkable
class BlobStore(Protocol):
    """Content-addressed, append-only binary store."""

    def put(self, sha256: str, data: bytes) -> str:
        """Verify sha256(data) == sha256 (raise BlobHashMismatchError on
        mismatch), write the blob if new, return the relative storage key
        ('<prefix>/<sha256>.bin'). No-op and returns the existing key if the
        hash is already stored."""
        ...

    def exists(self, sha256: str) -> bool:
        """Return True if a blob with this sha256 is stored."""
        ...

    def get(self, sha256: str) -> bytes:
        """Return stored blob bytes; raise BlobNotFoundError if missing."""
        ...


@runtime_checkable
class CaptureRepository(Protocol):
    """Append-only repository for CaptureRecord rows."""

    def insert(self, capture: CaptureRecord) -> None:
        """Open a fresh session, insert, commit, close."""
        ...

    def insert_in_new_transaction(self, capture: CaptureRecord) -> None:
        """Identical behaviour: open a fresh session, insert, commit, close.
        Exists as a distinct method so callers signal intent; a future
        implementation may apply different isolation or retry policies without
        changing call sites."""
        ...


@runtime_checkable
class SourceRepository(Protocol):
    """Repository for Source rows."""

    def get_or_create_by_url(self, url: str) -> Source:
        """Return existing Source for url, or insert a new one and return it."""
        ...

    def get(self, source_id: UUID) -> Source:
        """Return Source by id; raise SourceNotFoundError if missing."""
        ...

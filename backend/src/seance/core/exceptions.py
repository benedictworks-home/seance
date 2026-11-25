"""
Séance domain exceptions.

No imports from outside core/.
"""

from __future__ import annotations

from uuid import UUID


class SeanceError(Exception):
    """Base class for all Séance exceptions."""


class BlobNotFoundError(SeanceError):
    """Raised when a requested blob hash is not in the store."""

    def __init__(self, sha256: str) -> None:
        super().__init__(f"Blob not found: {sha256}")
        self.sha256 = sha256


class BlobHashMismatchError(SeanceError):
    """Raised when the hash supplied to BlobStore.put does not match the data."""

    def __init__(self, expected: str, actual: str) -> None:
        super().__init__(
            f"Blob hash mismatch: expected {expected}, computed {actual}"
        )
        self.expected = expected
        self.actual = actual


class SourceNotFoundError(SeanceError):
    """Raised when no Source exists for the given id."""

    def __init__(self, source_id: UUID) -> None:
        super().__init__(f"Source not found: {source_id}")
        self.source_id = source_id


class SSRFBlockedError(SeanceError):
    """Raised internally by the HTTP adapter when a request is SSRF-blocked.

    Never propagates past LiveHttpAdapter.fetch — it is converted to a
    RawCapture sentinel. Defined here so adapter unit tests can assert it.
    """


class InvalidURLError(SeanceError):
    """Raised internally by the HTTP adapter for unparseable or invalid URLs.

    Never propagates past LiveHttpAdapter.fetch.
    """

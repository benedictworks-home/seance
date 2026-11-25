"""SHA-256 hashing utility for Séance."""

from __future__ import annotations

import hashlib


def sha256_hex(data: bytes) -> str:
    """Return the lowercase SHA-256 hex digest of *data* (64 characters)."""
    return hashlib.sha256(data).hexdigest()

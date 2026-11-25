"""Tests for SHA-256 hasher (TASK-04). Property P1."""

from __future__ import annotations

import hashlib

from hypothesis import given
from hypothesis import strategies as st

from seance.core.hasher import sha256_hex


def test_sha256_hex_known_value():
    assert sha256_hex(b"") == hashlib.sha256(b"").hexdigest()
    assert sha256_hex(b"hello") == hashlib.sha256(b"hello").hexdigest()


def test_sha256_hex_is_64_chars():
    assert len(sha256_hex(b"anything")) == 64


def test_sha256_hex_is_lowercase_hex():
    result = sha256_hex(b"test")
    assert result == result.lower()
    assert all(c in "0123456789abcdef" for c in result)


# P1: for any bytes b, sha256_hex(b) == hashlib.sha256(b).hexdigest()
@given(st.binary())
def test_p1_sha256_matches_hashlib(b: bytes) -> None:
    assert sha256_hex(b) == hashlib.sha256(b).hexdigest()

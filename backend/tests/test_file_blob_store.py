"""Tests for FileBlobStore (TASK-05). Properties P2, P7, P8, P9."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from hypothesis import given, settings as h_settings
from hypothesis import strategies as st

from seance.adapters.file_blob_store import FileBlobStore
from seance.core.exceptions import BlobHashMismatchError, BlobNotFoundError
from seance.core.hasher import sha256_hex


def _store(tmp_path: Path) -> FileBlobStore:
    return FileBlobStore(tmp_path / "blobs")


# ---------------------------------------------------------------------------
# Basic unit tests
# ---------------------------------------------------------------------------

def test_put_and_get(tmp_path: Path):
    store = _store(tmp_path)
    data = b"hello world"
    h = sha256_hex(data)
    key = store.put(h, data)
    assert store.get(h) == data
    assert key == f"{h[:2]}/{h}.bin"


def test_put_idempotent(tmp_path: Path):
    store = _store(tmp_path)
    data = b"idempotent"
    h = sha256_hex(data)
    k1 = store.put(h, data)
    k2 = store.put(h, data)
    assert k1 == k2
    # Only one file on disk
    root = tmp_path / "blobs"
    files = list(root.rglob("*.bin"))
    assert len(files) == 1


def test_exists(tmp_path: Path):
    store = _store(tmp_path)
    data = b"exists test"
    h = sha256_hex(data)
    assert not store.exists(h)
    store.put(h, data)
    assert store.exists(h)


def test_get_missing_raises(tmp_path: Path):
    store = _store(tmp_path)
    with pytest.raises(BlobNotFoundError):
        store.get("a" * 64)


def test_put_hash_mismatch_raises(tmp_path: Path):
    store = _store(tmp_path)
    data = b"some data"
    wrong_hash = "b" * 64
    with pytest.raises(BlobHashMismatchError):
        store.put(wrong_hash, data)
    # No file created
    root = tmp_path / "blobs"
    assert not list(root.rglob("*.bin")) if root.exists() else True


# ---------------------------------------------------------------------------
# Property tests
# ---------------------------------------------------------------------------

# P2: idempotent — two put calls with same (h, data) → one file, same key
@given(st.binary(min_size=1))
def test_p2_put_idempotent(data: bytes):
    import tempfile, shutil
    tmp = Path(tempfile.mkdtemp())
    try:
        store = FileBlobStore(tmp / "blobs")
        h = sha256_hex(data)
        k1 = store.put(h, data)
        k2 = store.put(h, data)
        assert k1 == k2
        root = tmp / "blobs"
        assert len(list(root.rglob("*.bin"))) == 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# P7: round-trip — get(sha256(b)) == b
@given(st.binary(min_size=1))
def test_p7_round_trip(data: bytes):
    import tempfile, shutil
    tmp = Path(tempfile.mkdtemp())
    try:
        store = FileBlobStore(tmp / "blobs")
        h = sha256_hex(data)
        store.put(h, data)
        assert store.get(h) == data
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# P8: content-addressing — sha256(get(sha256(b))) == sha256(b)
@given(st.binary(min_size=1))
def test_p8_content_addressing(data: bytes):
    import tempfile, shutil
    tmp = Path(tempfile.mkdtemp())
    try:
        store = FileBlobStore(tmp / "blobs")
        h = sha256_hex(data)
        store.put(h, data)
        retrieved = store.get(h)
        assert sha256_hex(retrieved) == h
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# P9: mismatched hash → raises, writes no file
@given(st.binary(min_size=1))
def test_p9_mismatch_no_file(data: bytes):
    import tempfile, shutil
    tmp = Path(tempfile.mkdtemp())
    try:
        store = FileBlobStore(tmp / "blobs")
        wrong = "a" * 64
        actual = sha256_hex(data)
        if wrong == actual:
            return
        with pytest.raises(BlobHashMismatchError):
            store.put(wrong, data)
        root = tmp / "blobs"
        assert not list(root.rglob("*.bin")) if root.exists() else True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

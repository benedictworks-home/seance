"""Tests for diff engine (SA-02) and certificate (SA-04)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st

from seance.core.certificate import Certificate, CertificateError, build_certificate, verify_certificate
from seance.core.diff import compute_diff
from seance.core.domain import CaptureRecord
from seance.core.hasher import sha256_hex


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ok_record(
    body: bytes = b"hello",
    sha: str | None = None,
    truncated: bool = False,
    status: str = "ok",
) -> CaptureRecord:
    h = sha or sha256_hex(body)
    return CaptureRecord(
        id=uuid.uuid4(),
        source_id=uuid.uuid4(),
        requested_url="https://example.com",
        final_url="https://example.com",
        captured_at=datetime.now(tz=timezone.utc),
        adapter="live_http",
        status_code=200,
        status=status,
        error_reason=None,
        content_type="text/html",
        raw_sha256=h,
        normalized_sha256=h,
        normalizer_version="1.0",
        normalization_fallback=False,
        truncated=truncated,
        storage_path=f"{h[:2]}/{h}.bin",
        archived_at=None,
    )


class FakeBlobStore:
    def __init__(self, blobs: dict[str, bytes] | None = None):
        self._blobs = blobs or {}

    def get(self, sha256: str) -> bytes:
        from seance.core.exceptions import BlobNotFoundError
        if sha256 not in self._blobs:
            raise BlobNotFoundError(sha256)
        return self._blobs[sha256]

    def exists(self, sha256: str) -> bool:
        return sha256 in self._blobs

    def put(self, sha256: str, data: bytes) -> str:
        self._blobs[sha256] = data
        return f"{sha256[:2]}/{sha256}.bin"


# ---------------------------------------------------------------------------
# Diff engine
# ---------------------------------------------------------------------------

def test_diff_same_hash_unchanged():
    h = sha256_hex(b"same")
    result = compute_diff(h, b"same", "text/html", h, b"same", "text/html")
    assert result["kind"] == "unchanged"


def test_diff_text_html():
    from_body = b"line one\nline two\n"
    to_body = b"line one\nline three\n"
    h1 = sha256_hex(from_body)
    h2 = sha256_hex(to_body)
    result = compute_diff(h1, from_body, "text/html", h2, to_body, "text/html")
    assert result["kind"] == "text"
    assert result["added_lines"] >= 1
    assert result["removed_lines"] >= 1
    assert "unified_diff" in result


def test_diff_json_changed_key():
    a = json.dumps({"x": 1, "y": 2}).encode()
    b = json.dumps({"x": 1, "y": 99}).encode()
    h1, h2 = sha256_hex(a), sha256_hex(b)
    result = compute_diff(h1, a, "application/json", h2, b, "application/json")
    assert result["kind"] == "json"
    changes = result["changes"]
    assert any(c["path"] == "y" for c in changes)


def test_diff_json_added_key():
    a = json.dumps({"x": 1}).encode()
    b = json.dumps({"x": 1, "z": 3}).encode()
    h1, h2 = sha256_hex(a), sha256_hex(b)
    result = compute_diff(h1, a, "application/json", h2, b, "application/json")
    assert any(c.get("op") == "added" for c in result["changes"])


# Property: diff(a, a) is always "unchanged"
@given(st.binary(min_size=1))
def test_diff_same_always_unchanged(data: bytes):
    h = sha256_hex(data)
    result = compute_diff(h, data, "text/html", h, data, "text/html")
    assert result["kind"] == "unchanged"


# ---------------------------------------------------------------------------
# Certificate
# ---------------------------------------------------------------------------

def test_certificate_builds_for_ok_capture():
    body = b"<html>hello</html>"
    record = _ok_record(body)
    cert = build_certificate(record)
    assert len(cert.certificate_id) == 64
    assert cert.normalized_sha256 == record.normalized_sha256
    assert cert.capture_id == str(record.id)


def test_certificate_refused_for_non_ok():
    record = _ok_record(status="http_error")
    with pytest.raises(CertificateError):
        build_certificate(record)


def test_certificate_refused_for_truncated():
    record = _ok_record(truncated=True)
    with pytest.raises(CertificateError):
        build_certificate(record)


def test_certificate_id_is_deterministic():
    body = b"deterministic content"
    record = _ok_record(body)
    cert1 = build_certificate(record)
    cert2 = build_certificate(record)
    assert cert1.certificate_id == cert2.certificate_id


def test_verify_passes_for_untouched_blob():
    body = b"good content"
    h = sha256_hex(body)
    record = _ok_record(body, sha=h)
    store = FakeBlobStore({h: body})
    assert verify_certificate(record, store) is True


def test_verify_fails_after_blob_altered():
    body = b"original"
    h = sha256_hex(body)
    record = _ok_record(body, sha=h)
    # Store a different blob under the same hash key (tampered)
    store = FakeBlobStore({h: b"tampered"})
    assert verify_certificate(record, store) is False


def test_verify_fails_when_blob_missing():
    body = b"missing"
    h = sha256_hex(body)
    record = _ok_record(body, sha=h)
    store = FakeBlobStore({})  # empty
    assert verify_certificate(record, store) is False

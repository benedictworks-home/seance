"""Tests for CaptureService (TASK-09). Property P3 and error paths."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from seance.adapters.denylist_loader import load_denylist
from seance.core.capture_service import CaptureService, _map_status
from seance.core.domain import CaptureRecord, RawCapture, Source
from seance.core.hasher import sha256_hex
from seance.core.normalizer import Denylist, Normalizer


# ---------------------------------------------------------------------------
# In-memory fakes
# ---------------------------------------------------------------------------

class FakeBlobStore:
    def __init__(self):
        self._store: dict[str, bytes] = {}

    def put(self, sha256: str, data: bytes) -> str:
        self._store[sha256] = data
        return f"{sha256[:2]}/{sha256}.bin"

    def exists(self, sha256: str) -> bool:
        return sha256 in self._store

    def get(self, sha256: str) -> bytes:
        return self._store[sha256]


class FakeCaptureRepo:
    def __init__(self, raise_on_insert: bool = False, raise_on_error_insert: bool = False):
        self.records: list[CaptureRecord] = []
        self._raise_on_insert = raise_on_insert
        self._raise_on_error_insert = raise_on_error_insert

    def insert(self, capture: CaptureRecord) -> None:
        if self._raise_on_insert:
            raise RuntimeError("DB insert failed")
        self.records.append(capture)

    def insert_in_new_transaction(self, capture: CaptureRecord) -> None:
        if self._raise_on_error_insert:
            raise RuntimeError("Error insert also failed")
        self.records.append(capture)


class FakeFetcher:
    def __init__(self, response: RawCapture | None = None, raises: Exception | None = None):
        self._response = response
        self._raises = raises

    def fetch(self, source: Source) -> RawCapture:
        if self._raises:
            raise self._raises
        return self._response


def _source() -> Source:
    return Source(id=uuid.uuid4(), url="https://example.com")


def _ok_raw(source: Source, body: bytes = b"<html>hello</html>") -> RawCapture:
    return RawCapture(
        source_id=source.id,
        requested_url=source.url,
        final_url=source.url,
        fetched_at=datetime.now(tz=timezone.utc),
        status_code=200,
        adapter="live_http",
        raw_body=body,
        content_type="text/html",
        charset=None,
        truncated=False,
        error_reason=None,
    )


def _error_raw(source: Source, status_code: int, reason: str) -> RawCapture:
    return RawCapture(
        source_id=source.id,
        requested_url=source.url,
        final_url=source.url,
        fetched_at=datetime.now(tz=timezone.utc),
        status_code=status_code,
        adapter="live_http",
        raw_body=b"",
        content_type=None,
        charset=None,
        truncated=False,
        error_reason=reason,
    )


def _make_service(fetcher=None, store=None, repo=None, normalizer=None):
    if normalizer is None:
        normalizer = Normalizer(Denylist(version="test", patterns=[]))
    if store is None:
        store = FakeBlobStore()
    if repo is None:
        repo = FakeCaptureRepo()
    if fetcher is None:
        s = _source()
        fetcher = FakeFetcher(_ok_raw(s))
    return CaptureService(fetcher, store, repo, normalizer), store, repo


# ---------------------------------------------------------------------------
# _map_status unit tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("status_code,reason,expected", [
    (200, None, "ok"),
    (201, None, "ok"),
    (404, None, "http_error"),
    (500, None, "http_error"),
    (0, "timeout", "fetch_error"),
    (0, "network_error", "fetch_error"),
    (0, "redirect_limit", "fetch_error"),
    (0, "invalid_url", "fetch_error"),
    (0, "robots_forbidden", "robots_forbidden"),
    (0, "robots_unavailable", "robots_unavailable"),
    (0, "ssrf_blocked", "ssrf_blocked"),
    (0, None, "fetch_error"),
])
def test_map_status(status_code, reason, expected):
    source = _source()
    raw = _error_raw(source, status_code, reason) if status_code != 200 else _ok_raw(source)
    assert _map_status(raw) == expected


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

def test_happy_path_ok_record():
    source = _source()
    raw = _ok_raw(source)
    fetcher = FakeFetcher(raw)
    store = FakeBlobStore()
    repo = FakeCaptureRepo()
    normalizer = Normalizer(Denylist(version="test", patterns=[]))
    service = CaptureService(fetcher, store, repo, normalizer)

    record = service.capture(source)

    assert record.status == "ok"
    assert record.status_code == 200
    assert record.normalized_sha256 is not None
    assert record.storage_path is not None
    assert len(repo.records) == 1


# ---------------------------------------------------------------------------
# P3: idempotent blob store (two captures → two DB rows, one blob)
# ---------------------------------------------------------------------------

def test_p3_two_captures_same_content():
    source = _source()
    body = b"<html>same content</html>"
    fetcher = FakeFetcher(response=None)  # will be replaced per call
    store = FakeBlobStore()
    repo = FakeCaptureRepo()
    normalizer = Normalizer(Denylist(version="test", patterns=[]))
    service = CaptureService(fetcher, store, repo, normalizer)

    fetcher._response = _ok_raw(source, body)
    service.capture(source)
    blob_count_1 = len(store._store)

    fetcher._response = _ok_raw(source, body)
    service.capture(source)
    blob_count_2 = len(store._store)

    # Two rows in DB
    assert len(repo.records) == 2
    # No new blobs on second capture (idempotent store)
    assert blob_count_1 == blob_count_2


@given(st.binary(min_size=1, max_size=1000))
def test_p3_property_idempotent_blob(body: bytes):
    source = _source()
    store = FakeBlobStore()
    repo = FakeCaptureRepo()
    normalizer = Normalizer(Denylist(version="test", patterns=[]))
    fetcher = FakeFetcher()

    service = CaptureService(fetcher, store, repo, normalizer)
    fetcher._response = _ok_raw(source, body)
    service.capture(source)
    blob_count_after_1 = len(store._store)

    fetcher._response = _ok_raw(source, body)
    service.capture(source)
    blob_count_after_2 = len(store._store)

    # Two rows in the repo
    assert len(repo.records) == 2
    # Same blob count (no new blobs added for identical content)
    assert blob_count_after_1 == blob_count_after_2


# ---------------------------------------------------------------------------
# Non-ok fetch results
# ---------------------------------------------------------------------------

def test_404_error_record():
    source = _source()
    raw = _error_raw(source, 404, None)
    service, store, repo = _make_service(fetcher=FakeFetcher(raw))
    record = service.capture(source)
    assert record.status == "http_error"
    assert record.status_code == 404
    assert len(store._store) == 0  # no blob
    assert len(repo.records) == 1


def test_timeout_error_record():
    source = _source()
    raw = _error_raw(source, 0, "timeout")
    service, store, repo = _make_service(fetcher=FakeFetcher(raw))
    record = service.capture(source)
    assert record.status == "fetch_error"
    assert record.error_reason == "timeout"


def test_robots_forbidden_record():
    source = _source()
    raw = _error_raw(source, 0, "robots_forbidden")
    service, store, repo = _make_service(fetcher=FakeFetcher(raw))
    record = service.capture(source)
    assert record.status == "robots_forbidden"


# ---------------------------------------------------------------------------
# Blob write failure
# ---------------------------------------------------------------------------

class FailingBlobStore(FakeBlobStore):
    def put(self, sha256: str, data: bytes) -> str:
        raise IOError("disk full")


def test_blob_write_failure_produces_internal_error():
    source = _source()
    raw = _ok_raw(source)
    fetcher = FakeFetcher(raw)
    store = FailingBlobStore()
    repo = FakeCaptureRepo()
    normalizer = Normalizer(Denylist(version="test", patterns=[]))
    service = CaptureService(fetcher, store, repo, normalizer)

    record = service.capture(source)

    assert record.status == "internal_error"
    # status_code from raw (200) preserved
    assert record.status_code == 200
    assert len(repo.records) == 1
    assert repo.records[0].status == "internal_error"


# ---------------------------------------------------------------------------
# repo.insert failure (step 9)
# ---------------------------------------------------------------------------

def test_repo_insert_failure_records_internal_error():
    source = _source()
    raw = _ok_raw(source)
    fetcher = FakeFetcher(raw)
    store = FakeBlobStore()
    repo = FakeCaptureRepo(raise_on_insert=True)
    normalizer = Normalizer(Denylist(version="test", patterns=[]))
    service = CaptureService(fetcher, store, repo, normalizer)

    record = service.capture(source)

    assert record.status == "internal_error"
    # The error row should be in repo (via insert_in_new_transaction)
    assert len(repo.records) == 1
    assert repo.records[0].status == "internal_error"


# ---------------------------------------------------------------------------
# Unhandled exception during fetch
# ---------------------------------------------------------------------------

def test_unhandled_fetch_exception_produces_fallback_record():
    source = _source()
    fetcher = FakeFetcher(raises=RuntimeError("unexpected crash"))
    store = FakeBlobStore()
    repo = FakeCaptureRepo()
    normalizer = Normalizer(Denylist(version="test", patterns=[]))
    service = CaptureService(fetcher, store, repo, normalizer)

    record = service.capture(source)

    assert record.status == "internal_error"
    assert record.adapter == "unknown"
    assert record.status_code == 0
    assert len(repo.records) == 1


# ---------------------------------------------------------------------------
# Error-row insert failure (insert_in_new_transaction raises)
# ---------------------------------------------------------------------------

def test_error_row_insert_failure_reraises_original():
    source = _source()
    raw = _error_raw(source, 404, None)
    fetcher = FakeFetcher(raw)
    store = FakeBlobStore()
    repo = FakeCaptureRepo(raise_on_error_insert=True)
    normalizer = Normalizer(Denylist(version="test", patterns=[]))
    service = CaptureService(fetcher, store, repo, normalizer)

    # capture() re-raises when insert_in_new_transaction fails
    # It should raise (the original insert error or similar)
    with pytest.raises(RuntimeError):
        service.capture(source)

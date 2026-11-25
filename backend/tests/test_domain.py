"""Tests for domain objects (TASK-02) and ports (TASK-03)."""

from __future__ import annotations

import dataclasses
import uuid
from datetime import datetime, timezone
from uuid import UUID

import pytest

from seance.core.domain import CaptureRecord, NormalizerResult, RawCapture, Source
from seance.core.ports import BlobStore, CaptureRepository, FetchPort, SourceRepository


# ---------------------------------------------------------------------------
# TASK-02: Domain objects
# ---------------------------------------------------------------------------

def _make_source() -> Source:
    return Source(id=uuid.uuid4(), url="https://example.com", label="test", watch_schedule=None)


def _make_raw_capture(source: Source) -> RawCapture:
    return RawCapture(
        source_id=source.id,
        requested_url=source.url,
        final_url=source.url,
        fetched_at=datetime.now(tz=timezone.utc),
        status_code=200,
        adapter="live_http",
        raw_body=b"<html></html>",
        content_type="text/html",
        charset="utf-8",
        truncated=False,
        error_reason=None,
    )


def test_source_is_frozen():
    s = _make_source()
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.url = "https://other.com"  # type: ignore[misc]


def test_raw_capture_is_frozen():
    s = _make_source()
    r = _make_raw_capture(s)
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.status_code = 404  # type: ignore[misc]


def test_normalizer_result_is_frozen():
    nr = NormalizerResult(
        normalized_body=b"body",
        normalizer_version="1.0+denylist-1.0",
        normalization_fallback=False,
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        nr.normalizer_version = "2.0"  # type: ignore[misc]


def test_capture_record_is_frozen():
    s = _make_source()
    cr = CaptureRecord(
        id=None,
        source_id=s.id,
        requested_url=s.url,
        final_url=s.url,
        captured_at=datetime.now(tz=timezone.utc),
        adapter="live_http",
        status_code=200,
        status="ok",
        error_reason=None,
        content_type="text/html",
        raw_sha256="a" * 64,
        normalized_sha256="b" * 64,
        normalizer_version="1.0",
        normalization_fallback=False,
        truncated=False,
        storage_path="ab/ab1234.bin",
        archived_at=None,
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        cr.status = "error"  # type: ignore[misc]


def test_domain_objects_construct():
    s = _make_source()
    r = _make_raw_capture(s)
    assert r.source_id == s.id
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# TASK-03: Protocols satisfied by in-memory fakes
# ---------------------------------------------------------------------------

class FakeFetcher:
    def fetch(self, source: Source) -> RawCapture:
        return RawCapture(
            source_id=source.id,
            requested_url=source.url,
            final_url=source.url,
            fetched_at=datetime.now(tz=timezone.utc),
            status_code=200,
            adapter="fake",
            raw_body=b"hello",
            content_type="text/html",
            charset=None,
            truncated=False,
            error_reason=None,
        )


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
    def __init__(self):
        self.records: list[CaptureRecord] = []

    def insert(self, capture: CaptureRecord) -> None:
        self.records.append(capture)

    def insert_in_new_transaction(self, capture: CaptureRecord) -> None:
        self.records.append(capture)


class FakeSourceRepo:
    def __init__(self):
        self._sources: dict[str, Source] = {}

    def get_or_create_by_url(self, url: str) -> Source:
        if url not in self._sources:
            self._sources[url] = Source(id=uuid.uuid4(), url=url)
        return self._sources[url]

    def get(self, source_id: UUID) -> Source:
        for s in self._sources.values():
            if s.id == source_id:
                return s
        from seance.core.exceptions import SourceNotFoundError
        raise SourceNotFoundError(source_id)


def test_fake_fetcher_satisfies_protocol():
    assert isinstance(FakeFetcher(), FetchPort)


def test_fake_blob_store_satisfies_protocol():
    assert isinstance(FakeBlobStore(), BlobStore)


def test_fake_capture_repo_satisfies_protocol():
    assert isinstance(FakeCaptureRepo(), CaptureRepository)


def test_fake_source_repo_satisfies_protocol():
    assert isinstance(FakeSourceRepo(), SourceRepository)

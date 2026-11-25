"""
CaptureService — orchestrates the full capture pipeline.

Design §4: REQ-17 flow with uniform error handling.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from seance.core.domain import CaptureRecord, RawCapture, Source
from seance.core.hasher import sha256_hex
from seance.core.normalizer import Normalizer
from seance.core.ports import BlobStore, CaptureRepository, FetchPort

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Status mapping (REQ-14)
# ---------------------------------------------------------------------------

def _map_status(raw: RawCapture) -> str:
    """Map (status_code, error_reason) → status string."""
    # Explicit error reasons first
    reason = raw.error_reason
    if reason in ("timeout", "network_error", "redirect_limit", "invalid_url"):
        return "fetch_error"
    if reason == "robots_forbidden":
        return "robots_forbidden"
    if reason == "robots_unavailable":
        return "robots_unavailable"
    if reason == "ssrf_blocked":
        return "ssrf_blocked"
    # HTTP status code
    code = raw.status_code
    if code == 0:
        return "fetch_error"
    if 200 <= code < 300:
        return "ok"
    return "http_error"


# ---------------------------------------------------------------------------
# Record builders
# ---------------------------------------------------------------------------

def _build_error_record(
    source: Source,
    raw: RawCapture,
    status: str,
) -> CaptureRecord:
    return CaptureRecord(
        id=None,
        source_id=source.id,
        requested_url=raw.requested_url,
        final_url=raw.final_url,
        captured_at=raw.fetched_at,
        adapter=raw.adapter,
        status_code=raw.status_code,
        status=status,
        error_reason=raw.error_reason,
        content_type=raw.content_type,
        raw_sha256=None,
        normalized_sha256=None,
        normalizer_version=None,
        normalization_fallback=False,
        truncated=raw.truncated,
        storage_path=None,
        archived_at=raw.archived_at if hasattr(raw, "archived_at") else None,
    )


def _build_ok_record(
    source: Source,
    raw: RawCapture,
    result,
    raw_sha256: str,
    norm_sha256: str,
    norm_key: str,
) -> CaptureRecord:
    return CaptureRecord(
        id=None,
        source_id=source.id,
        requested_url=raw.requested_url,
        final_url=raw.final_url,
        captured_at=raw.fetched_at,
        adapter=raw.adapter,
        status_code=raw.status_code,
        status="ok",
        error_reason=None,
        content_type=raw.content_type,
        raw_sha256=raw_sha256,
        normalized_sha256=norm_sha256,
        normalizer_version=result.normalizer_version,
        normalization_fallback=result.normalization_fallback,
        truncated=raw.truncated,
        storage_path=norm_key,
        archived_at=raw.archived_at if hasattr(raw, "archived_at") else None,
    )


def _build_internal_error_record_from_raw(
    source: Source,
    raw: RawCapture,
    exc: Exception,
) -> CaptureRecord:
    return CaptureRecord(
        id=None,
        source_id=source.id,
        requested_url=raw.requested_url,
        final_url=raw.final_url,
        captured_at=raw.fetched_at,
        adapter=raw.adapter,
        status_code=raw.status_code,
        status="internal_error",
        error_reason=f"{type(exc).__name__}: {exc}",
        content_type=raw.content_type,
        raw_sha256=None,
        normalized_sha256=None,
        normalizer_version=None,
        normalization_fallback=False,
        truncated=raw.truncated,
        storage_path=None,
        archived_at=raw.archived_at if hasattr(raw, "archived_at") else None,
    )


def _build_internal_error_record_no_raw(
    source: Source,
    exc: Exception,
) -> CaptureRecord:
    return CaptureRecord(
        id=None,
        source_id=source.id,
        requested_url=source.url,
        final_url=source.url,
        captured_at=datetime.now(tz=timezone.utc),
        adapter="unknown",
        status_code=0,
        status="internal_error",
        error_reason=f"{type(exc).__name__}: {exc}",
        content_type=None,
        raw_sha256=None,
        normalized_sha256=None,
        normalizer_version=None,
        normalization_fallback=False,
        truncated=False,
        storage_path=None,
        archived_at=None,
    )


# ---------------------------------------------------------------------------
# CaptureService
# ---------------------------------------------------------------------------

class CaptureService:
    def __init__(
        self,
        fetcher: FetchPort,
        store: BlobStore,
        repo: CaptureRepository,
        normalizer: Normalizer,
    ) -> None:
        self._fetcher = fetcher
        self._store = store
        self._repo = repo
        self._normalizer = normalizer

    def capture(self, source: Source) -> CaptureRecord:
        """Always returns a CaptureRecord. Raises only if error-row insert fails."""
        raw: RawCapture | None = None
        error_recorded = False

        try:
            # Step 1: fetch (never raises by contract)
            raw = self._fetcher.fetch(source)

            # Step 2: derive status
            status = _map_status(raw)

            # Step 3: non-ok fetch → record and return
            if status != "ok":
                record = _build_error_record(source, raw, status)
                error_recorded = True
                return self._record_error(source, record)

            # Steps 4–6: hash
            raw_sha256 = sha256_hex(raw.raw_body)
            result = self._normalizer.normalize(raw)  # never raises
            norm_sha256 = sha256_hex(result.normalized_body)

            # Steps 7–8: blob writes
            _raw_key = self._store.put(raw_sha256, raw.raw_body)
            norm_key = self._store.put(norm_sha256, result.normalized_body)

            # Step 9: insert ok row
            record = _build_ok_record(source, raw, result, raw_sha256, norm_sha256, norm_key)
            self._repo.insert(record)
            return record

        except Exception as exc:
            if error_recorded:
                # _record_error already ran and raised; propagate
                raise
            if raw is not None:
                record = _build_internal_error_record_from_raw(source, raw, exc)
            else:
                record = _build_internal_error_record_no_raw(source, exc)
            return self._record_error(source, record, exc)

    def _record_error(
        self,
        source: Source,
        record: CaptureRecord,
        exc: Exception | None = None,
    ) -> CaptureRecord:
        """Log error and insert via insert_in_new_transaction."""
        if exc is not None:
            logger.critical(
                "CaptureService internal error: source_id=%s url=%s status=%s "
                "error_reason=%r exc_type=%s exc=%s",
                source.id, source.url, record.status,
                record.error_reason, type(exc).__name__, exc,
            )
        else:
            logger.error(
                "CaptureService error: source_id=%s url=%s status=%s error_reason=%r",
                source.id, source.url, record.status, record.error_reason,
            )
        try:
            self._repo.insert_in_new_transaction(record)
        except Exception as insert_exc:
            logger.critical(
                "CRITICAL: failed to record error row: source_id=%s url=%s "
                "original_error=%r insert_error=%r",
                source.id, source.url, exc or record.error_reason, insert_exc,
            )
            raise (exc if exc is not None else insert_exc) from insert_exc
        return record

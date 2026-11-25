"""Pydantic response/request schemas for the Séance API."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class SourceCreate(BaseModel):
    url: str
    label: str | None = None


class SourceResponse(BaseModel):
    id: UUID
    url: str
    label: str | None
    created_at: datetime | None = None
    watch_schedule: str | None = None

    model_config = {"from_attributes": True}


class CaptureResponse(BaseModel):
    id: UUID | None
    source_id: UUID
    requested_url: str
    final_url: str
    captured_at: datetime
    adapter: str
    status_code: int
    status: str
    error_reason: str | None
    content_type: str | None
    raw_sha256: str | None
    normalized_sha256: str | None
    normalizer_version: str | None
    normalization_fallback: bool
    truncated: bool
    storage_path: str | None
    archived_at: datetime | None
    is_ghost: bool = False

    model_config = {"from_attributes": True}

    @classmethod
    def from_record(cls, record) -> "CaptureResponse":
        return cls(
            id=record.id,
            source_id=record.source_id,
            requested_url=record.requested_url,
            final_url=record.final_url,
            captured_at=record.captured_at,
            adapter=record.adapter,
            status_code=record.status_code,
            status=record.status,
            error_reason=record.error_reason,
            content_type=record.content_type,
            raw_sha256=record.raw_sha256,
            normalized_sha256=record.normalized_sha256,
            normalizer_version=record.normalizer_version,
            normalization_fallback=record.normalization_fallback,
            truncated=record.truncated,
            storage_path=record.storage_path,
            archived_at=record.archived_at,
            is_ghost=(record.adapter == "wayback"),
        )


class DiffResponse(BaseModel):
    from_capture_id: UUID
    to_capture_id: UUID
    diff: dict[str, Any]


class CertificateResponse(BaseModel):
    certificate_id: str
    source_url: str
    capture_id: str
    captured_at: str
    raw_sha256: str
    normalized_sha256: str
    previous_normalized_sha256: str | None
    adapter: str
    normalization_fallback: bool
    archived_at: str | None


class VerifyResponse(BaseModel):
    capture_id: UUID
    verified: bool
    message: str


class HealthResponse(BaseModel):
    status: str = "ok"

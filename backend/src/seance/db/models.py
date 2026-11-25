"""SQLAlchemy ORM models for Séance."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from seance.core.domain import CaptureRecord, Source


class Base(DeclarativeBase):
    pass


class SourceORM(Base):
    __tablename__ = "source"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    url: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    label: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(tz=timezone.utc),
    )
    watch_schedule: Mapped[str | None] = mapped_column(Text, nullable=True)

    def to_domain(self) -> Source:
        return Source(
            id=self.id,
            url=self.url,
            label=self.label,
            watch_schedule=self.watch_schedule,
        )

    @classmethod
    def from_domain(cls, source: Source) -> "SourceORM":
        return cls(
            id=source.id,
            url=source.url,
            label=source.label,
            watch_schedule=source.watch_schedule,
        )


class CaptureORM(Base):
    __tablename__ = "capture"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    source_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("source.id", ondelete="RESTRICT"),
        nullable=False,
    )
    requested_url: Mapped[str] = mapped_column(Text, nullable=False)
    final_url: Mapped[str] = mapped_column(Text, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    adapter: Mapped[str] = mapped_column(String(64), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    normalized_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    normalizer_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalization_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    truncated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    storage_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def to_domain(self) -> CaptureRecord:
        return CaptureRecord(
            id=self.id,
            source_id=self.source_id,
            requested_url=self.requested_url,
            final_url=self.final_url,
            captured_at=self.captured_at,
            adapter=self.adapter,
            status_code=self.status_code,
            status=self.status,
            error_reason=self.error_reason,
            content_type=self.content_type,
            raw_sha256=self.raw_sha256,
            normalized_sha256=self.normalized_sha256,
            normalizer_version=self.normalizer_version,
            normalization_fallback=self.normalization_fallback,
            truncated=self.truncated,
            storage_path=self.storage_path,
            archived_at=self.archived_at,
        )

    @classmethod
    def from_record(cls, record: CaptureRecord) -> "CaptureORM":
        obj = cls(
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
        )
        if record.id is not None:
            obj.id = record.id
        return obj

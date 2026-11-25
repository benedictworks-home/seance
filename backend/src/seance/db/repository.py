"""SQLAlchemy repository implementations for Séance."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from seance.core.domain import CaptureRecord, Source
from seance.core.exceptions import SourceNotFoundError
from seance.db.models import CaptureORM, SourceORM


class SqlCaptureRepository:
    """Implements CaptureRepository using synchronous SQLAlchemy."""

    def __init__(self, session_factory: sessionmaker) -> None:
        self._session_factory = session_factory

    def insert(self, capture: CaptureRecord) -> None:
        """Open a fresh session, insert, commit, close."""
        with self._session_factory() as session:
            session.add(CaptureORM.from_record(capture))
            session.commit()

    def insert_in_new_transaction(self, capture: CaptureRecord) -> None:
        """Identical behaviour: always opens its own session."""
        with self._session_factory() as session:
            session.add(CaptureORM.from_record(capture))
            session.commit()


class SqlSourceRepository:
    """Implements SourceRepository using synchronous SQLAlchemy."""

    def __init__(self, session_factory: sessionmaker) -> None:
        self._session_factory = session_factory

    def get_or_create_by_url(self, url: str) -> Source:
        with self._session_factory() as session:
            obj = session.execute(
                select(SourceORM).where(SourceORM.url == url)
            ).scalar_one_or_none()
            if obj is None:
                obj = SourceORM(url=url)
                session.add(obj)
                session.commit()
                session.refresh(obj)
            return obj.to_domain()

    def get(self, source_id: UUID) -> Source:
        with self._session_factory() as session:
            obj = session.get(SourceORM, source_id)
            if obj is None:
                raise SourceNotFoundError(source_id)
            return obj.to_domain()

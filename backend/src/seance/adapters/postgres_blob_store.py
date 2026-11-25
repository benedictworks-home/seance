"""
PostgresBlobStore — content-addressed blob store backed by a Postgres bytea table.

Same hash verification and key semantics as FileBlobStore.
Selected by SEANCE_BLOB_STORE_BACKEND=postgres.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import Column, LargeBinary, String, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from seance.core.exceptions import BlobHashMismatchError, BlobNotFoundError


class _BlobBase(DeclarativeBase):
    pass


class BlobORM(_BlobBase):
    __tablename__ = "blob"

    sha256 = Column(String(64), primary_key=True)
    data = Column(LargeBinary, nullable=False)


class PostgresBlobStore:
    """Implements the BlobStore protocol using a Postgres bytea table."""

    def __init__(self, session_factory: sessionmaker) -> None:
        self._session_factory = session_factory

    def put(self, sha256: str, data: bytes) -> str:
        actual = hashlib.sha256(data).hexdigest()
        if actual != sha256:
            raise BlobHashMismatchError(expected=sha256, actual=actual)

        rel_key = f"{sha256[:2]}/{sha256}.bin"

        with self._session_factory() as session:
            existing = session.get(BlobORM, sha256)
            if existing is not None:
                return rel_key
            session.add(BlobORM(sha256=sha256, data=data))
            session.commit()

        return rel_key

    def exists(self, sha256: str) -> bool:
        with self._session_factory() as session:
            return session.get(BlobORM, sha256) is not None

    def get(self, sha256: str) -> bytes:
        with self._session_factory() as session:
            obj = session.get(BlobORM, sha256)
            if obj is None:
                raise BlobNotFoundError(sha256)
            return obj.data

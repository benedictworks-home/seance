"""
Séance FastAPI application.

Endpoints:
  GET  /health
  POST /sources
  POST /sources/{id}/capture
  GET  /sources
  GET  /sources/{id}/captures
  GET  /captures/{id}/diff?against={id}
  GET  /captures/{id}/content
  GET  /captures/{id}/certificate
  GET  /certificates/verify?capture_id=
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from seance.api.schemas import (
    CaptureResponse,
    CertificateResponse,
    DiffResponse,
    HealthResponse,
    SourceCreate,
    SourceResponse,
    VerifyResponse,
)
from seance.core.capture_service import CaptureService
from seance.core.certificate import CertificateError, build_certificate, verify_certificate
from seance.core.diff import compute_diff
from seance.core.exceptions import SourceNotFoundError
from seance.db.models import CaptureORM, SourceORM
from seance.settings import Settings


# ---------------------------------------------------------------------------
# Dependency injection
# ---------------------------------------------------------------------------

@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_session_factory(settings: Settings = Depends(get_settings)):
    engine = create_engine(settings.database_url)
    return sessionmaker(engine)


def get_blob_store(settings: Settings = Depends(get_settings)):
    if settings.blob_store_backend == "postgres":
        from seance.adapters.postgres_blob_store import PostgresBlobStore
        engine = create_engine(settings.database_url)
        sf = sessionmaker(engine)
        return PostgresBlobStore(sf)
    else:
        from seance.adapters.file_blob_store import FileBlobStore
        return FileBlobStore(settings.blob_store_root)


def get_capture_service(
    settings: Settings = Depends(get_settings),
    session_factory=Depends(get_session_factory),
    blob_store=Depends(get_blob_store),
):
    from seance.adapters.denylist_loader import load_denylist
    from seance.adapters.rate_limiter import RateLimiter
    from seance.adapters.http_adapter import LiveHttpAdapter
    from seance.db.repository import SqlCaptureRepository
    from seance.core.normalizer import Normalizer

    denylist = load_denylist(settings.denylist_path)
    normalizer = Normalizer(denylist)
    rate_lim = RateLimiter(settings.rate_limit_seconds)
    http_adapter = LiveHttpAdapter(settings, rate_lim)
    repo = SqlCaptureRepository(session_factory)
    return CaptureService(http_adapter, blob_store, repo, normalizer)


def get_wayback_adapter(settings: Settings = Depends(get_settings)):
    from seance.adapters.wayback_adapter import WaybackArchiveAdapter
    return WaybackArchiveAdapter(settings)


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

def create_app() -> FastAPI:
    settings = Settings()
    app = FastAPI(title="Séance", version="0.1.0")

    # CORS
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    if origins == ["*"]:
        origins = ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    return app


app = create_app()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_capture_or_404(capture_id: UUID, session_factory) -> CaptureORM:
    with session_factory() as session:
        obj = session.get(CaptureORM, capture_id)
    if obj is None:
        raise HTTPException(status_code=404, detail=f"Capture {capture_id} not found")
    return obj


def _get_all_captures_for_source(source_id: UUID, session_factory) -> list[CaptureORM]:
    with session_factory() as session:
        rows = session.execute(
            select(CaptureORM)
            .where(CaptureORM.source_id == source_id)
            .order_by(CaptureORM.captured_at.desc())
        ).scalars().all()
    return list(rows)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse()


@app.post("/sources", response_model=SourceResponse, status_code=201)
def create_source(
    body: SourceCreate,
    settings: Settings = Depends(get_settings),
    session_factory=Depends(get_session_factory),
):
    from seance.db.repository import SqlSourceRepository
    source_repo = SqlSourceRepository(session_factory)
    source = source_repo.get_or_create_by_url(body.url)
    # Update label if provided and source was just created
    if body.label:
        with session_factory() as session:
            obj = session.execute(
                select(SourceORM).where(SourceORM.id == source.id)
            ).scalar_one_or_none()
            if obj and obj.label is None:
                obj.label = body.label
                session.commit()
    return SourceResponse(
        id=source.id,
        url=source.url,
        label=body.label or source.label,
        watch_schedule=source.watch_schedule,
    )


@app.get("/sources", response_model=list[SourceResponse])
def list_sources(session_factory=Depends(get_session_factory)):
    with session_factory() as session:
        rows = session.execute(select(SourceORM).order_by(SourceORM.url)).scalars().all()
    return [SourceResponse(id=r.id, url=r.url, label=r.label, watch_schedule=r.watch_schedule)
            for r in rows]


@app.get("/sources/{source_id}/captures", response_model=list[CaptureResponse])
def list_captures(source_id: UUID, session_factory=Depends(get_session_factory)):
    rows = _get_all_captures_for_source(source_id, session_factory)
    return [CaptureResponse.from_record(r.to_domain()) for r in rows]


@app.post("/sources/{source_id}/capture", response_model=CaptureResponse, status_code=201)
def trigger_capture(
    source_id: UUID,
    settings: Settings = Depends(get_settings),
    session_factory=Depends(get_session_factory),
    capture_service: CaptureService = Depends(get_capture_service),
    wayback=Depends(get_wayback_adapter),
):
    from seance.db.repository import SqlSourceRepository
    from seance.core.normalizer import Normalizer
    from seance.adapters.denylist_loader import load_denylist
    from seance.db.repository import SqlCaptureRepository
    from seance.core.capture_service import _map_status

    source_repo = SqlSourceRepository(session_factory)
    try:
        source = source_repo.get(source_id)
    except SourceNotFoundError:
        raise HTTPException(status_code=404, detail="Source not found")

    record = capture_service.capture(source)

    # Wayback fallback
    if settings.wayback_fallback and record.status in ("http_error", "fetch_error"):
        denylist = load_denylist(settings.denylist_path)
        normalizer = Normalizer(denylist)
        blob_store = get_blob_store(settings)
        repo = SqlCaptureRepository(session_factory)
        from seance.core.capture_service import CaptureService as CS
        wayback_service = CS(wayback, blob_store, repo, normalizer)
        record = wayback_service.capture(source)

    return CaptureResponse.from_record(record)


@app.get("/captures/{capture_id}/diff", response_model=DiffResponse)
def get_diff(
    capture_id: UUID,
    against: UUID = Query(...),
    session_factory=Depends(get_session_factory),
    blob_store=Depends(get_blob_store),
):
    from_orm = _get_capture_or_404(capture_id, session_factory)
    to_orm = _get_capture_or_404(against, session_factory)

    from_record = from_orm.to_domain()
    to_record = to_orm.to_domain()

    if not from_record.normalized_sha256 or not to_record.normalized_sha256:
        raise HTTPException(status_code=422, detail="One or both captures have no normalized content")

    try:
        from_body = blob_store.get(from_record.normalized_sha256)
        to_body = blob_store.get(to_record.normalized_sha256)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"Blob not found: {exc}")

    diff = compute_diff(
        from_record.normalized_sha256, from_body, from_record.content_type,
        to_record.normalized_sha256, to_body, to_record.content_type,
    )
    return DiffResponse(from_capture_id=capture_id, to_capture_id=against, diff=diff)


@app.get("/captures/{capture_id}/content")
def get_content(
    capture_id: UUID,
    session_factory=Depends(get_session_factory),
    blob_store=Depends(get_blob_store),
):
    orm = _get_capture_or_404(capture_id, session_factory)
    record = orm.to_domain()
    if not record.normalized_sha256:
        raise HTTPException(status_code=422, detail="Capture has no content")
    try:
        body = blob_store.get(record.normalized_sha256)
    except Exception:
        raise HTTPException(status_code=404, detail="Blob not found")
    media_type = record.content_type or "application/octet-stream"
    return Response(content=body, media_type=media_type)


@app.get("/captures/{capture_id}/certificate", response_model=CertificateResponse)
def get_certificate(
    capture_id: UUID,
    session_factory=Depends(get_session_factory),
    blob_store=Depends(get_blob_store),
):
    orm = _get_capture_or_404(capture_id, session_factory)
    record = orm.to_domain()

    # Find previous capture for this source (for hash-chain)
    previous_sha: str | None = None
    with session_factory() as session:
        prev = session.execute(
            select(CaptureORM)
            .where(
                CaptureORM.source_id == record.source_id,
                CaptureORM.status == "ok",
                CaptureORM.captured_at < record.captured_at,
            )
            .order_by(CaptureORM.captured_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if prev:
            previous_sha = prev.normalized_sha256

    try:
        cert = build_certificate(record, previous_sha)
    except CertificateError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return CertificateResponse(
        certificate_id=cert.certificate_id,
        source_url=cert.source_url,
        capture_id=cert.capture_id,
        captured_at=cert.captured_at,
        raw_sha256=cert.raw_sha256,
        normalized_sha256=cert.normalized_sha256,
        previous_normalized_sha256=cert.previous_normalized_sha256,
        adapter=cert.adapter,
        normalization_fallback=cert.normalization_fallback,
        archived_at=cert.archived_at,
    )


@app.get("/certificates/verify", response_model=VerifyResponse)
def verify_cert(
    capture_id: UUID = Query(...),
    session_factory=Depends(get_session_factory),
    blob_store=Depends(get_blob_store),
):
    orm = _get_capture_or_404(capture_id, session_factory)
    record = orm.to_domain()
    result = verify_certificate(record, blob_store)
    return VerifyResponse(
        capture_id=capture_id,
        verified=result,
        message="Verified: blob hash matches record" if result else "Verification failed: hash mismatch or blob missing",
    )

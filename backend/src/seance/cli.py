"""
Séance CLI entry point.

Usage:
    python -m seance capture <url>
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="seance",
        description="Séance — capture and certify web sources.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    capture_parser = sub.add_parser("capture", help="Capture a URL snapshot.")
    capture_parser.add_argument("url", help="URL to capture.")

    args = parser.parse_args(argv)

    if args.command == "capture":
        _cmd_capture(args.url)


def _cmd_capture(url: str) -> None:
    """Wire dependencies and run a single capture."""
    from seance.settings import Settings
    from seance.adapters.denylist_loader import load_denylist
    from seance.adapters.file_blob_store import FileBlobStore
    from seance.adapters.rate_limiter import RateLimiter
    from seance.adapters.http_adapter import LiveHttpAdapter
    from seance.db.repository import SqlCaptureRepository, SqlSourceRepository
    from seance.core.normalizer import Normalizer
    from seance.core.capture_service import CaptureService
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    settings = Settings()

    # Run Alembic migrations if needed
    _run_migrations(settings)

    # Wire dependencies
    denylist = load_denylist(settings.denylist_path)
    normalizer = Normalizer(denylist)
    blob_store = FileBlobStore(settings.blob_store_root)
    rate_lim = RateLimiter(settings.rate_limit_seconds)
    http_adapter = LiveHttpAdapter(settings, rate_lim)

    engine = create_engine(settings.database_url)
    session_fac = sessionmaker(engine)
    repo = SqlCaptureRepository(session_fac)
    source_repo = SqlSourceRepository(session_fac)

    service = CaptureService(http_adapter, blob_store, repo, normalizer)

    # Get or create source
    source = source_repo.get_or_create_by_url(url)

    # Capture
    record = service.capture(source)

    # Print as pretty JSON
    record_dict = dataclasses.asdict(record)
    # Convert non-serializable types
    for k, v in record_dict.items():
        if hasattr(v, "isoformat"):
            record_dict[k] = v.isoformat()
        elif hasattr(v, "hex"):
            record_dict[k] = str(v)
    print(json.dumps(record_dict, indent=2, default=str))


def _run_migrations(settings) -> None:
    """Run Alembic migrations using the migrator URL."""
    import os
    from pathlib import Path as P

    alembic_cfg_path = P(__file__).parent / "db" / "alembic.ini"
    if not alembic_cfg_path.exists():
        print("[warn] alembic.ini not found; skipping migrations", file=sys.stderr)
        return

    # Set env var so the migration env.py picks it up
    os.environ["SEANCE_MIGRATOR_DATABASE_URL"] = settings.migrator_database_url
    os.environ["SEANCE_APP_DB_PASSWORD"] = settings.app_db_password

    try:
        from alembic.config import Config
        from alembic import command as alembic_cmd

        cfg = Config(str(alembic_cfg_path))
        cfg.set_main_option("script_location", str(P(__file__).parent / "db" / "migrations"))
        alembic_cmd.upgrade(cfg, "head")
    except Exception as exc:
        print(f"[warn] Migration failed: {exc}", file=sys.stderr)

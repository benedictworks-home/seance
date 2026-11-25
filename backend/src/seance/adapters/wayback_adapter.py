"""
WaybackArchiveAdapter — resurrect dead pages from the Wayback Machine.

When a live fetch fails (http_error or fetch_error), this adapter queries
the Wayback availability API for the most recent archived snapshot and
fetches it, returning a RawCapture with adapter="wayback" and archived_at set.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from seance.core.domain import RawCapture, Source

logger = logging.getLogger(__name__)

WAYBACK_AVAILABILITY_URL = "https://archive.org/wayback/available"
WAYBACK_USER_AGENT = "Seance/0.1 (+https://github.com/seance)"


def _parse_wayback_timestamp(ts: str) -> datetime | None:
    """Parse a 14-digit Wayback timestamp (YYYYMMDDHHmmss) to UTC datetime."""
    try:
        return datetime.strptime(ts, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except Exception:
        return None


class WaybackArchiveAdapter:
    """Fetches the most recent Wayback Machine snapshot for a URL.

    Implements FetchPort. Used as a fallback when LiveHttpAdapter fails.
    """

    def __init__(self, settings) -> None:
        self._settings = settings
        self._client = httpx.Client(
            follow_redirects=True,
            trust_env=False,
            timeout=httpx.Timeout(30.0),
            headers={"User-Agent": WAYBACK_USER_AGENT},
        )

    def fetch(self, source: Source) -> RawCapture:
        """Look up and fetch the closest Wayback snapshot. Never raises."""
        fetched_at = datetime.now(tz=timezone.utc)
        url = source.url

        # Query availability API
        try:
            resp = self._client.get(
                WAYBACK_AVAILABILITY_URL,
                params={"url": url},
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            logger.debug("Wayback availability check failed for %s: %r", url, exc)
            return self._error(source, fetched_at, url, "wayback_unavailable")

        snapshots = data.get("archived_snapshots", {})
        closest = snapshots.get("closest")
        if not closest or not closest.get("available"):
            return self._error(source, fetched_at, url, "wayback_not_found")

        snapshot_url = closest.get("url", "")
        timestamp = closest.get("timestamp", "")
        archived_at = _parse_wayback_timestamp(timestamp)

        # Fetch the actual snapshot
        try:
            snap_resp = self._client.get(snapshot_url)
            body = snap_resp.content[: self._settings.max_body_bytes]
            truncated = len(snap_resp.content) > self._settings.max_body_bytes

            ct_header = snap_resp.headers.get("content-type", "")
            parts = [p.strip() for p in ct_header.split(";")]
            mime = parts[0].lower() if parts else None
            charset: str | None = None
            for param in parts[1:]:
                if param.lower().startswith("charset="):
                    charset = param.split("=", 1)[1].strip().strip("\"'")
                    break

            return RawCapture(
                source_id=source.id,
                requested_url=url,
                final_url=snapshot_url,
                fetched_at=fetched_at,
                status_code=snap_resp.status_code,
                adapter="wayback",
                raw_body=body,
                content_type=mime or None,
                charset=charset,
                truncated=truncated,
                error_reason=None,
                archived_at=archived_at,
            )
        except Exception as exc:
            logger.debug("Failed to fetch Wayback snapshot %s: %r", snapshot_url, exc)
            return self._error(source, fetched_at, url, "wayback_fetch_error", archived_at)

    def _error(
        self,
        source: Source,
        fetched_at: datetime,
        url: str,
        reason: str,
        archived_at: datetime | None = None,
    ) -> RawCapture:
        return RawCapture(
            source_id=source.id,
            requested_url=url,
            final_url=url,
            fetched_at=fetched_at,
            status_code=0,
            adapter="wayback",
            raw_body=b"",
            content_type=None,
            charset=None,
            truncated=False,
            error_reason=reason,
            archived_at=archived_at,
        )

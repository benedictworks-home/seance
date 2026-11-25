"""
RobotsCache — per-host in-memory robots.txt cache.

Uses protego for RFC 9309-compliant parsing (supports * wildcards and $
end-anchors).  See docs/adr/001-protego-robots-parser.md.
"""

from __future__ import annotations

import logging
import time
from typing import Callable

import protego

logger = logging.getLogger(__name__)

_MAX_ROBOTS_BYTES = 500 * 1024  # 500 KiB (RFC 9309 §2.5 minimum)


class RobotsCache:
    """Thread-safe in-process robots.txt cache.

    Args:
        fetch: callable(url: str) -> (status_code: int, body: bytes)
        ttl_seconds: how long to cache each robots.txt entry
    """

    def __init__(
        self,
        fetch: Callable[[str], tuple[int, bytes]],
        ttl_seconds: float,
    ) -> None:
        self._fetch = fetch
        self._ttl = ttl_seconds
        # {hostname: (Protego | None, expires_at)}
        # None means "fully disallowed" (5xx / unreachable)
        self._cache: dict[str, tuple[protego.Protego | None, float]] = {}

    def is_allowed(self, hostname: str, path: str, user_agent: str) -> bool | None:
        """Return True if allowed, False if forbidden, None if unavailable (5xx)."""
        parser = self._get_parser(hostname)
        if parser is None:
            return None  # unavailable
        url = f"https://{hostname}{path}"
        return parser.can_fetch(url, user_agent)

    def _get_parser(self, hostname: str) -> protego.Protego | None:
        now = time.monotonic()
        entry = self._cache.get(hostname)
        if entry is not None:
            parser, expires_at = entry
            if now < expires_at:
                return parser

        # Fetch and cache
        robots_url = f"https://{hostname}/robots.txt"
        try:
            status_code, body = self._fetch(robots_url)
        except Exception as exc:
            logger.debug("Failed to fetch robots.txt for %s: %r", hostname, exc)
            self._cache[hostname] = (None, now + self._ttl)
            return None

        # RFC 9309 outcome table
        if status_code == 0 or status_code >= 500:
            # Unavailable — disallow all (conservative)
            self._cache[hostname] = (None, now + self._ttl)
            return None

        if 400 <= status_code < 500:
            # 4xx — no robots.txt; allow all
            # Use a permissive empty parser
            empty = protego.Protego.parse("")
            self._cache[hostname] = (empty, now + self._ttl)
            return empty

        # 2xx / 3xx — parse content
        capped = body[:_MAX_ROBOTS_BYTES]
        try:
            content = capped.decode("utf-8", errors="replace")
            parser = protego.Protego.parse(content)
        except Exception as exc:
            logger.warning("Failed to parse robots.txt for %s: %r", hostname, exc)
            self._cache[hostname] = (None, now + self._ttl)
            return None

        self._cache[hostname] = (parser, now + self._ttl)
        return parser

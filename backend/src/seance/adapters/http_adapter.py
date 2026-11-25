"""
LiveHttpAdapter — synchronous HTTP fetch adapter.

TASK-07: happy-path implementation with redirect loop, deadline, body-cap,
         decompression, and error sentinels.
TASK-11: SSRF guard (_check_ssrf) activated.
TASK-12: robots.txt + rate-limiting activated.
"""

from __future__ import annotations

import gzip
import ipaddress
import logging
import re
import socket
import time
import zlib
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import urlparse, urlunparse

import brotli
import httpx

from seance.core.domain import RawCapture, Source
from seance.core.exceptions import SSRFBlockedError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default resolver and address policy (overridable for tests)
# ---------------------------------------------------------------------------

_CGNAT_BLOCK = ipaddress.ip_network("100.64.0.0/10")
_IPV4_MAPPED = ipaddress.ip_network("::ffff:0:0/96")


def _default_resolver(hostname: str) -> list[str]:
    """Resolve hostname to a list of IP address strings."""
    results = socket.getaddrinfo(hostname, None)
    return [r[4][0] for r in results]


def _default_address_policy(addr_str: str) -> bool:
    """Return True if the address should be blocked (non-global or reserved)."""
    try:
        addr = ipaddress.ip_address(addr_str)
    except ValueError:
        return True  # unparseable → block
    if not addr.is_global:
        return True
    if isinstance(addr, ipaddress.IPv4Address):
        if addr in _CGNAT_BLOCK:
            return True
    if isinstance(addr, ipaddress.IPv6Address):
        if addr in _IPV4_MAPPED:
            return True
    return False


# ---------------------------------------------------------------------------
# Sentinel builders
# ---------------------------------------------------------------------------

def _sentinel(
    source: Source,
    fetched_at: datetime,
    status_code: int,
    error_reason: str,
    requested_url: str,
    final_url: str,
    adapter: str = "live_http",
) -> RawCapture:
    return RawCapture(
        source_id=source.id,
        requested_url=requested_url,
        final_url=final_url,
        fetched_at=fetched_at,
        status_code=status_code,
        adapter=adapter,
        raw_body=b"",
        content_type=None,
        charset=None,
        truncated=False,
        error_reason=error_reason,
    )


# ---------------------------------------------------------------------------
# Content-type parsing
# ---------------------------------------------------------------------------

def _parse_content_type(header: str | None) -> tuple[str | None, str | None]:
    """Return (bare_mime_type, charset) from a Content-Type header value."""
    if not header:
        return None, None
    parts = [p.strip() for p in header.split(";")]
    mime = parts[0].lower() if parts else None
    charset: str | None = None
    for param in parts[1:]:
        if param.lower().startswith("charset="):
            charset = param.split("=", 1)[1].strip().strip('"\'')
            break
    return mime or None, charset or None


# ---------------------------------------------------------------------------
# Decompression
# ---------------------------------------------------------------------------

def _decompress_chunk(encoding: str | None, data: bytes) -> bytes:
    """Decompress a full body according to Content-Encoding."""
    if not encoding:
        return data
    enc = encoding.lower()
    if enc == "gzip":
        return gzip.decompress(data)
    if enc in ("deflate", "zlib"):
        try:
            return zlib.decompress(data)
        except zlib.error:
            return zlib.decompress(data, -zlib.MAX_WBITS)
    if enc == "br":
        return brotli.decompress(data)
    return data  # unknown encoding: return as-is


# ---------------------------------------------------------------------------
# Main adapter
# ---------------------------------------------------------------------------

class LiveHttpAdapter:
    """Synchronous HTTP fetch adapter implementing FetchPort."""

    def __init__(
        self,
        settings,
        rate_limiter,
        resolver: Callable[[str], list[str]] = _default_resolver,
        address_policy: Callable[[str], bool] = _default_address_policy,
    ) -> None:
        self._settings = settings
        self._rate_limiter = rate_limiter
        self._resolver = resolver
        self._address_policy = address_policy

        # Build User-Agent
        contact = getattr(settings, "contact_url", "unknown")
        self._user_agent = f"Seance/0.1 (+{contact})"

        # RobotsCache created internally (TASK-12 activates it)
        from seance.adapters.robots_cache import RobotsCache
        self._robots = RobotsCache(
            fetch=self._fetch_raw_for_robots,
            ttl_seconds=settings.robots_ttl_seconds,
        )

        self._client = httpx.Client(
            follow_redirects=False,
            trust_env=False,
            timeout=httpx.Timeout(
                connect=settings.http_timeout,
                read=settings.http_timeout,
                write=settings.http_timeout,
                pool=settings.http_timeout,
            ),
        )

    def fetch(self, source: Source) -> RawCapture:
        """Fetch source.url. Never raises; errors encoded in RawCapture."""
        url = source.url
        fetched_at = datetime.now(tz=timezone.utc)
        start_time = time.monotonic()
        deadline = self._settings.http_timeout

        current_url = url
        hop = 0

        while hop <= self._settings.max_redirects:
            # Check total deadline between hops
            if time.monotonic() - start_time >= deadline:
                return _sentinel(source, fetched_at, 0, "timeout", url, current_url)

            parsed = urlparse(current_url)
            if parsed.scheme not in ("http", "https"):
                return _sentinel(source, fetched_at, 0, "invalid_url", url, current_url)

            hostname = parsed.hostname or ""

            # SSRF guard (TASK-11: activated once _check_ssrf is wired)
            pinned_ip = self._check_ssrf(hostname)
            if pinned_ip is None:
                return _sentinel(source, fetched_at, 0, "ssrf_blocked", url, current_url)
            if pinned_ip == "":
                # DNS failure — resolver raised
                return _sentinel(source, fetched_at, 0, "network_error", url, current_url)

            # robots.txt check (TASK-12: activated — check before fetching)
            robots_outcome = self._check_robots(hostname, parsed.path or "/")
            if robots_outcome == "forbidden":
                return _sentinel(source, fetched_at, 0, "robots_forbidden", url, current_url)
            if robots_outcome == "unavailable":
                return _sentinel(source, fetched_at, 0, "robots_unavailable", url, current_url)

            # Rate limit
            self._rate_limiter.wait(hostname)

            # Build request URL (use current_url directly for now; IP-pinning in TASK-11)
            request_url = self._build_request_url(current_url, pinned_ip, parsed)
            headers = {"User-Agent": self._user_agent}
            if request_url != current_url:
                # IP-pinned: add Host header
                headers["Host"] = hostname

            try:
                remaining = deadline - (time.monotonic() - start_time)
                if remaining <= 0:
                    return _sentinel(source, fetched_at, 0, "timeout", url, current_url)

                response = self._client.request(
                    "GET",
                    request_url,
                    headers=headers,
                    extensions=(
                        {"sni_hostname": hostname.encode()}
                        if parsed.scheme == "https" and request_url != current_url
                        else {}
                    ),
                )
            except httpx.TimeoutException:
                return _sentinel(source, fetched_at, 0, "timeout", url, current_url)
            except httpx.TooManyRedirects:
                return _sentinel(source, fetched_at, 0, "redirect_limit", url, current_url)
            except Exception as exc:
                logger.debug("Network error fetching %s: %r", current_url, exc)
                return _sentinel(source, fetched_at, 0, "network_error", url, current_url)

            # Follow redirects manually
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location", "")
                if not location:
                    break
                # Resolve relative redirects
                current_url = str(httpx.URL(current_url).copy_with()).rstrip("/")
                current_url = str(httpx.URL(location) if location.startswith("http") else
                                  httpx.URL(current_url).copy_with(path=location))
                hop += 1
                continue

            if hop >= self._settings.max_redirects and response.status_code in (301, 302, 303, 307, 308):
                return _sentinel(source, fetched_at, 0, "redirect_limit", url, current_url)

            # Read body in chunks, checking deadline
            content_encoding = response.headers.get("content-encoding", "")
            raw_chunks: list[bytes] = []
            total_len = 0
            truncated = False
            timeout_during_body = False

            try:
                for chunk in response.iter_bytes(chunk_size=65536):
                    raw_chunks.append(chunk)
                    total_len += len(chunk)
                    if time.monotonic() - start_time >= deadline:
                        timeout_during_body = True
                        break
                    if total_len >= self._settings.max_body_bytes * 10:
                        # Stop reading compressed data at 10× limit to bound memory
                        truncated = True
                        break
            except httpx.TimeoutException:
                timeout_during_body = True
            except Exception as exc:
                logger.debug("Error reading body from %s: %r", current_url, exc)
                return _sentinel(source, fetched_at, 0, "network_error", url, current_url)

            if timeout_during_body:
                return _sentinel(source, fetched_at, 0, "timeout", url, current_url)

            # Decompress
            compressed = b"".join(raw_chunks)
            try:
                body = _decompress_chunk(content_encoding, compressed)
            except Exception:
                body = compressed  # decompression failed; use raw

            # Apply body size cap
            if len(body) > self._settings.max_body_bytes:
                body = body[: self._settings.max_body_bytes]
                truncated = True

            # Re-check deadline after decompression
            if time.monotonic() - start_time >= deadline:
                return _sentinel(source, fetched_at, 0, "timeout", url, current_url)

            content_type_header = response.headers.get("content-type", "")
            mime, charset = _parse_content_type(content_type_header)

            return RawCapture(
                source_id=source.id,
                requested_url=url,
                final_url=current_url,
                fetched_at=fetched_at,
                status_code=response.status_code,
                adapter="live_http",
                raw_body=body,
                content_type=mime,
                charset=charset,
                truncated=truncated,
                error_reason=None,
            )

        # Exceeded max_redirects
        return _sentinel(source, fetched_at, 0, "redirect_limit", url, current_url)

    # ------------------------------------------------------------------
    # SSRF guard (TASK-11)
    # ------------------------------------------------------------------

    def _check_ssrf(self, hostname: str) -> str | None:
        """Resolve hostname and check address policy.

        Returns:
            pinned IP string if allowed,
            "" (empty string) if DNS failed → caller returns network_error,
            None if address blocked → caller returns ssrf_blocked.
        """
        if not hostname:
            return None
        try:
            addresses = self._resolver(hostname)
        except Exception as exc:
            logger.debug("DNS resolution failed for %s: %r", hostname, exc)
            return ""  # DNS failure sentinel (empty string, not None)

        if not addresses:
            return None

        for addr in addresses:
            if self._address_policy(addr):
                return None  # blocked

        # Return first address as pinned IP
        return addresses[0]

    # ------------------------------------------------------------------
    # Request URL builder (IP pinning — TASK-11)
    # ------------------------------------------------------------------

    def _build_request_url(self, current_url: str, pinned_ip: str, parsed) -> str:
        """Rewrite URL to use pinned_ip as host (for SSRF prevention).
        
        If pinned_ip is empty (DNS failed) or same as hostname, return current_url.
        """
        if not pinned_ip:
            return current_url
        hostname = parsed.hostname or ""
        # If pinned_ip looks like an IP (not hostname), rewrite; else use as-is
        # For test environments where pinned_ip == "1.2.3.4" but hostname is e.g. "example.com"
        if pinned_ip == hostname:
            return current_url
        host_part = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
        netloc = host_part
        if parsed.port:
            netloc = f"{netloc}:{parsed.port}"
        return urlunparse((
            parsed.scheme,
            netloc,
            parsed.path,
            parsed.params,
            parsed.query,
            parsed.fragment,
        ))

    # ------------------------------------------------------------------
    # robots.txt (TASK-12)
    # ------------------------------------------------------------------

    def _check_robots(self, hostname: str, path: str) -> str | None:
        """Check robots.txt. Returns 'forbidden', 'unavailable', or None (allowed)."""
        try:
            allowed = self._robots.is_allowed(hostname, path, self._user_agent)
            if allowed is None:
                return "unavailable"
            return None if allowed else "forbidden"
        except Exception as exc:
            logger.debug("robots.txt check error for %s: %r", hostname, exc)
            return None  # fail open

    def _fetch_raw_for_robots(self, url: str) -> tuple[int, bytes]:
        """Fetch robots.txt URL; used as the fetch callable for RobotsCache."""
        try:
            response = self._client.get(
                url,
                headers={"User-Agent": self._user_agent},
                follow_redirects=True,
            )
            return response.status_code, response.content[:512 * 1024]
        except Exception:
            return 0, b""

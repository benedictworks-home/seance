"""Tests for LiveHttpAdapter (TASK-07). Happy path, redirects, deadline, errors."""

from __future__ import annotations

import gzip
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import brotli
import httpx
import pytest
import respx

from seance.adapters.http_adapter import LiveHttpAdapter, _parse_content_type
from seance.adapters.rate_limiter import RateLimiter
from seance.core.domain import Source


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_settings(
    timeout: float = 30.0,
    max_body: int = 52_428_800,
    max_redirects: int = 10,
    rate_limit: float = 0.0,
    robots_ttl: float = 86400.0,
    contact_url: str = "https://test.example.com",
):
    s = MagicMock()
    s.http_timeout = timeout
    s.max_body_bytes = max_body
    s.max_redirects = max_redirects
    s.rate_limit_seconds = rate_limit
    s.robots_ttl_seconds = robots_ttl
    s.contact_url = contact_url
    return s


def _null_rate_limiter():
    rl = MagicMock()
    rl.wait.return_value = None
    return rl


def _permissive_resolver(hostname: str) -> list[str]:
    """Always returns a fake non-blocked IP."""
    return ["1.2.3.4"]


def _permissive_policy(addr: str) -> bool:
    """Never blocks anything."""
    return False


def _permissive_robots_fetch(url: str) -> tuple[int, bytes]:
    """Returns 404 so robots.txt is treated as absent (allow all)."""
    return 404, b""


def _make_adapter(settings=None, rate_limiter=None):
    if settings is None:
        settings = _make_settings()
    if rate_limiter is None:
        rate_limiter = _null_rate_limiter()
    adapter = LiveHttpAdapter(
        settings,
        rate_limiter,
        resolver=_permissive_resolver,
        address_policy=_permissive_policy,
    )
    # Override robots cache fetch to avoid real network calls
    adapter._robots._fetch = _permissive_robots_fetch
    return adapter


def _source(url: str = "https://example.com") -> Source:
    return Source(id=uuid.uuid4(), url=url)


# ---------------------------------------------------------------------------
# Content-type parsing utility
# ---------------------------------------------------------------------------

def test_parse_content_type_basic():
    mime, charset = _parse_content_type("text/html; charset=utf-8")
    assert mime == "text/html"
    assert charset == "utf-8"


def test_parse_content_type_no_charset():
    mime, charset = _parse_content_type("application/json")
    assert mime == "application/json"
    assert charset is None


def test_parse_content_type_none():
    mime, charset = _parse_content_type(None)
    assert mime is None
    assert charset is None


# ---------------------------------------------------------------------------
# TASK-07 happy-path tests
# ---------------------------------------------------------------------------

@respx.mock
def test_200_html_response():
    adapter = _make_adapter()
    source = _source()
    respx.get("https://1.2.3.4/").mock(
        return_value=httpx.Response(
            200,
            content=b"<html><body>hello</body></html>",
            headers={"Content-Type": "text/html; charset=utf-8"},
        )
    )
    result = adapter.fetch(source)
    assert result.status_code == 200
    assert result.content_type == "text/html"
    assert result.charset == "utf-8"
    assert result.raw_body == b"<html><body>hello</body></html>"
    assert not result.truncated
    assert result.error_reason is None


@respx.mock
def test_204_no_content():
    adapter = _make_adapter()
    source = _source()
    respx.get("https://1.2.3.4/").mock(
        return_value=httpx.Response(204, content=b"")
    )
    result = adapter.fetch(source)
    assert result.status_code == 204
    assert result.raw_body == b""
    assert not result.truncated


@respx.mock
def test_redirect_chain_301_to_200():
    adapter = _make_adapter()
    source = _source("https://example.com/old")
    respx.get("https://1.2.3.4/old").mock(
        return_value=httpx.Response(
            301,
            headers={"Location": "https://example.com/new"},
        )
    )
    respx.get("https://1.2.3.4/new").mock(
        return_value=httpx.Response(
            200,
            content=b"new content",
            headers={"Content-Type": "text/html"},
        )
    )
    result = adapter.fetch(source)
    assert result.status_code == 200
    assert result.requested_url == "https://example.com/old"
    assert "new" in result.final_url


@respx.mock
def test_redirect_limit_exceeded():
    settings = _make_settings(max_redirects=2)
    adapter = _make_adapter(settings=settings)
    source = _source("https://example.com/")
    # Set up a chain of 3 redirects
    respx.get("https://1.2.3.4/").mock(
        return_value=httpx.Response(301, headers={"Location": "https://example.com/a"})
    )
    respx.get("https://1.2.3.4/a").mock(
        return_value=httpx.Response(301, headers={"Location": "https://example.com/b"})
    )
    respx.get("https://1.2.3.4/b").mock(
        return_value=httpx.Response(301, headers={"Location": "https://example.com/c"})
    )
    result = adapter.fetch(source)
    assert result.status_code == 0
    assert result.error_reason == "redirect_limit"


@respx.mock
def test_network_error():
    adapter = _make_adapter()
    source = _source()
    respx.get("https://1.2.3.4/").mock(side_effect=httpx.ConnectError("refused"))
    result = adapter.fetch(source)
    assert result.status_code == 0
    assert result.error_reason == "network_error"


@respx.mock
def test_timeout_error():
    adapter = _make_adapter()
    source = _source()
    respx.get("https://1.2.3.4/").mock(side_effect=httpx.TimeoutException("timeout"))
    result = adapter.fetch(source)
    assert result.status_code == 0
    assert result.error_reason == "timeout"


@respx.mock
def test_body_cap_truncation():
    settings = _make_settings(max_body=10)
    adapter = _make_adapter(settings=settings)
    source = _source()
    respx.get("https://1.2.3.4/").mock(
        return_value=httpx.Response(
            200,
            content=b"A" * 100,
            headers={"Content-Type": "text/html"},
        )
    )
    result = adapter.fetch(source)
    assert result.truncated
    assert len(result.raw_body) == 10


@respx.mock
def test_gzip_body_decompressed():
    adapter = _make_adapter()
    source = _source()
    original = b"<html>compressed content</html>"
    compressed = gzip.compress(original)
    respx.get("https://1.2.3.4/").mock(
        return_value=httpx.Response(
            200,
            content=compressed,
            headers={
                "Content-Type": "text/html",
                "Content-Encoding": "gzip",
            },
        )
    )
    result = adapter.fetch(source)
    assert result.raw_body == original
    assert not result.truncated


@respx.mock
def test_brotli_body_decompressed():
    adapter = _make_adapter()
    source = _source()
    original = b"<html>brotli compressed</html>"
    compressed = brotli.compress(original)
    respx.get("https://1.2.3.4/").mock(
        return_value=httpx.Response(
            200,
            content=compressed,
            headers={
                "Content-Type": "text/html",
                "Content-Encoding": "br",
            },
        )
    )
    result = adapter.fetch(source)
    assert result.raw_body == original


# ---------------------------------------------------------------------------
# TASK-11: SSRF guard tests (via injectable resolver/policy)
# ---------------------------------------------------------------------------

@respx.mock
def test_ssrf_blocked_private_ip():
    """Inject a policy that blocks all addresses → ssrf_blocked sentinel."""
    adapter = _make_adapter()
    adapter._resolver = lambda h: ["192.168.1.1"]
    adapter._address_policy = lambda a: True  # block everything
    source = _source()
    result = adapter.fetch(source)
    assert result.status_code == 0
    assert result.error_reason == "ssrf_blocked"


@respx.mock
def test_ssrf_dns_failure():
    """Inject a resolver that raises → network_error sentinel."""
    def failing_resolver(h: str) -> list[str]:
        raise OSError("DNS fail")

    adapter = _make_adapter()
    adapter._resolver = failing_resolver
    source = _source()
    result = adapter.fetch(source)
    assert result.status_code == 0
    assert result.error_reason == "network_error"


# ---------------------------------------------------------------------------
# TASK-12: robots.txt tests
# ---------------------------------------------------------------------------

@respx.mock
def test_robots_disallow_all():
    """robots.txt Disallow: / → robots_forbidden."""
    adapter = _make_adapter()
    adapter._robots._fetch = lambda url: (200, b"User-agent: *\nDisallow: /\n")
    # Clear cache so our new fetch is used
    adapter._robots._cache.clear()
    source = _source("https://example.com/page")
    result = adapter.fetch(source)
    assert result.error_reason == "robots_forbidden"


@respx.mock
def test_robots_5xx_unavailable():
    """5xx robots.txt → robots_unavailable."""
    adapter = _make_adapter()
    adapter._robots._fetch = lambda url: (503, b"")
    adapter._robots._cache.clear()
    source = _source("https://example.com/page")
    result = adapter.fetch(source)
    assert result.error_reason == "robots_unavailable"


@respx.mock
def test_robots_404_allows_fetch():
    """4xx robots.txt → fetch proceeds normally."""
    adapter = _make_adapter()
    adapter._robots._fetch = lambda url: (404, b"")
    adapter._robots._cache.clear()
    source = _source("https://example.com/page")
    respx.get("https://1.2.3.4/page").mock(
        return_value=httpx.Response(200, content=b"hello", headers={"Content-Type": "text/html"})
    )
    result = adapter.fetch(source)
    assert result.status_code == 200


def test_robots_cache_hit():
    """Second request to same host uses cache (fetch not called again)."""
    call_count = 0

    def counting_fetch(url: str) -> tuple[int, bytes]:
        nonlocal call_count
        call_count += 1
        return 404, b""

    adapter = _make_adapter()
    adapter._robots._fetch = counting_fetch
    adapter._robots._cache.clear()

    with respx.mock:
        respx.get("https://1.2.3.4/").mock(
            return_value=httpx.Response(200, content=b"hi", headers={"Content-Type": "text/html"})
        )
        adapter.fetch(_source("https://example.com/"))
        adapter.fetch(_source("https://example.com/"))

    assert call_count == 1  # only fetched once

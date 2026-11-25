"""Tests for Normalizer and denylist loader (TASK-06). Properties P4, P5, P6."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from itertools import permutations

import pytest
from hypothesis import given, settings as h_settings
from hypothesis import strategies as st

from seance.adapters.denylist_loader import load_denylist
from seance.core.domain import RawCapture
from seance.core.hasher import sha256_hex
from seance.core.normalizer import Denylist, DenyPattern, Normalizer


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _raw(body: bytes, content_type: str = "text/html", charset: str | None = None) -> RawCapture:
    return RawCapture(
        source_id=uuid.uuid4(),
        requested_url="https://example.com",
        final_url="https://example.com",
        fetched_at=datetime.now(tz=timezone.utc),
        status_code=200,
        adapter="live_http",
        raw_body=body,
        content_type=content_type,
        charset=charset,
        truncated=False,
        error_reason=None,
    )


def _make_normalizer() -> Normalizer:
    return Normalizer(Denylist(version="test", patterns=[]))


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------

def test_load_bundled_denylist():
    dl = load_denylist(None)
    assert dl.version == "1.0"
    assert len(dl.patterns) > 0


def test_denylist_removes_ad_elements():
    dl = load_denylist(None)
    n = Normalizer(dl)
    html = b"""<html><body>
    <p id="content">Keep this</p>
    <div id="ad">Remove this</div>
    <div class="google-analytics">Also remove</div>
    </body></html>"""
    result = n.normalize(_raw(html))
    body = result.normalized_body.decode("utf-8")
    assert "Keep this" in body
    assert "Remove this" not in body
    assert "Also remove" not in body


def test_normalize_json_sorts_keys():
    n = _make_normalizer()
    obj = {"z": 1, "a": 2, "m": 3}
    body = json.dumps(obj).encode()
    result = n.normalize(_raw(body, content_type="application/json"))
    parsed = json.loads(result.normalized_body)
    assert list(parsed.keys()) == sorted(parsed.keys())


def test_normalize_passthrough_xml():
    n = _make_normalizer()
    body = b"<root><item>hello</item></root>"
    result = n.normalize(_raw(body, content_type="text/xml"))
    assert result.normalized_body == body
    assert not result.normalization_fallback


def test_normalize_passthrough_unknown():
    n = _make_normalizer()
    body = b"some binary data \x00\x01\x02"
    result = n.normalize(_raw(body, content_type="application/octet-stream"))
    assert result.normalized_body == body


def test_normalize_never_raises_on_garbage():
    n = _make_normalizer()
    body = b"\xff\xfe garbage \x00\x01"
    result = n.normalize(_raw(body, content_type="text/html"))
    assert isinstance(result.normalized_body, bytes)


# ---------------------------------------------------------------------------
# P4: HTML normalization is idempotent
# ---------------------------------------------------------------------------

# Strategy: build structured HTML from text/links/paragraphs
_text_st = st.text(
    alphabet=st.characters(
        exclude_categories=["Cs"],  # exclude surrogates
        exclude_characters="<>&\"'\x00",
    ),
    min_size=0,
    max_size=50,
)

_html_body_st = st.builds(
    lambda items: "".join(items),
    st.lists(
        st.one_of(
            _text_st.map(lambda t: f"<p>{t}</p>"),
            _text_st.map(lambda t: f'<a href="https://example.com">{t}</a>'),
            _text_st.map(lambda t: f"<span>{t}</span>"),
        ),
        min_size=1,
        max_size=5,
    ),
)

_html_doc_st = _html_body_st.map(
    lambda body: f"<html><head><title>test</title></head><body>{body}</body></html>".encode("utf-8")
)


def _wrap_as_html(body_bytes: bytes) -> RawCapture:
    return _raw(body_bytes, content_type="text/html", charset="utf-8")


@given(_html_doc_st)
def test_p4_html_normalization_idempotent(html_bytes: bytes) -> None:
    n = _make_normalizer()
    r1 = n.normalize(_wrap_as_html(html_bytes))
    r2 = n.normalize(_wrap_as_html(r1.normalized_body))
    assert r1.normalized_body == r2.normalized_body


# ---------------------------------------------------------------------------
# P5: JSON key order produces same normalized_sha256
# ---------------------------------------------------------------------------

@given(
    st.dictionaries(
        keys=st.text(min_size=1, max_size=20, alphabet=st.characters(exclude_categories=["Cs"])),
        values=st.one_of(st.integers(), st.text(min_size=0, max_size=20)),
        min_size=2,
        max_size=6,
    )
)
def test_p5_json_key_order_irrelevant(d: dict) -> None:
    n = _make_normalizer()
    base = json.dumps(d).encode()
    result_base = n.normalize(_raw(base, content_type="application/json"))
    base_hash = sha256_hex(result_base.normalized_body)

    # Try a couple of different key orderings (not all permutations — could be huge)
    keys = list(d.keys())
    if len(keys) > 5:
        return  # skip huge dicts
    for perm in list(permutations(keys))[:6]:  # first 6 permutations
        reordered = {k: d[k] for k in perm}
        body = json.dumps(reordered).encode()
        result = n.normalize(_raw(body, content_type="application/json"))
        assert sha256_hex(result.normalized_body) == base_hash


# ---------------------------------------------------------------------------
# P6: normalize never raises for any bytes and any content_type
# ---------------------------------------------------------------------------

@given(st.binary(), st.text(min_size=1, max_size=50))
def test_p6_never_raises(body: bytes, content_type: str) -> None:
    n = _make_normalizer()
    result = n.normalize(_raw(body, content_type=content_type))
    assert isinstance(result.normalized_body, bytes)

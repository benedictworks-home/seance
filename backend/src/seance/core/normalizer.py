"""
Séance Normalizer — transforms raw captured bytes into a stable, comparable form.

Content-type dispatch:
  text/html                       → HTML normalizer (BeautifulSoup)
  application/json, */*+json      → JSON normalizer (sorted keys)
  text/xml, application/xml, *+xml→ passthrough
  anything else                   → passthrough

The denylist is injected at construction; loading from disk is done in
adapters/denylist_loader.py, not here.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

import bs4

from seance.core.domain import NormalizerResult, RawCapture

logger = logging.getLogger(__name__)

NORMALIZER_CORE_VERSION = "1.0"


@dataclass(frozen=True)
class DenyPattern:
    field: str    # "id" | "class"
    pattern: str  # regex string


@dataclass(frozen=True)
class Denylist:
    version: str
    patterns: list[DenyPattern] = field(default_factory=list)


class Normalizer:
    def __init__(self, denylist: Denylist) -> None:
        self._denylist = denylist
        self._compiled: list[tuple[str, re.Pattern[str]]] = [
            (p.field, re.compile(p.pattern))
            for p in denylist.patterns
        ]
        self._version = (
            f"{NORMALIZER_CORE_VERSION}"
            f"+denylist-{denylist.version}"
            f"+bs4-{bs4.__version__}"
        )

    @property
    def version(self) -> str:
        return self._version

    def normalize(self, raw: RawCapture) -> NormalizerResult:
        """Normalize raw captured content. Never raises."""
        ct = (raw.content_type or "").lower()
        try:
            if ct == "text/html":
                body = self._normalize_html(raw)
                return NormalizerResult(
                    normalized_body=body,
                    normalizer_version=self._version,
                    normalization_fallback=False,
                )
            if ct == "application/json" or re.match(
                r"application/[a-z0-9.+\-]*/?\+json$|^application/[a-z0-9.+\-]+\+json$", ct
            ) or ct == "application/json":
                # Catch application/json and */*+json patterns
                if ct == "application/json" or ct.endswith("+json"):
                    body, fallback = self._normalize_json(raw)
                    return NormalizerResult(
                        normalized_body=body,
                        normalizer_version=self._version,
                        normalization_fallback=fallback,
                    )
            # XML and all others: passthrough
            return NormalizerResult(
                normalized_body=raw.raw_body,
                normalizer_version=self._version,
                normalization_fallback=False,
            )
        except Exception as exc:
            logger.warning(
                "Normalization fallback: content_type=%r body_len=%d exc=%r",
                ct, len(raw.raw_body), exc,
            )
            return NormalizerResult(
                normalized_body=raw.raw_body,
                normalizer_version=self._version,
                normalization_fallback=True,
            )

    # ------------------------------------------------------------------
    # HTML path
    # ------------------------------------------------------------------

    def _normalize_html(self, raw: RawCapture) -> bytes:
        # Charset priority: raw.charset → <meta> scan → UTF-8 fallback
        charset = raw.charset
        if not charset:
            charset = self._detect_charset_from_meta(raw.raw_body[:1024])
        if not charset:
            charset = "utf-8"

        try:
            html_str = raw.raw_body.decode(charset, errors="replace")
        except (LookupError, UnicodeDecodeError):
            html_str = raw.raw_body.decode("utf-8", errors="replace")

        soup = bs4.BeautifulSoup(html_str, "html.parser")

        # Remove script and style tags
        for tag in soup.find_all(["script", "style", "noscript"]):
            tag.decompose()

        # Remove elements matching denylist patterns
        for attr_field, pattern in self._compiled:
            for tag in soup.find_all(attrs={attr_field: pattern}):
                tag.decompose()

        # Remove HTML comments
        for comment in soup.find_all(string=lambda s: isinstance(s, bs4.Comment)):
            comment.extract()

        # Normalize whitespace in text nodes
        for text_node in soup.find_all(string=True):
            if text_node.parent and text_node.parent.name not in (
                "pre", "code", "textarea", "script", "style"
            ):
                normalized = " ".join(text_node.split())
                if normalized != text_node:
                    text_node.replace_with(normalized)

        # Rewrite all <meta charset> and <meta http-equiv="Content-Type"> to UTF-8
        for meta in soup.find_all("meta"):
            if meta.get("charset"):
                meta["charset"] = "utf-8"
            elif (meta.get("http-equiv") or "").lower() == "content-type":
                meta["content"] = "text/html; charset=utf-8"

        return soup.encode("utf-8")

    @staticmethod
    def _detect_charset_from_meta(snippet: bytes) -> str | None:
        """Scan first bytes for a <meta charset=...> declaration."""
        try:
            text = snippet.decode("ascii", errors="replace")
        except Exception:
            return None
        m = re.search(r'<meta[^>]+charset=["\']?([A-Za-z0-9\-_]+)', text, re.IGNORECASE)
        if m:
            return m.group(1)
        return None

    # ------------------------------------------------------------------
    # JSON path
    # ------------------------------------------------------------------

    def _normalize_json(self, raw: RawCapture) -> tuple[bytes, bool]:
        charset = raw.charset or "utf-8"
        try:
            text = raw.raw_body.decode(charset, errors="strict")
        except (LookupError, UnicodeDecodeError):
            try:
                text = raw.raw_body.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                text = raw.raw_body.decode("utf-16", errors="replace")

        obj = json.loads(text)
        fallback = self._has_non_finite(obj)
        normalized = json.dumps(
            obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        return normalized.encode("utf-8"), fallback

    @staticmethod
    def _has_non_finite(obj: object) -> bool:
        if isinstance(obj, float):
            import math
            return math.isnan(obj) or math.isinf(obj)
        if isinstance(obj, dict):
            return any(Normalizer._has_non_finite(v) for v in obj.values())
        if isinstance(obj, list):
            return any(Normalizer._has_non_finite(v) for v in obj)
        return False

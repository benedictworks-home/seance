"""
Diff engine — compare two captures' normalized blobs.

- Same hash → {"kind": "unchanged"}
- Text → unified diff with added/removed line counts
- JSON → changed paths with old/new values
- Binary/other → byte-level summary
"""

from __future__ import annotations

import difflib
import json
from typing import Any


def compute_diff(
    from_sha256: str,
    from_body: bytes,
    from_content_type: str | None,
    to_sha256: str,
    to_body: bytes,
    to_content_type: str | None,
) -> dict[str, Any]:
    """Compare two blobs and return a diff dict."""
    if from_sha256 == to_sha256:
        return {"kind": "unchanged"}

    ct = (from_content_type or to_content_type or "").lower()

    if ct == "application/json" or ct.endswith("+json"):
        return _json_diff(from_body, to_body)

    if ct.startswith("text/") or ct in ("application/xml", "application/javascript"):
        return _text_diff(from_body, to_body, ct)

    # Binary fallback
    return {
        "kind": "binary",
        "from_size": len(from_body),
        "to_size": len(to_body),
    }


def _text_diff(from_body: bytes, to_body: bytes, content_type: str) -> dict[str, Any]:
    from_text = from_body.decode("utf-8", errors="replace")
    to_text = to_body.decode("utf-8", errors="replace")

    from_lines = from_text.splitlines(keepends=True)
    to_lines = to_text.splitlines(keepends=True)

    diff_lines = list(difflib.unified_diff(
        from_lines, to_lines,
        fromfile="before", tofile="after",
        lineterm="",
    ))

    added = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))

    return {
        "kind": "text",
        "content_type": content_type,
        "added_lines": added,
        "removed_lines": removed,
        "unified_diff": "".join(diff_lines),
    }


def _json_diff(from_body: bytes, to_body: bytes) -> dict[str, Any]:
    try:
        from_obj = json.loads(from_body.decode("utf-8", errors="replace"))
        to_obj = json.loads(to_body.decode("utf-8", errors="replace"))
        changes = _diff_objects(from_obj, to_obj, "")
        return {"kind": "json", "changes": changes}
    except Exception:
        # Fall back to text diff if JSON parsing fails
        return _text_diff(from_body, to_body, "application/json")


def _diff_objects(a: Any, b: Any, path: str) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []

    if type(a) != type(b):
        changes.append({"path": path or ".", "old": a, "new": b})
        return changes

    if isinstance(a, dict):
        all_keys = set(a) | set(b)
        for key in sorted(all_keys):
            child_path = f"{path}.{key}" if path else key
            if key not in a:
                changes.append({"path": child_path, "old": None, "new": b[key], "op": "added"})
            elif key not in b:
                changes.append({"path": child_path, "old": a[key], "new": None, "op": "removed"})
            else:
                changes.extend(_diff_objects(a[key], b[key], child_path))
    elif isinstance(a, list):
        # Simple element-wise diff up to shorter length, then additions/removals
        for i, (av, bv) in enumerate(zip(a, b)):
            changes.extend(_diff_objects(av, bv, f"{path}[{i}]"))
        if len(a) > len(b):
            for i in range(len(b), len(a)):
                changes.append({"path": f"{path}[{i}]", "old": a[i], "new": None, "op": "removed"})
        elif len(b) > len(a):
            for i in range(len(a), len(b)):
                changes.append({"path": f"{path}[{i}]", "old": None, "new": b[i], "op": "added"})
    else:
        if a != b:
            changes.append({"path": path or ".", "old": a, "new": b})

    return changes

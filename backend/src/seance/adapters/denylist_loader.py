"""
Denylist loader — reads denylist.yaml from disk or from bundled resources.

This is in adapters/ (not core/) because it performs I/O.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from seance.core.normalizer import DenyPattern, Denylist


def load_denylist(path: Path | None = None) -> Denylist:
    """Load denylist from *path*, or from the bundled resource when *path* is None."""
    if path is None:
        import importlib.resources as pkg_resources
        text = (
            pkg_resources.files("seance.resources")
            .joinpath("denylist.yaml")
            .read_text(encoding="utf-8")
        )
    else:
        text = Path(path).read_text(encoding="utf-8")

    data = yaml.safe_load(text)
    version = str(data.get("version", "unknown"))
    patterns = [
        DenyPattern(field=p["field"], pattern=p["pattern"])
        for p in data.get("patterns", [])
    ]
    return Denylist(version=version, patterns=patterns)

"""
FileBlobStore — content-addressed, append-only binary blob store.

Blobs are stored at: <root>/<sha256[:2]>/<sha256>.bin
Writes are atomic: temp file → fsync → hard-link (POSIX) or replace (Windows).
"""

from __future__ import annotations

import hashlib
import os
import platform
import tempfile
from pathlib import Path

from seance.core.exceptions import BlobHashMismatchError, BlobNotFoundError


class FileBlobStore:
    """Implements the BlobStore protocol using the local filesystem."""

    def __init__(self, root: Path) -> None:
        self._root = Path(root)

    # ------------------------------------------------------------------
    # BlobStore interface
    # ------------------------------------------------------------------

    def put(self, sha256: str, data: bytes) -> str:
        """Verify hash, write blob atomically, return relative key.

        Idempotent: if the blob already exists, returns the key immediately.
        Raises BlobHashMismatchError if sha256(data) != sha256.
        """
        actual = hashlib.sha256(data).hexdigest()
        if actual != sha256:
            raise BlobHashMismatchError(expected=sha256, actual=actual)

        prefix = sha256[:2]
        rel_key = f"{prefix}/{sha256}.bin"
        final_path = self._root / rel_key

        if final_path.exists():
            return rel_key

        prefix_dir = self._root / prefix
        prefix_dir.mkdir(parents=True, exist_ok=True)

        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=prefix_dir, delete=False, suffix=".tmp"
            ) as tmp:
                tmp_path = Path(tmp.name)
                tmp.write(data)
                tmp.flush()
                os.fsync(tmp.fileno())

            # Atomic rename — no-replace on POSIX; best-effort on Windows
            if platform.system() == "Windows":
                # Windows: os.link may fail if the target already exists
                try:
                    os.link(str(tmp_path), str(final_path))
                    os.unlink(str(tmp_path))
                    tmp_path = None
                except FileExistsError:
                    # Concurrent writer won; our temp will be cleaned in finally
                    pass
            else:
                try:
                    os.link(str(tmp_path), str(final_path))
                    os.unlink(str(tmp_path))
                    tmp_path = None
                except FileExistsError:
                    # Concurrent writer won; our temp will be cleaned in finally
                    pass

            # fsync the directory so the directory entry is durable
            try:
                dir_fd = os.open(str(prefix_dir), os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except OSError:
                # Non-fatal: some systems (Windows) don't support dir fsync
                pass

        finally:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

        return rel_key

    def exists(self, sha256: str) -> bool:
        """Return True if the blob is stored."""
        return (self._root / sha256[:2] / f"{sha256}.bin").exists()

    def get(self, sha256: str) -> bytes:
        """Return stored bytes; raise BlobNotFoundError if missing."""
        path = self._root / sha256[:2] / f"{sha256}.bin"
        if not path.exists():
            raise BlobNotFoundError(sha256)
        return path.read_bytes()

"""
RateLimiter — per-host minimum interval between outbound requests.

The threading.Lock is held only to read/update timestamps; time.sleep is
called outside the lock so one thread's sleep does not block others.
"""

from __future__ import annotations

import threading
import time


class RateLimiter:
    def __init__(self, interval_seconds: float) -> None:
        self._interval = interval_seconds
        self._times: dict[str, float] = {}
        self._lock = threading.Lock()

    def wait(self, hostname: str) -> None:
        """Block until the per-host minimum interval has elapsed."""
        with self._lock:
            last = self._times.get(hostname, 0.0)
            now = time.monotonic()
            remaining = self._interval - (now - last)
            # Record the next expected request time
            self._times[hostname] = now + max(remaining, 0.0)

        if remaining > 0:
            time.sleep(remaining)  # OUTSIDE the lock

"""Small in-memory rate limits (one API instance, so no shared store is needed).

Counts reset at the start of each window. A restart clears them, which only ever makes the limits
more generous for a moment.
"""

from __future__ import annotations

import threading
import time


class WindowLimiter:
    """At most ``limit`` hits per key in each fixed window of ``seconds``."""

    def __init__(self, limit: int, seconds: int, max_keys: int = 50_000) -> None:
        self.limit = limit
        self.seconds = seconds
        self.max_keys = max_keys
        self._lock = threading.Lock()
        self._hits: dict[str, tuple[int, int]] = {}  # key -> (window number, hits in it)

    def allow(self, key: str) -> bool:
        """Count one hit for ``key``; False (and not counted) once the window's limit is used up."""
        window = int(time.time() // self.seconds)
        with self._lock:
            start, hits = self._hits.get(key, (window, 0))
            if start != window:
                hits = 0
            if hits >= self.limit:
                return False
            if key not in self._hits and len(self._hits) >= self.max_keys:
                # Drop keys from earlier windows; if every key is current, the newest visitor waits.
                self._hits = {k: v for k, v in self._hits.items() if v[0] == window}
                if len(self._hits) >= self.max_keys:
                    return False
            self._hits[key] = (window, hits + 1)
            return True

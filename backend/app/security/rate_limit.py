import threading
import time
from collections import deque


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding window rate limiter with bounded bucket memory."""

    def __init__(self, max_requests: int, window_seconds: float, max_keys: int = 5000):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if len(self._buckets) > self.max_keys:
                self._evict_stale(cutoff)
            dq = self._buckets.setdefault(key, deque())
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= self.max_requests:
                return False
            dq.append(now)
            return True

    def _evict_stale(self, cutoff: float) -> None:
        stale = [k for k, dq in self._buckets.items() if not dq or dq[-1] < cutoff]
        for k in stale:
            del self._buckets[k]
        if len(self._buckets) > self.max_keys:
            # Emergency trim oldest inserted keys
            for k in list(self._buckets.keys())[: len(self._buckets) // 2]:
                del self._buckets[k]

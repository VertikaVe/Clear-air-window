import threading
import time
from collections import deque


class SlidingWindowLimiter:
    """Allows `limit` events per `window` seconds for each key."""

    def __init__(self, limit: int, window: float = 60.0, clock=time.monotonic):
        self.limit, self.window, self._clock = limit, window, clock
        self._events: dict[str, deque] = {}
        self._lock = threading.Lock()

    def acquire(self, key: str = "") -> int:
        """Return 0 if allowed, otherwise the number of seconds to wait."""
        now = self._clock()
        with self._lock:
            if len(self._events) > 10_000:
                self._events.clear()
            events = self._events.setdefault(key, deque())
            while events and now - events[0] >= self.window:
                events.popleft()
            if len(events) >= self.limit:
                return max(1, int(self.window - (now - events[0])) + 1)
            events.append(now)
            return 0

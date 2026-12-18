"""Small thread-safe TTL cache that can fall back to stale values when a provider fails."""

import threading
import time
from collections import OrderedDict

from ..errors import ProviderError, RateLimitedError


class TTLCache:
    def __init__(self, max_entries: int = 500, clock=time.monotonic):
        self._data: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self._max = max_entries
        self._clock = clock

    def get_or_load(self, key, ttl: float, loader, max_stale: float = 0):
        """Return (value, is_stale).

        A value older than ttl is reloaded. If reloading fails with a provider
        problem and the old value is younger than max_stale, it is returned and
        flagged so the UI can say so.
        """
        with self._lock:
            entry = self._data.get(key)
        now = self._clock()
        if entry and now - entry[0] < ttl:
            return entry[1], False
        try:
            value = loader()
        except (ProviderError, RateLimitedError):
            if entry and now - entry[0] < max_stale:
                return entry[1], True
            raise
        with self._lock:
            self._data[key] = (now, value)
            self._data.move_to_end(key)
            while len(self._data) > self._max:
                self._data.popitem(last=False)
        return value, False

"""Slows down the guessing of passwords: too many failed logins from the same address
block that address for a while. A blocked address is refused even with the right password."""
import threading
import time


class LoginThrottle:
    def __init__(self, max_failures=5, window=15 * 60, clock=time.monotonic):
        self.max_failures = max_failures
        self.window = window  # seconds: the failures are forgotten, and the block ends, after this time
        self.clock = clock
        self._failures = {}
        self._lock = threading.Lock()

    def _recent(self, key):
        limit = self.clock() - self.window
        recent = [t for t in self._failures.get(key, []) if t > limit]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def retry_after(self, key):
        """Seconds to wait before the next attempt, 0 if the address is not blocked."""
        with self._lock:
            recent = self._recent(key)
            if len(recent) < self.max_failures:
                return 0
            return max(1, int(recent[0] + self.window - self.clock()))

    def failure(self, key):
        with self._lock:
            self._recent(key)
            self._failures.setdefault(key, []).append(self.clock())

    def success(self, key):
        with self._lock:
            self._failures.pop(key, None)

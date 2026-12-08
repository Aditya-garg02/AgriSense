from collections import OrderedDict
from threading import Lock
from time import monotonic


class ExpiringCache:
    """Bounded in-memory cache for recently computed API responses."""

    def __init__(self, capacity=512, ttl=300):
        self.capacity = capacity
        self.ttl = ttl
        self.entries = OrderedDict()
        self.lock = Lock()

    def get_or_compute(self, key, compute):
        with self.lock:
            entry = self.entries.get(key)
            if entry and entry[0] > monotonic():
                self.entries.move_to_end(key)
                return entry[1]
        value = compute()
        with self.lock:
            self.entries[key] = (monotonic() + self.ttl, value)
            self.entries.move_to_end(key)
            if len(self.entries) > self.capacity:
                self.entries.popitem(last=False)
        return value

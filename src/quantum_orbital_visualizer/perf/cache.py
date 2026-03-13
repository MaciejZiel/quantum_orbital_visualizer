from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock

from ..config import OrbitalState
from ..sampling import CloudData


@dataclass(frozen=True, slots=True)
class CloudCacheKey:
    orbital: OrbitalState
    point_count: int
    accept_power: float
    extent_scale: float
    seed: int


class CloudCache:
    def __init__(self, max_entries: int = 8) -> None:
        self._max_entries = max_entries
        self._entries: OrderedDict[CloudCacheKey, CloudData] = OrderedDict()
        self._lock = Lock()

    def get(self, key: CloudCacheKey) -> CloudData | None:
        with self._lock:
            data = self._entries.get(key)
            if data is None:
                return None
            self._entries.move_to_end(key)
            return data

    def store(self, key: CloudCacheKey, data: CloudData) -> None:
        with self._lock:
            self._entries[key] = data
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

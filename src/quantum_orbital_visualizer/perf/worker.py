from __future__ import annotations

from dataclasses import dataclass
from queue import Empty, Queue, SimpleQueue
from threading import Thread

from ..config import OrbitalState, SamplingSettings
from ..sampling import CloudData, generate_orbital_cloud
from .cache import CloudCache, CloudCacheKey


@dataclass(frozen=True, slots=True)
class CloudTask:
    request_id: int
    quality: str
    key: CloudCacheKey
    orbital: OrbitalState


@dataclass(frozen=True, slots=True)
class CloudResult:
    request_id: int
    quality: str
    key: CloudCacheKey
    cloud: CloudData
    cached: bool


class CloudGenerationWorker:
    def __init__(self, settings: SamplingSettings, cache: CloudCache) -> None:
        self._settings = settings
        self._cache = cache
        self._tasks: Queue[CloudTask | None] = Queue()
        self._results: SimpleQueue[CloudResult] = SimpleQueue()
        self._thread = Thread(target=self._run, name="cloud-worker", daemon=True)
        self._thread.start()

    def submit(
        self,
        request_id: int,
        quality: str,
        orbital: OrbitalState,
        point_count: int,
        accept_power: float,
        extent_scale: float,
    ) -> None:
        key = CloudCacheKey(
            orbital=orbital.normalized(),
            point_count=point_count,
            accept_power=accept_power,
            extent_scale=extent_scale,
            seed=self._settings.seed,
        )
        cached = self._cache.get(key)
        if cached is not None:
            self._results.put(
                CloudResult(
                    request_id=request_id,
                    quality=quality,
                    key=key,
                    cloud=cached,
                    cached=True,
                )
            )
            return
        while True:
            try:
                pending = self._tasks.get_nowait()
            except Empty:
                break
            if pending is None:
                self._tasks.put(None)
                break
        self._tasks.put(
            CloudTask(
                request_id=request_id,
                quality=quality,
                key=key,
                orbital=orbital.normalized(),
            )
        )

    def poll_result(self) -> CloudResult | None:
        try:
            return self._results.get_nowait()
        except Empty:
            return None

    def stop(self) -> None:
        self._tasks.put(None)
        self._thread.join(timeout=1.0)

    def _run(self) -> None:
        while True:
            task = self._tasks.get()
            if task is None:
                return

            cloud = self._cache.get(task.key)
            cached = cloud is not None
            if cloud is None:
                cloud = generate_orbital_cloud(
                    orbital=task.orbital,
                    settings=self._settings,
                    point_count=task.key.point_count,
                    accept_power=task.key.accept_power,
                    extent_scale=task.key.extent_scale,
                )
                self._cache.store(task.key, cloud)
                cached = False

            self._results.put(
                CloudResult(
                    request_id=task.request_id,
                    quality=task.quality,
                    key=task.key,
                    cloud=cloud,
                    cached=cached,
                )
            )

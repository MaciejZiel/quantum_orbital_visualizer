from __future__ import annotations

from statistics import mean
from time import perf_counter

from .config import DEFAULT_CONFIG
from .presets import PRESETS
from .sampling import generate_orbital_cloud


def run_sampling_benchmark(repeats: int = 2) -> int:
    print("Sampling benchmark")
    print(
        f"preview={DEFAULT_CONFIG.sampling.preview_points:,} "
        f"full={DEFAULT_CONFIG.sampling.full_points:,} "
        f"batch={DEFAULT_CONFIG.sampling.batch_size:,}"
    )

    for preset in PRESETS:
        preview_times: list[float] = []
        full_times: list[float] = []
        for _ in range(repeats):
            started = perf_counter()
            generate_orbital_cloud(
                orbital=preset.orbital,
                settings=DEFAULT_CONFIG.sampling,
                point_count=DEFAULT_CONFIG.sampling.preview_points,
                accept_power=DEFAULT_CONFIG.sampling.preview_accept_power,
                extent_scale=preset.extent_scale,
            )
            preview_times.append(perf_counter() - started)

            started = perf_counter()
            generate_orbital_cloud(
                orbital=preset.orbital,
                settings=DEFAULT_CONFIG.sampling,
                point_count=DEFAULT_CONFIG.sampling.full_points,
                accept_power=DEFAULT_CONFIG.sampling.full_accept_power,
                extent_scale=preset.extent_scale,
            )
            full_times.append(perf_counter() - started)

        preview_mean = mean(preview_times)
        full_mean = mean(full_times)
        preview_rate = DEFAULT_CONFIG.sampling.preview_points / max(preview_mean, 1e-9)
        full_rate = DEFAULT_CONFIG.sampling.full_points / max(full_mean, 1e-9)
        print(
            f"{preset.label:<12} "
            f"preview={preview_mean * 1000:7.1f} ms ({preview_rate / 1_000_000:5.2f} Mpts/s) "
            f"full={full_mean * 1000:7.1f} ms ({full_rate / 1_000_000:5.2f} Mpts/s)"
        )

    return 0

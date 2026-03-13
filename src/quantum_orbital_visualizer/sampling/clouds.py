from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config import OrbitalState, SamplingSettings
from ..orbitals import hydrogen_density


@dataclass(frozen=True, slots=True)
class CloudData:
    positions: np.ndarray
    intensity: np.ndarray
    density: np.ndarray
    extent: float
    point_count: int


def _seed_for_cloud(
    orbital: OrbitalState,
    settings: SamplingSettings,
    point_count: int,
    accept_power: float,
    extent_scale: float,
) -> int:
    seed = settings.seed
    seed ^= orbital.n * 73856093
    seed ^= (orbital.l + 17) * 19349663
    seed ^= (orbital.m + 31) * 83492791
    seed ^= point_count * 2654435761
    seed ^= int(accept_power * 10_000) * 374761393
    seed ^= int(extent_scale * 10_000) * 668265263
    return seed & 0xFFFFFFFF


def _estimate_extent(
    orbital: OrbitalState,
    settings: SamplingSettings,
    extent_scale: float,
) -> float:
    orbital_radius = max(6.0, 1.35 * orbital.n * orbital.n)
    return max(4.0, min(settings.extent * extent_scale, orbital_radius * extent_scale))


def _reference_density(
    rng: np.random.Generator,
    orbital: OrbitalState,
    extent: float,
    pilot_count: int,
) -> float:
    pilot_points = rng.uniform(-extent, extent, size=(pilot_count, 3)).astype(np.float32)
    pilot_density = hydrogen_density(pilot_points, orbital)
    return float(np.quantile(pilot_density, 0.9975) + 1e-12)


def generate_orbital_cloud(
    orbital: OrbitalState,
    settings: SamplingSettings,
    point_count: int,
    accept_power: float,
    extent_scale: float = 1.0,
) -> CloudData:
    orbital = orbital.normalized()
    extent = _estimate_extent(orbital, settings, extent_scale)
    rng = np.random.default_rng(
        _seed_for_cloud(orbital, settings, point_count, accept_power, extent_scale)
    )

    reference_density = _reference_density(
        rng=rng,
        orbital=orbital,
        extent=extent,
        pilot_count=min(max(point_count // 2, 15_000), 40_000),
    )
    density_floor = reference_density * 0.01

    accepted_positions: list[np.ndarray] = []
    accepted_density: list[np.ndarray] = []
    remaining = point_count
    max_iterations = 64
    iteration = 0

    while remaining > 0 and iteration < max_iterations:
        iteration += 1
        candidate_points = rng.uniform(
            -extent,
            extent,
            size=(settings.batch_size, 3),
        ).astype(np.float32)
        candidate_density = hydrogen_density(candidate_points, orbital)
        normalized_density = np.clip(candidate_density / reference_density, 0.0, 1.0)
        keep_probability = np.power(normalized_density, accept_power)
        keep_mask = (candidate_density > density_floor) & (
            rng.random(settings.batch_size, dtype=np.float32) < keep_probability
        )

        if not np.any(keep_mask):
            continue

        kept_points = candidate_points[keep_mask]
        kept_density = normalized_density[keep_mask]
        if kept_points.shape[0] > remaining:
            kept_points = kept_points[:remaining]
            kept_density = kept_density[:remaining]

        accepted_positions.append(kept_points)
        accepted_density.append(kept_density)
        remaining -= kept_points.shape[0]

    if accepted_positions:
        positions = np.concatenate(accepted_positions, axis=0)
        density = np.concatenate(accepted_density, axis=0)
    else:
        positions = np.zeros((0, 3), dtype=np.float32)
        density = np.zeros((0,), dtype=np.float32)

    if positions.shape[0] < point_count:
        fallback = rng.uniform(-extent, extent, size=(point_count - positions.shape[0], 3)).astype(
            np.float32
        )
        fallback_density = hydrogen_density(fallback, orbital)
        fallback_normalized = np.clip(fallback_density / reference_density, 0.0, 1.0)
        positions = np.concatenate((positions, fallback), axis=0)
        density = np.concatenate((density, fallback_normalized), axis=0)

    intensity = np.power(np.clip(density, 0.0, 1.0), 0.35).astype(np.float32, copy=False)
    return CloudData(
        positions=positions.astype(np.float32, copy=False),
        intensity=intensity,
        density=density.astype(np.float32, copy=False),
        extent=extent,
        point_count=int(point_count),
    )

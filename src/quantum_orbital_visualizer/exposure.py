"""Brightness normalisation shared by both renderers.

Points are blended additively, so a pixel's brightness grows with the number of points
that land on it. Both renderers scale each point's contribution by the cloud's peak
projected density, so the densest part of any orbital ends up near the same brightness
whatever the point count or the orbital's size.
"""

from __future__ import annotations

import numpy as np

# Smallest histogram cell in scene units: about 4 px at the default zoom in a 900 px tall
# view, so small dense cores (the nucleus of an s orbital) are not averaged away.
_CELL = 0.02
# With only a few points per cell, the 99.9th percentile picks up Poisson noise and reads
# high, so the cell grows until its densest cells hold about this many points.
_MIN_PEAK_COUNT = 100.0


def peak_surface_density(cloud: np.ndarray) -> float:
    """Points per scene unit squared in the densest cells of the cloud's projections.

    Takes the 99.9th percentile of a 2D histogram along each of the three axes and keeps
    the largest, which approximates the peak the camera can see from any side. Sparse
    clouds get larger cells, so the result per point barely depends on the point count.
    """
    positions = cloud[:, :3]
    if len(positions) == 0:
        return 1.0
    extent = max(float(np.percentile(np.abs(positions), 99.9)), _CELL)
    cell = _CELL
    for _ in range(3):
        peak_count = _peak_count(positions, extent, cell)
        if peak_count >= _MIN_PEAK_COUNT:
            break
        cell *= float(np.sqrt(_MIN_PEAK_COUNT / max(peak_count, 1.0)))
    return max(peak_count, 1.0) / cell**2


def _peak_count(positions: np.ndarray, extent: float, cell: float) -> float:
    bins = int(np.ceil(2.0 * extent / cell))
    edges = np.linspace(-bins * cell / 2.0, bins * cell / 2.0, bins + 1)
    peak = 0.0
    for a, b in ((0, 1), (0, 2), (1, 2)):
        counts, _, _ = np.histogram2d(positions[:, a], positions[:, b], bins=(edges, edges))
        peak = max(peak, float(np.percentile(counts, 99.9)))
    return peak

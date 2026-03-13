from __future__ import annotations

from dataclasses import dataclass

from .config import OrbitalState


@dataclass(frozen=True, slots=True)
class OrbitalPreset:
    label: str
    orbital: OrbitalState
    extent_scale: float
    density_power: float
    point_size: float


PRESETS: tuple[OrbitalPreset, ...] = (
    OrbitalPreset("2p z-axis", OrbitalState(n=2, l=1, m=0), 0.9, 0.34, 5.2),
    OrbitalPreset("3d clover", OrbitalState(n=3, l=2, m=2), 1.0, 0.30, 5.3),
    OrbitalPreset("4f petals", OrbitalState(n=4, l=3, m=1), 1.15, 0.27, 5.6),
    OrbitalPreset("5g halo", OrbitalState(n=5, l=4, m=0), 1.32, 0.25, 5.8),
)

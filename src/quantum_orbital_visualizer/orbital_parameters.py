from __future__ import annotations

from dataclasses import dataclass


PRESET_STATES: dict[str, tuple[int, int, int]] = {
    "Hydrogen 1s": (1, 0, 0),
    "Hydrogen 2p": (2, 1, 0),
    "Hydrogen 3d": (3, 2, 1),
    "Hydrogen 4f": (4, 3, 0),
}


@dataclass(frozen=True, slots=True)
class OrbitalParameters:
    preset: str = "Hydrogen 3d"
    n: int = 3
    l: int = 2
    m: int = 1
    seed: int = 7
    particle_count: int = 120_000
    glow: float = 0.72
    contrast: float = 0.58

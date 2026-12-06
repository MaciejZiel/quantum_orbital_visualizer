from __future__ import annotations

from dataclasses import dataclass

# (n, l, m) states offered in the preset list, labelled with orbital_label().
PRESET_STATES: tuple[tuple[int, int, int], ...] = (
    (1, 0, 0),
    (2, 0, 0),
    (2, 1, 0),
    (3, 1, 0),
    (3, 2, 0),
    (3, 2, 1),
    (3, 2, -2),
    (4, 3, 0),
    (5, 2, 0),
)


@dataclass(frozen=True, slots=True)
class OrbitalParameters:
    n: int = 3
    l: int = 2
    m: int = 1
    z: int = 1
    seed: int = 7
    particle_count: int = 120_000
    glow: float = 0.72
    contrast: float = 0.58

    def sampling_key(self) -> tuple[int, int, int, int, int, int]:
        """Fields that change the sampled cloud; glow and contrast only change shading."""
        return (self.n, self.l, self.m, self.z, self.seed, self.particle_count)

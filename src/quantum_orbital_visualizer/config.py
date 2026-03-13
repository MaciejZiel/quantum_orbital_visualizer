from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class OrbitalState:
    n: int = 3
    l: int = 2
    m: int = 1

    def normalized(self) -> "OrbitalState":
        n = max(1, self.n)
        l = min(max(0, self.l), n - 1)
        m = min(max(-l, self.m), l)
        return OrbitalState(n=n, l=l, m=m)


@dataclass(frozen=True, slots=True)
class ClipAxis:
    minimum: float = -1.0
    maximum: float = 1.0

    def normalized(self) -> "ClipAxis":
        minimum = max(-1.0, min(1.0, self.minimum))
        maximum = max(-1.0, min(1.0, self.maximum))
        if minimum <= maximum:
            return ClipAxis(minimum=minimum, maximum=maximum)
        return ClipAxis(minimum=maximum, maximum=minimum)


@dataclass(frozen=True, slots=True)
class ClipSettings:
    x: ClipAxis = ClipAxis()
    y: ClipAxis = ClipAxis()
    z: ClipAxis = ClipAxis()

    def normalized(self) -> "ClipSettings":
        return ClipSettings(
            x=self.x.normalized(),
            y=self.y.normalized(),
            z=self.z.normalized(),
        )


@dataclass(frozen=True, slots=True)
class SamplingSettings:
    seed: int = 7
    preview_points: int = 70_000
    full_points: int = 220_000
    extent: float = 18.0
    batch_size: int = 120_000
    preview_accept_power: float = 0.58
    full_accept_power: float = 0.72


@dataclass(frozen=True, slots=True)
class VisualSettings:
    point_size: float = 5.0
    glow_intensity: float = 1.55
    density_floor: float = 0.025
    density_power: float = 0.32
    color_bias: float = 0.92
    exposure: float = 1.1


@dataclass(frozen=True, slots=True)
class CameraSettings:
    distance: float = 10.0
    min_distance: float = 1.5
    max_distance: float = 40.0
    orbit_sensitivity: float = 0.008
    pan_sensitivity: float = 0.0025
    zoom_sensitivity: float = 0.9


@dataclass(frozen=True, slots=True)
class WindowSettings:
    width: int = 1440
    height: int = 900
    caption: str = "Quantum Orbital Visualizer"


@dataclass(frozen=True, slots=True)
class AppConfig:
    orbital: OrbitalState = OrbitalState()
    clipping: ClipSettings = ClipSettings()
    sampling: SamplingSettings = SamplingSettings()
    visuals: VisualSettings = VisualSettings()
    camera: CameraSettings = CameraSettings()
    window: WindowSettings = WindowSettings()


DEFAULT_CONFIG = AppConfig()

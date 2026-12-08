"""Write golden values from the desktop sampler for the TypeScript port's tests.

Run from the repository root:  uv run python web/scripts/make_fixtures.py

Everything here calls the Python package itself, so the fixtures are what the desktop app
computes. The point clouds use a Halton sequence instead of NumPy's generator: the test
rebuilds the same uniforms in TypeScript and must land on the same points.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from unittest import mock

import numpy as np

from quantum_orbital_visualizer import orbital_sampler as sampler
from quantum_orbital_visualizer.camera import OrbitCamera
from quantum_orbital_visualizer.exposure import peak_surface_density
from quantum_orbital_visualizer.orbital_parameters import PRESET_STATES, OrbitalParameters

OUT = Path(__file__).resolve().parents[1] / "src" / "physics" / "fixtures" / "golden.json"
QUANTILES = [0.0, 0.001, 0.01, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 0.999, 1.0]
CLOUD_STATES = [(1, 0, 0, 1), (2, 0, 0, 1), (3, 2, 1, 1), (3, 2, -2, 1), (4, 3, 0, 2)]
CLOUD_COUNT = 4096
CLOUD_STRIDE = 64


def halton(index: int, base: int) -> float:
    """Radical inverse of index; the TS test computes it with the same float operations."""
    f, r = 1.0, 0.0
    while index > 0:
        f /= base
        r += f * (index % base)
        index //= base
    return r


def floats(values) -> list[float]:
    return [float(v) for v in np.asarray(values, dtype=np.float64).ravel()]


def all_states(max_n: int = 7):
    for n in range(1, max_n + 1):
        for l in range(n):
            for m in range(-l, l + 1):
                yield n, l, m


def laguerre_cases() -> list[dict]:
    x = np.linspace(0.0, 30.0, 13)
    return [
        {
            "order": k,
            "alpha": a,
            "x": floats(x),
            "values": floats(sampler._associated_laguerre(k, a, x)),
        }
        for k in range(0, 7)
        for a in (1, 3, 7, 13)
    ]


def legendre_cases() -> list[dict]:
    x = np.linspace(-1.0, 1.0, 11)
    return [
        {"l": l, "m": m, "x": floats(x), "values": floats(sampler._associated_legendre(l, m, x))}
        for l in range(0, 7)
        for m in range(0, l + 1)
    ]


def radial_cases() -> list[dict]:
    cases = []
    for n in range(1, 8):
        for l in range(n):
            for z in (1, 2):
                r = np.linspace(0.0, 8.0 * n * n / z, 17)
                cases.append(
                    {
                        "n": n,
                        "l": l,
                        "z": z,
                        "r": floats(r),
                        "values": floats(sampler.radial_wavefunction(n, l, r, z)),
                    }
                )
    return cases


def harmonic_cases() -> list[dict]:
    cos_theta = np.array([-0.95, -0.6, -0.2, 0.0, 0.3, 0.7, 1.0])
    phi = np.array([0.0, 0.4, 1.3, 2.2, 3.1, 4.4, 5.9])
    return [
        {
            "l": l,
            "m": m,
            "cosTheta": floats(cos_theta),
            "phi": floats(phi),
            "values": floats(sampler.real_spherical_harmonic(l, m, cos_theta, phi)),
        }
        for l in range(0, 7)
        for m in range(-l, l + 1)
    ]


def quantile(table: tuple[np.ndarray, np.ndarray]) -> list[float]:
    grid, cdf = table
    return floats(np.interp(QUANTILES, cdf, grid))


def table_cases() -> dict:
    radial = [
        {
            "n": n,
            "l": l,
            "z": z,
            "quantiles": quantile(sampler._radial_distribution(n, l, z)),
            "extent": sampler._radial_extent(n, l, z),
            "displayScale": sampler.display_scale(n, l, z),
            "meanRadius": sampler.mean_radius(n, l, z),
        }
        for n in range(1, 8)
        for l in range(n)
        for z in (1, 3)
    ]
    polar = [
        {"l": l, "absM": m, "quantiles": quantile(sampler._polar_distribution(l, m))}
        for l in range(0, 7)
        for m in range(0, l + 1)
    ]
    azimuth = [
        {"m": m, "quantiles": quantile(sampler._azimuth_distribution(m))} for m in range(-6, 7)
    ]
    return {"u": QUANTILES, "radial": radial, "polar": polar, "azimuth": azimuth}


class HaltonGenerator:
    """Stands in for np.random.default_rng: r, cos(theta) and phi get bases 2, 3 and 5."""

    def __init__(self) -> None:
        self._bases = iter((2, 3, 5))

    def random(self, count: int) -> np.ndarray:
        base = next(self._bases)
        return np.array([halton(i + 1, base) for i in range(count)])


def cloud_cases() -> list[dict]:
    cases = []
    for n, l, m, z in CLOUD_STATES:
        parameters = OrbitalParameters(n=n, l=l, m=m, z=z, particle_count=CLOUD_COUNT)
        with mock.patch.object(sampler.np.random, "default_rng", lambda _seed: HaltonGenerator()):
            cloud = sampler.sample_orbital_cloud(parameters)
        cases.append(
            {
                "n": n,
                "l": l,
                "m": m,
                "z": z,
                "count": CLOUD_COUNT,
                "stride": CLOUD_STRIDE,
                "rows": [floats(row) for row in cloud[::CLOUD_STRIDE]],
                "columnSums": floats(cloud.astype(np.float64).sum(axis=0)),
                "peakSurfaceDensity": peak_surface_density(cloud),
            }
        )
    return cases


DIPOLE_PAIRS = [
    ((1, 0, 0), (2, 1, 0), 1),
    ((1, 0, 0), (2, 1, 1), 1),
    ((1, 0, 0), (2, 1, -1), 1),
    ((2, 0, 0), (2, 1, 0), 1),
    ((1, 0, 0), (2, 0, 0), 1),
    ((1, 0, 0), (3, 2, 0), 1),
    ((2, 1, 0), (3, 2, 0), 1),
    ((2, 1, 1), (3, 2, 1), 1),
    ((2, 1, 1), (3, 2, -2), 1),
    ((2, 1, -1), (3, 2, -2), 1),
    ((3, 2, 1), (4, 3, 2), 1),
    ((4, 3, -3), (5, 2, -2), 1),
    ((1, 0, 0), (2, 1, 0), 2),
]
DIPOLE_RADIAL_POINTS = 40_001
DIPOLE_POLAR_POINTS = 64
DIPOLE_AZIMUTH_POINTS = 256


def dipole(a: tuple[int, int, int], b: tuple[int, int, int], z: int) -> list[float]:
    """<a| (x, y, z) |b> in a0 by quadrature of the Python R_nl and Y_lm."""
    r_max = max(16.0, 8.0 * max(a[0], b[0]) ** 2) / z
    r = np.linspace(0.0, r_max, DIPOLE_RADIAL_POINTS)
    radial_integrand = (
        sampler.radial_wavefunction(a[0], a[1], r, z)
        * sampler.radial_wavefunction(b[0], b[1], r, z)
        * r**3
    )
    radial = np.trapezoid(radial_integrand, r)
    cos_theta, weights = np.polynomial.legendre.leggauss(DIPOLE_POLAR_POINTS)
    phi = np.arange(DIPOLE_AZIMUTH_POINTS) * (2.0 * math.pi / DIPOLE_AZIMUTH_POINTS)
    x, p = np.meshgrid(cos_theta, phi, indexing="ij")
    w = np.broadcast_to(weights[:, None], x.shape) * (2.0 * math.pi / DIPOLE_AZIMUTH_POINTS)
    product = sampler.real_spherical_harmonic(
        a[1], a[2], x.ravel(), p.ravel()
    ) * sampler.real_spherical_harmonic(b[1], b[2], x.ravel(), p.ravel())
    product = product.reshape(x.shape) * w
    sin_theta = np.sqrt(1.0 - x * x)
    directions = (sin_theta * np.cos(p), sin_theta * np.sin(p), x)
    return [float(radial * np.sum(product * d)) for d in directions]


def dipole_cases() -> list[dict]:
    return [
        {"a": list(a), "b": list(b), "z": z, "vector": dipole(a, b, z)} for a, b, z in DIPOLE_PAIRS
    ]


def camera_cases() -> list[dict]:
    cameras = [
        OrbitCamera(),
        OrbitCamera(yaw=1.1, pitch=0.6, pan_x=0.3, pan_y=-0.2, zoom=0.5),
        OrbitCamera(yaw=-2.4, pitch=-1.2, zoom=2.0),
    ]
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.3, -0.5, 0.9]])
    cases = []
    for camera in cameras:
        xy, visible, depth = camera.project(points.astype(np.float32), 1280, 720)
        cases.append(
            {
                "yaw": camera.yaw,
                "pitch": camera.pitch,
                "panX": camera.pan_x,
                "panY": camera.pan_y,
                "zoom": camera.zoom,
                "model": floats(camera.model_matrix()),
                "view": floats(camera.view_matrix()),
                "projection": floats(OrbitCamera.projection_matrix(1280, 720)),
                "points": [floats(p) for p in points],
                "pixels": [floats(p) for p in xy],
                "depth": floats(depth),
                "visible": [bool(v) for v in visible],
            }
        )
    return cases


def main() -> None:
    golden = {
        "source": "quantum_orbital_visualizer (Python), web/scripts/make_fixtures.py",
        "laguerre": laguerre_cases(),
        "legendre": legendre_cases(),
        "radial": radial_cases(),
        "harmonics": harmonic_cases(),
        "tables": table_cases(),
        "labels": [
            {"n": n, "l": l, "m": m, "label": sampler.orbital_label(n, l, m)}
            for n, l, m in all_states()
        ],
        "presets": [list(state) for state in PRESET_STATES],
        "phaseColors": {
            "positive": sampler.POSITIVE_COLORS.tolist(),
            "negative": sampler.NEGATIVE_COLORS.tolist(),
        },
        "clouds": cloud_cases(),
        "cameras": camera_cases(),
        "dipoles": dipole_cases(),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(golden, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()

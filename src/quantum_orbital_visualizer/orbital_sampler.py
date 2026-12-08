"""Sample hydrogen-like orbitals into a coloured point cloud.

Lengths are in Bohr radii (a0). The wavefunction is psi = R_nl(r) * Y_lm(theta, phi) with
the real (tesseral) spherical harmonics: m > 0 uses cos(m phi), m < 0 uses sin(|m| phi).
These are the familiar p_x, d_xz, ... shapes; complex e^(i m phi) states would be rings.

Each coordinate is drawn by inverse-transform sampling of its marginal density on a grid:
r from r^2 R^2, cos(theta) from P_l^|m|^2 and phi from cos^2 or sin^2(m phi).
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from .orbital_parameters import OrbitalParameters

MAX_N = 12
_SUBSHELL_LETTERS = "spdfghiklmno"
_REAL_ORBITAL_NAMES = {
    (1, 0): "z",
    (1, 1): "x",
    (1, -1): "y",
    (2, 0): "z²",
    (2, 1): "xz",
    (2, -1): "yz",
    (2, 2): "x²−y²",
    (2, -2): "xy",
    (3, 0): "z³",
}


def validate_quantum_numbers(n: int, l: int, m: int, z: int = 1) -> None:
    if n < 1:
        raise ValueError(f"n must be at least 1, got {n}")
    if n > MAX_N:
        raise ValueError(f"n must be at most {MAX_N}, got {n}")
    if not 0 <= l <= n - 1:
        raise ValueError(f"l must be between 0 and n - 1 (0..{n - 1}), got {l}")
    if not -l <= m <= l:
        raise ValueError(f"m must be between -l and l ({-l}..{l}), got {m}")
    if z < 1:
        raise ValueError(f"Z must be at least 1, got {z}")


def orbital_label(n: int, l: int, m: int) -> str:
    base = f"{n}{_SUBSHELL_LETTERS[l]}"
    if l == 0:
        return base
    name = _REAL_ORBITAL_NAMES.get((l, m))
    if name is None:
        name = f"m={m}".replace("-", "−")
    return f"{base} {name}"


def mean_radius(n: int, l: int, z: int = 1) -> float:
    """Closed-form <r> in a0."""
    return (3 * n * n - l * (l + 1)) / (2 * z)


def radial_wavefunction(n: int, l: int, r: np.ndarray, z: int = 1) -> np.ndarray:
    """Normalised R_nl(r), so that the integral of R^2 r^2 dr is 1."""
    rho = 2.0 * z * np.asarray(r, dtype=np.float64) / n
    k = n - l - 1
    norm = math.sqrt((2.0 * z / n) ** 3 * math.factorial(k) / (2.0 * n * math.factorial(n + l)))
    return norm * np.exp(-rho / 2.0) * rho**l * _associated_laguerre(k, 2 * l + 1, rho)


def real_spherical_harmonic(l: int, m: int, cos_theta: np.ndarray, phi: np.ndarray) -> np.ndarray:
    """Normalised real spherical harmonic Y_lm.

    Uses the chemistry sign convention (no Condon-Shortley phase), so p_x is positive
    along +x and d_xz is positive where x and z are both positive.
    """
    abs_m = abs(m)
    norm = (-1) ** abs_m * math.sqrt(
        (2 * l + 1) / (4.0 * math.pi) * math.factorial(l - abs_m) / math.factorial(l + abs_m)
    )
    legendre = _associated_legendre(l, abs_m, np.asarray(cos_theta, dtype=np.float64))
    if m == 0:
        return norm * legendre
    return math.sqrt(2.0) * norm * legendre * _azimuthal_factor(m, np.asarray(phi))


def sample_positions(n: int, l: int, m: int, count: int, seed: int, z: int = 1) -> np.ndarray:
    """Draw `count` electron positions (x, y, z) in a0 from |psi_nlm|^2."""
    validate_quantum_numbers(n, l, m, z)
    rng = np.random.default_rng(seed)

    r_grid, r_cdf = _radial_distribution(n, l, z)
    x_grid, x_cdf = _polar_distribution(l, abs(m))
    phi_grid, phi_cdf = _azimuth_distribution(m)

    radii = np.interp(rng.random(count), r_cdf, r_grid)
    cos_theta = np.interp(rng.random(count), x_cdf, x_grid)
    phi = np.interp(rng.random(count), phi_cdf, phi_grid)

    sin_theta = np.sqrt(np.clip(1.0 - cos_theta**2, 0.0, 1.0))
    return np.column_stack(
        (radii * sin_theta * np.cos(phi), radii * sin_theta * np.sin(phi), radii * cos_theta)
    )


def display_scale(n: int, l: int, z: int = 1) -> float:
    """Scene units per a0.

    The 99.6% radius goes from 4.8 a0 (1s) to 124 a0 (7s), too wide a range for one scale
    and a fixed camera. Each orbital is scaled uniformly, so its shape is kept, and its
    drawn size grows with the cube root of its real size: 7s is drawn 3x wider than 1s
    instead of 26x. 3d is drawn with radius 1 and 7s with radius 1.73.
    """
    relative = _radial_extent(n, l, z) / _radial_extent(3, 2, 1)
    return relative ** (1.0 / 3.0) / _radial_extent(n, l, z)


def sample_orbital_cloud(parameters: OrbitalParameters) -> np.ndarray:
    """Return an (N, 6) float32 array: scene position and RGB colour."""
    n, l, m, z = parameters.n, parameters.l, parameters.m, parameters.z
    positions = sample_positions(n, l, m, parameters.particle_count, parameters.seed, z)

    r = np.linalg.norm(positions, axis=1)
    safe_r = np.maximum(r, 1e-12)
    cos_theta = positions[:, 2] / safe_r
    phi = np.arctan2(positions[:, 1], positions[:, 0])
    psi = radial_wavefunction(n, l, r, z) * real_spherical_harmonic(l, m, cos_theta, phi)
    density = psi**2
    # Relative to the 90th percentile rather than the maximum: s states peak sharply at the
    # nucleus, and scaling by that peak would leave the outer shells almost black.
    reference = max(float(np.percentile(density, 90)), 1e-300)
    lightness = np.sqrt(np.clip(density / reference, 0.0, 1.0))

    colors = phase_colors(psi >= 0.0, lightness)
    scene_positions = positions * display_scale(n, l, z)
    return np.column_stack((scene_positions, colors)).astype(np.float32)


# Hue shows the sign of psi (orange-blue is safe for the common colour-vision deficiencies),
# lightness shows |psi|^2. Each row goes from the sparse end to the dense end.
POSITIVE_COLORS = np.array([[0.40, 0.16, 0.02], [1.00, 0.70, 0.32]])
NEGATIVE_COLORS = np.array([[0.04, 0.16, 0.42], [0.42, 0.72, 1.00]])


def phase_colors(positive: np.ndarray, lightness: np.ndarray) -> np.ndarray:
    """RGB per point: orange where psi > 0, blue where psi < 0, brighter where denser."""
    t = lightness[:, None]
    warm = POSITIVE_COLORS[0] + (POSITIVE_COLORS[1] - POSITIVE_COLORS[0]) * t
    cool = NEGATIVE_COLORS[0] + (NEGATIVE_COLORS[1] - NEGATIVE_COLORS[0]) * t
    return np.where(positive[:, None], warm, cool)


def _inverse_cdf_table(grid: np.ndarray, pdf: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    # A tiny floor keeps the CDF strictly increasing, which np.interp needs.
    pdf = pdf / pdf.max() + 1e-15
    cdf = np.concatenate(([0.0], np.cumsum((pdf[1:] + pdf[:-1]) * 0.5 * np.diff(grid))))
    return grid, cdf / cdf[-1]


@lru_cache(maxsize=64)
def _radial_distribution(n: int, l: int, z: int) -> tuple[np.ndarray, np.ndarray]:
    r_max = max(16.0, 8.0 * n * n) / z
    r = np.linspace(0.0, r_max, 8192)
    return _inverse_cdf_table(r, (r * radial_wavefunction(n, l, r, z)) ** 2)


@lru_cache(maxsize=64)
def _radial_extent(n: int, l: int, z: int) -> float:
    """Radius in a0 that contains 99.6% of the probability."""
    r, cdf = _radial_distribution(n, l, z)
    return float(np.interp(0.996, cdf, r))


@lru_cache(maxsize=64)
def _polar_distribution(l: int, abs_m: int) -> tuple[np.ndarray, np.ndarray]:
    x = np.linspace(-1.0, 1.0, 4096)
    return _inverse_cdf_table(x, _associated_legendre(l, abs_m, x) ** 2)


@lru_cache(maxsize=32)
def _azimuth_distribution(m: int) -> tuple[np.ndarray, np.ndarray]:
    phi = np.linspace(0.0, 2.0 * math.pi, 4096)
    if m == 0:
        return _inverse_cdf_table(phi, np.ones_like(phi))
    return _inverse_cdf_table(phi, _azimuthal_factor(m, phi) ** 2)


def _azimuthal_factor(m: int, phi: np.ndarray) -> np.ndarray:
    return np.cos(m * phi) if m > 0 else np.sin(-m * phi)


def _associated_laguerre(order: int, alpha: int, x: np.ndarray) -> np.ndarray:
    if order == 0:
        return np.ones_like(x)
    previous_previous = np.ones_like(x)
    previous = 1.0 + alpha - x
    for k in range(2, order + 1):
        current = ((2 * k - 1 + alpha - x) * previous - (k - 1 + alpha) * previous_previous) / k
        previous_previous = previous
        previous = current
    return previous


def _associated_legendre(l: int, m: int, x: np.ndarray) -> np.ndarray:
    if m < 0 or m > l:
        raise ValueError(f"associated Legendre needs 0 <= m <= l, got l={l}, m={m}")

    p_mm = np.ones_like(x)
    if m > 0:
        root_term = np.sqrt(np.clip(1.0 - x * x, 0.0, 1.0))
        for factor in range(1, m + 1):
            p_mm = p_mm * (-(2 * factor - 1) * root_term)
    if l == m:
        return p_mm

    p_m1m = x * (2 * m + 1) * p_mm
    previous_previous, previous = p_mm, p_m1m
    for current_l in range(m + 2, l + 1):
        current = ((2 * current_l - 1) * x * previous - (current_l + m - 1) * previous_previous) / (
            current_l - m
        )
        previous_previous, previous = previous, current
    return previous

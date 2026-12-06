from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from .orbital_parameters import OrbitalParameters


def sample_orbital_cloud(parameters: OrbitalParameters) -> np.ndarray:
    rng = np.random.default_rng(parameters.seed)
    point_count = parameters.particle_count
    abs_m = abs(parameters.m)

    radial_grid, radial_cdf, radial_pdf = _radial_distribution(parameters.n, parameters.l)
    polar_grid, polar_cdf, polar_pdf = _polar_distribution(parameters.l, abs_m)
    azimuth_grid, azimuth_cdf, azimuth_pdf = _azimuth_distribution(abs_m)

    radii = np.interp(rng.random(point_count), radial_cdf, radial_grid)
    cos_theta = np.interp(rng.random(point_count), polar_cdf, polar_grid)
    phi = np.interp(rng.random(point_count), azimuth_cdf, azimuth_grid)

    if parameters.m < 0 and abs_m > 0:
        phi = np.mod(phi + math.pi / (2.0 * abs_m), 2.0 * math.pi)

    sin_theta = np.sqrt(np.clip(1.0 - cos_theta**2, 0.0, 1.0))

    positions = np.column_stack(
        (
            radii * sin_theta * np.cos(phi),
            radii * sin_theta * np.sin(phi),
            radii * cos_theta,
        )
    )

    radius = np.linalg.norm(positions, axis=1)
    scale = max(float(np.percentile(radius, 99.6)), 1e-6)
    positions = (positions / scale).astype("f4")

    radial_strength = np.interp(radii, radial_grid, radial_pdf)
    polar_strength = np.interp(cos_theta, polar_grid, polar_pdf)
    azimuth_strength = np.interp(phi, azimuth_grid, azimuth_pdf)
    density = radial_strength * polar_strength * azimuth_strength
    density = np.power(density / max(float(density.max()), 1e-6), 0.28)

    radius_norm = np.clip(np.linalg.norm(positions, axis=1), 0.0, 1.8)
    core = np.exp(-(radius_norm**2) * 1.3)
    halo = np.clip(1.0 - np.abs(radius_norm - 0.76) * 1.8, 0.0, 1.0)

    violet = np.array([0.19, 0.06, 0.54], dtype="f4")
    purple = np.array([0.58, 0.18, 0.95], dtype="f4")
    crimson = np.array([0.93, 0.16, 0.34], dtype="f4")
    orange = np.array([1.00, 0.52, 0.12], dtype="f4")
    white = np.array([1.00, 0.97, 0.95], dtype="f4")

    density_mix = density[:, None]
    halo_mix = halo[:, None]
    core_mix = core[:, None]
    warmth = np.clip(0.18 + density * 0.82 + halo * 0.26 - core * 0.10, 0.0, 1.0)[:, None]
    outer = np.clip(1.0 - density * 0.78, 0.0, 1.0)[:, None]

    colors = (
        violet * outer
        + purple * (0.38 + halo_mix * 0.54) * (1.0 - density_mix * 0.44)
        + crimson * (warmth * 0.48 + density_mix * 0.18)
        + orange * (warmth * 0.62 + density_mix * 0.36)
        + white * (core_mix * 0.82 + density_mix * 0.24)
    )
    colors = np.clip(colors, 0.0, 1.0)

    point_weight = np.clip(1.15 + density * 4.6 + core * 1.2, 1.2, 5.8).astype("f4")
    return np.column_stack((positions, colors.astype("f4"), point_weight))


@lru_cache(maxsize=64)
def _radial_distribution(
    n: int, l: int, samples: int = 4096
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    r_max = max(16.0, 8.0 * n * n)
    r = np.linspace(0.0, r_max, samples, dtype=np.float64)
    rho = 2.0 * r / n

    laguerre = _associated_laguerre(n - l - 1, 2 * l + 1, rho)
    radial_wave = np.exp(-rho / 2.0) * np.power(rho, l) * laguerre
    pdf = np.square(radial_wave) * np.square(r) + 1e-18

    pdf /= pdf.max()
    cdf = np.cumsum(pdf)
    cdf /= cdf[-1]
    return r, cdf, pdf


@lru_cache(maxsize=64)
def _polar_distribution(
    l: int, abs_m: int, samples: int = 2048
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x = np.linspace(-1.0, 1.0, samples, dtype=np.float64)
    legendre = _associated_legendre(l, abs_m, x)
    pdf = np.square(legendre) + 1e-18

    pdf /= pdf.max()
    cdf = np.cumsum(pdf)
    cdf /= cdf[-1]
    return x, cdf, pdf


@lru_cache(maxsize=32)
def _azimuth_distribution(
    abs_m: int, samples: int = 2048
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    phi = np.linspace(0.0, 2.0 * math.pi, samples, dtype=np.float64)
    if abs_m == 0:
        pdf = np.ones_like(phi)
    else:
        pdf = np.cos(abs_m * phi) ** 2 + 1e-18

    pdf /= pdf.max()
    cdf = np.cumsum(pdf)
    cdf /= cdf[-1]
    return phi, cdf, pdf


def _associated_laguerre(order: int, alpha: int, x: np.ndarray) -> np.ndarray:
    if order == 0:
        return np.ones_like(x)
    if order == 1:
        return 1.0 + alpha - x

    previous_previous = np.ones_like(x)
    previous = 1.0 + alpha - x
    for current_order in range(2, order + 1):
        current = (
            (2 * current_order - 1 + alpha - x) * previous
            - (current_order - 1 + alpha) * previous_previous
        ) / current_order
        previous_previous = previous
        previous = current
    return previous


def _associated_legendre(l: int, m: int, x: np.ndarray) -> np.ndarray:
    if m < 0 or m > l:
        raise ValueError("Invalid associated Legendre indices")

    p_mm = np.ones_like(x)
    if m > 0:
        root_term = np.sqrt(np.clip(1.0 - x * x, 0.0, 1.0))
        for factor in range(1, m + 1):
            p_mm *= -(2 * factor - 1) * root_term

    if l == m:
        return p_mm

    p_m1m = x * (2 * m + 1) * p_mm
    if l == m + 1:
        return p_m1m

    previous_previous = p_mm
    previous = p_m1m
    for current_l in range(m + 2, l + 1):
        current = ((2 * current_l - 1) * x * previous - (current_l + m - 1) * previous_previous) / (
            current_l - m
        )
        previous_previous = previous
        previous = current
    return previous

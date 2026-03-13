from __future__ import annotations

from math import factorial, pi, sqrt

import numpy as np

from ..config import OrbitalState


def _double_factorial(value: int) -> int:
    if value <= 0:
        return 1
    result = 1
    for factor in range(value, 0, -2):
        result *= factor
    return result


def _associated_laguerre(order: int, alpha: int, x: np.ndarray) -> np.ndarray:
    if order == 0:
        return np.ones_like(x)
    if order == 1:
        return 1.0 + alpha - x

    laguerre_prev = np.ones_like(x)
    laguerre_curr = 1.0 + alpha - x
    for degree in range(2, order + 1):
        laguerre_next = (
            ((2 * degree - 1 + alpha - x) * laguerre_curr)
            - (degree - 1 + alpha) * laguerre_prev
        ) / degree
        laguerre_prev = laguerre_curr
        laguerre_curr = laguerre_next
    return laguerre_curr


def _associated_legendre(l_value: int, m_value: int, x: np.ndarray) -> np.ndarray:
    x_clamped = np.clip(x, -1.0, 1.0)
    legendre_mm = (
        ((-1) ** m_value)
        * _double_factorial(2 * m_value - 1)
        * np.power(np.maximum(0.0, 1.0 - x_clamped * x_clamped), m_value * 0.5)
    )
    if l_value == m_value:
        return legendre_mm

    legendre_m1m = x_clamped * (2 * m_value + 1) * legendre_mm
    if l_value == m_value + 1:
        return legendre_m1m

    legendre_prev = legendre_mm
    legendre_curr = legendre_m1m
    for degree in range(m_value + 2, l_value + 1):
        legendre_next = (
            (2 * degree - 1) * x_clamped * legendre_curr
            - (degree + m_value - 1) * legendre_prev
        ) / (degree - m_value)
        legendre_prev = legendre_curr
        legendre_curr = legendre_next
    return legendre_curr


def _real_spherical_harmonic(
    l_value: int,
    m_value: int,
    cos_theta: np.ndarray,
    phi: np.ndarray,
) -> np.ndarray:
    absolute_m = abs(m_value)
    normalization = sqrt(
        ((2 * l_value + 1) / (4 * pi))
        * factorial(l_value - absolute_m)
        / factorial(l_value + absolute_m)
    )
    legendre = _associated_legendre(l_value, absolute_m, cos_theta)

    if m_value > 0:
        return sqrt(2.0) * normalization * np.cos(absolute_m * phi) * legendre
    if m_value < 0:
        return sqrt(2.0) * normalization * np.sin(absolute_m * phi) * legendre
    return normalization * legendre


def _radial_wavefunction(n_value: int, l_value: int, radius: np.ndarray) -> np.ndarray:
    rho = 2.0 * radius / n_value
    normalization = sqrt(
        (2.0 / n_value) ** 3
        * factorial(n_value - l_value - 1)
        / (2.0 * n_value * factorial(n_value + l_value))
    )
    laguerre = _associated_laguerre(n_value - l_value - 1, 2 * l_value + 1, rho)
    return normalization * np.exp(-rho * 0.5) * np.power(rho, l_value) * laguerre


def hydrogen_density(points: np.ndarray, orbital: OrbitalState) -> np.ndarray:
    orbital = orbital.normalized()
    points64 = np.asarray(points, dtype=np.float64)
    radius = np.linalg.norm(points64, axis=1)
    cos_theta = np.divide(
        points64[:, 2],
        radius,
        out=np.zeros_like(radius),
        where=radius > 1e-12,
    )
    phi = np.arctan2(points64[:, 1], points64[:, 0])

    radial = _radial_wavefunction(orbital.n, orbital.l, radius)
    angular = _real_spherical_harmonic(orbital.l, orbital.m, cos_theta, phi)
    density = np.square(radial * angular)
    return density.astype(np.float32, copy=False)

"""Reference checks of the sampler against closed-form hydrogen results.

All lengths are in Bohr radii (a0). For a hydrogen-like atom with nuclear charge Z:
    <r>   = (3n^2 - l(l+1)) / (2Z)
    <r^2> = n^2 (5n^2 + 1 - 3l(l+1)) / (2Z^2)
and the radial function R_nl has n - l - 1 nodes.
"""

import math

import numpy as np
import pytest

from quantum_orbital_visualizer.orbital_sampler import (
    radial_wavefunction,
    real_spherical_harmonic,
    sample_positions,
)

STATES = [(1, 0), (2, 0), (2, 1), (3, 0), (3, 2), (4, 3), (5, 1), (7, 0)]


def expected_mean_r(n: int, l: int, z: int = 1) -> float:
    return (3 * n * n - l * (l + 1)) / (2 * z)


def expected_mean_r2(n: int, l: int, z: int = 1) -> float:
    return n * n * (5 * n * n + 1 - 3 * l * (l + 1)) / (2 * z * z)


@pytest.mark.parametrize(("n", "l"), STATES)
def test_mean_radius_matches_closed_form(n: int, l: int) -> None:
    positions = sample_positions(n, l, 0, count=200_000, seed=1)
    r = np.linalg.norm(positions, axis=1)
    assert r.mean() == pytest.approx(expected_mean_r(n, l), rel=0.01)


@pytest.mark.parametrize(("n", "l"), STATES)
def test_mean_square_radius_matches_closed_form(n: int, l: int) -> None:
    positions = sample_positions(n, l, 0, count=200_000, seed=2)
    r2 = np.sum(positions**2, axis=1)
    assert r2.mean() == pytest.approx(expected_mean_r2(n, l), rel=0.02)


@pytest.mark.parametrize(("n", "l"), STATES)
def test_radial_function_is_normalised(n: int, l: int) -> None:
    r = np.linspace(0.0, 60.0 * n * n, 400_001)
    density = radial_wavefunction(n, l, r) ** 2 * r**2
    assert np.trapezoid(density, r) == pytest.approx(1.0, abs=1e-6)


@pytest.mark.parametrize(("n", "l"), STATES)
def test_radial_function_has_n_minus_l_minus_1_nodes(n: int, l: int) -> None:
    r = np.linspace(1e-6, 60.0 * n * n, 200_001)
    values = radial_wavefunction(n, l, r)
    # Ignore the far tail, where the function is below float noise.
    values = values[np.abs(values) > 1e-12 * np.abs(values).max()]
    sign_changes = np.count_nonzero(np.diff(np.sign(values)) != 0)
    assert sign_changes == n - l - 1


def test_radial_function_matches_textbook_2s() -> None:
    r = np.linspace(0.0, 20.0, 50)
    textbook = (1.0 / (2.0 * math.sqrt(2.0))) * (2.0 - r) * np.exp(-r / 2.0)
    np.testing.assert_allclose(radial_wavefunction(2, 0, r), textbook, atol=1e-12)


def test_samples_avoid_the_radial_node_of_3s() -> None:
    # R_30 has nodes at r = (9 - 3*sqrt(3))/2 and (9 + 3*sqrt(3))/2 a0.
    positions = sample_positions(3, 0, 0, count=300_000, seed=3)
    r = np.linalg.norm(positions, axis=1)
    node = (9.0 + 3.0 * math.sqrt(3.0)) / 2.0
    near_node = np.count_nonzero(np.abs(r - node) < 0.25)
    near_peak = np.count_nonzero(np.abs(r - 13.07) < 0.25)  # outer maximum of r^2 R^2
    assert near_node < 0.05 * near_peak


def test_nuclear_charge_shrinks_the_orbital_by_z() -> None:
    positions = sample_positions(2, 1, 0, count=200_000, seed=4, z=3)
    r = np.linalg.norm(positions, axis=1)
    assert r.mean() == pytest.approx(expected_mean_r(2, 1, z=3), rel=0.01)


ANGULAR_STATES = [(l, m) for l in range(5) for m in range(-l, l + 1)]


def _sphere_grid(points: int = 801):
    cos_theta = np.linspace(-1.0, 1.0, points)
    phi = np.linspace(0.0, 2.0 * math.pi, 2 * points - 1)
    return np.meshgrid(cos_theta, phi, indexing="ij")


def _integrate_sphere(values, cos_theta, phi) -> float:
    inner = np.trapezoid(values, phi[0, :], axis=1)
    return float(np.trapezoid(inner, cos_theta[:, 0]))


@pytest.mark.parametrize(("l", "m"), ANGULAR_STATES)
def test_real_spherical_harmonic_is_normalised(l: int, m: int) -> None:
    cos_theta, phi = _sphere_grid()
    y = real_spherical_harmonic(l, m, cos_theta, phi)
    assert _integrate_sphere(y**2, cos_theta, phi) == pytest.approx(1.0, abs=1e-4)


def test_real_spherical_harmonics_are_orthogonal() -> None:
    cos_theta, phi = _sphere_grid(401)
    pairs = [((1, 0), (2, 0)), ((2, 1), (2, -1)), ((3, 2), (3, -2)), ((2, 2), (4, 2))]
    for (l1, m1), (l2, m2) in pairs:
        product = real_spherical_harmonic(l1, m1, cos_theta, phi) * real_spherical_harmonic(
            l2, m2, cos_theta, phi
        )
        assert _integrate_sphere(product, cos_theta, phi) == pytest.approx(0.0, abs=1e-4)


def test_real_spherical_harmonics_match_closed_forms() -> None:
    cos_theta, phi = _sphere_grid(51)
    sin_theta = np.sqrt(1.0 - cos_theta**2)
    cases = {
        (0, 0): np.full_like(cos_theta, math.sqrt(1.0 / (4.0 * math.pi))),
        (1, 0): math.sqrt(3.0 / (4.0 * math.pi)) * cos_theta,
        (1, 1): math.sqrt(3.0 / (4.0 * math.pi)) * sin_theta * np.cos(phi),
        (1, -1): math.sqrt(3.0 / (4.0 * math.pi)) * sin_theta * np.sin(phi),
        (2, 0): math.sqrt(5.0 / (16.0 * math.pi)) * (3.0 * cos_theta**2 - 1.0),
        (2, 1): math.sqrt(15.0 / (4.0 * math.pi)) * sin_theta * cos_theta * np.cos(phi),
        (2, -2): math.sqrt(15.0 / (16.0 * math.pi)) * sin_theta**2 * np.sin(2.0 * phi),
        (2, 2): math.sqrt(15.0 / (16.0 * math.pi)) * sin_theta**2 * np.cos(2.0 * phi),
        (3, 1): math.sqrt(21.0 / (32.0 * math.pi))
        * sin_theta
        * (5.0 * cos_theta**2 - 1.0)
        * np.cos(phi),
    }
    for (l, m), expected in cases.items():
        # Without the Condon-Shortley phase, as in chemistry tables: p_x is positive along +x.
        actual = real_spherical_harmonic(l, m, cos_theta, phi)
        assert np.allclose(actual, expected, atol=1e-12), (l, m)


@pytest.mark.parametrize(
    ("m", "axis"),
    [(0, 2), (1, 0), (-1, 1)],  # p_z, p_x, p_y
)
def test_p_orbitals_point_along_their_axis(m: int, axis: int) -> None:
    positions = sample_positions(2, 1, m, count=200_000, seed=5)
    direction = positions / np.linalg.norm(positions, axis=1, keepdims=True)
    # For p orbitals <(x_axis / r)^2> = 3/5 along the lobe axis, 1/5 across it.
    second_moments = np.mean(direction**2, axis=0)
    assert second_moments[axis] == pytest.approx(0.6, abs=0.01)
    others = [i for i in range(3) if i != axis]
    assert second_moments[others] == pytest.approx([0.2, 0.2], abs=0.01)


def test_d_xy_and_d_x2_y2_are_rotated_by_45_degrees() -> None:
    # d_xy ~ sin(2 phi): lobes on the diagonals, <sin^2(2 phi)> = 3/4.
    # d_x2-y2 ~ cos(2 phi): lobes on the axes, <sin^2(2 phi)> = 1/4.
    def mean_sin2_2phi(m: int) -> float:
        p = sample_positions(3, 2, m, count=200_000, seed=6)
        phi = np.arctan2(p[:, 1], p[:, 0])
        return float(np.mean(np.sin(2.0 * phi) ** 2))

    assert mean_sin2_2phi(-2) == pytest.approx(0.75, abs=0.01)
    assert mean_sin2_2phi(2) == pytest.approx(0.25, abs=0.01)

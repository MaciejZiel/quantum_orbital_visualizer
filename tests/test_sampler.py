import numpy as np
import pytest

from quantum_orbital_visualizer.orbital_parameters import OrbitalParameters
from quantum_orbital_visualizer.orbital_sampler import (
    mean_radius,
    orbital_label,
    sample_orbital_cloud,
    sample_positions,
    validate_quantum_numbers,
)


@pytest.mark.parametrize(
    ("n", "l", "m", "message"),
    [
        (0, 0, 0, "n must be at least 1"),
        (3, 3, 0, "l must be between 0 and n - 1 (0..2), got 3"),
        (2, -1, 0, "l must be between 0 and n - 1 (0..1), got -1"),
        (3, 1, 2, "m must be between -l and l (-1..1), got 2"),
        (3, 2, -3, "m must be between -l and l (-2..2), got -3"),
    ],
)
def test_invalid_quantum_numbers_are_rejected(n: int, l: int, m: int, message: str) -> None:
    with pytest.raises(ValueError, match=message.replace("(", r"\(").replace(")", r"\)")):
        validate_quantum_numbers(n, l, m)


def test_nuclear_charge_must_be_positive() -> None:
    with pytest.raises(ValueError, match="Z must be at least 1"):
        validate_quantum_numbers(1, 0, 0, z=0)


def test_l_equal_to_n_is_not_sampled_silently() -> None:
    with pytest.raises(ValueError, match="l must be between"):
        sample_orbital_cloud(OrbitalParameters(n=2, l=2, m=0))


def test_m_larger_than_l_is_rejected_by_the_cloud_sampler() -> None:
    with pytest.raises(ValueError, match="m must be between"):
        sample_orbital_cloud(OrbitalParameters(n=3, l=1, m=-2))


def test_cloud_has_position_and_colour_columns() -> None:
    cloud = sample_orbital_cloud(OrbitalParameters(particle_count=5_000))
    assert cloud.shape == (5_000, 6)
    assert cloud.dtype == np.float32
    assert np.all((cloud[:, 3:6] >= 0.0) & (cloud[:, 3:6] <= 1.0))


def test_same_seed_gives_the_same_cloud() -> None:
    parameters = OrbitalParameters(n=4, l=2, m=-1, seed=11, particle_count=20_000)
    first = sample_orbital_cloud(parameters)
    np.testing.assert_array_equal(first, sample_orbital_cloud(parameters))


def test_different_seeds_give_different_clouds() -> None:
    a = sample_positions(3, 1, 0, count=1_000, seed=1)
    b = sample_positions(3, 1, 0, count=1_000, seed=2)
    assert not np.allclose(a, b)


def _d_yz_density(positions: np.ndarray) -> np.ndarray:
    # 3d, m = -1 real orbital: psi ~ y z exp(-r/3), written out independently of the sampler.
    x, y, z = positions.T
    r = np.sqrt(x * x + y * y + z * z)
    return (y * z) ** 2 * np.exp(-2.0 * r / 3.0)


def _d_xz_density(positions: np.ndarray) -> np.ndarray:
    x, y, z = positions.T
    r = np.sqrt(x * x + y * y + z * z)
    return (x * z) ** 2 * np.exp(-2.0 * r / 3.0)


def _rank_correlation(a: np.ndarray, b: np.ndarray) -> float:
    rank_a = np.argsort(np.argsort(a))
    rank_b = np.argsort(np.argsort(b))
    return float(np.corrcoef(rank_a, rank_b)[0, 1])


@pytest.mark.parametrize(("m", "reference"), [(1, _d_xz_density), (-1, _d_yz_density)])
def test_lightness_follows_density_for_positive_and_negative_m(m, reference) -> None:
    parameters = OrbitalParameters(n=3, l=2, m=m, seed=3, particle_count=30_000)
    cloud = sample_orbital_cloud(parameters)
    positions = sample_positions(3, 2, m, count=30_000, seed=3)
    luminance = cloud[:, 3:6] @ np.array([0.2126, 0.7152, 0.0722])
    density = reference(positions)
    assert _rank_correlation(luminance, density) > 0.5


def _display_extent(n: int, l: int, z: int = 1) -> float:
    cloud = sample_orbital_cloud(OrbitalParameters(n=n, l=l, m=0, z=z, particle_count=40_000))
    return float(np.percentile(np.linalg.norm(cloud[:, :3], axis=1), 99))


def test_larger_orbitals_are_drawn_larger() -> None:
    extents = [_display_extent(n, 0) for n in range(1, 8)]
    assert extents == sorted(extents)
    assert extents[-1] > 2.5 * extents[0]


def test_higher_nuclear_charge_is_drawn_smaller() -> None:
    assert _display_extent(2, 1, z=2) < 0.8 * _display_extent(2, 1, z=1)


def test_display_size_does_not_depend_on_the_seed() -> None:
    a = sample_orbital_cloud(OrbitalParameters(n=2, l=0, m=0, seed=1, particle_count=10_000))
    b = sample_orbital_cloud(OrbitalParameters(n=2, l=0, m=0, seed=2, particle_count=10_000))
    median_a = np.median(np.linalg.norm(a[:, :3], axis=1))
    median_b = np.median(np.linalg.norm(b[:, :3], axis=1))
    ratio = median_a / median_b
    assert ratio == pytest.approx(1.0, abs=0.02)


def test_mean_radius_uses_the_closed_form() -> None:
    assert mean_radius(1, 0) == 1.5
    assert mean_radius(3, 2) == 10.5
    assert mean_radius(2, 1, z=2) == 2.5


@pytest.mark.parametrize(
    ("n", "l", "m", "label"),
    [
        (1, 0, 0, "1s"),
        (2, 1, 0, "2p z"),
        (2, 1, 1, "2p x"),
        (2, 1, -1, "2p y"),
        (3, 2, 0, "3d z²"),
        (3, 2, 1, "3d xz"),
        (3, 2, -1, "3d yz"),
        (3, 2, 2, "3d x²−y²"),
        (3, 2, -2, "3d xy"),
        (4, 3, 0, "4f z³"),
        (4, 3, 2, "4f m=2"),
        (6, 5, -3, "6h m=−3"),
    ],
)
def test_orbital_label(n: int, l: int, m: int, label: str) -> None:
    assert orbital_label(n, l, m) == label


def _is_warm(colors: np.ndarray) -> np.ndarray:
    return colors[:, 0] > colors[:, 2]


@pytest.mark.parametrize(
    ("m", "sign_of_psi"), [(1, lambda x, y, z: x * z), (-1, lambda x, y, z: y * z)]
)
def test_hue_shows_the_sign_of_psi(m, sign_of_psi) -> None:
    cloud = sample_orbital_cloud(OrbitalParameters(n=3, l=2, m=m, seed=4, particle_count=20_000))
    x, y, z = cloud[:, :3].T
    positive = sign_of_psi(x, y, z) > 0
    warm = _is_warm(cloud[:, 3:6])
    assert np.all(warm[positive])
    assert not np.any(warm[~positive])


def test_2s_changes_colour_across_its_radial_node() -> None:
    # R_20 ~ (2 - r) exp(-r/2): positive inside r = 2 a0, negative outside.
    cloud = sample_orbital_cloud(OrbitalParameters(n=2, l=0, m=0, seed=5, particle_count=20_000))
    positions = sample_positions(2, 0, 0, count=20_000, seed=5)
    r = np.linalg.norm(positions, axis=1)
    warm = _is_warm(cloud[:, 3:6])
    assert np.all(warm[r < 1.95])
    assert not np.any(warm[r > 2.05])

import math

import numpy as np
import pytest

from quantum_orbital_visualizer.camera import START_ZOOM, OrbitCamera


def test_origin_projects_to_the_centre_without_pan() -> None:
    camera = OrbitCamera()
    xy, visible, _ = camera.project(np.zeros((1, 3)), 800, 600)
    assert visible[0]
    assert xy[0] == pytest.approx([400.0, 300.0])


def test_physics_z_axis_points_up_on_screen() -> None:
    camera = OrbitCamera(yaw=0.0, pitch=0.0)
    xy, _, _ = camera.project(np.array([[0.0, 0.0, 0.5]]), 800, 600)
    assert xy[0, 0] == pytest.approx(400.0)
    assert xy[0, 1] < 300.0


def test_pan_moves_the_origin_with_the_cloud() -> None:
    camera = OrbitCamera()
    camera.pan_by(120, -80)
    origin_xy, _, _ = camera.project(np.zeros((1, 3)), 800, 600)
    ring = np.array([[0.4, 0.0, 0.0], [-0.4, 0.0, 0.0], [0.0, 0.4, 0.0], [0.0, -0.4, 0.0]])
    ring = np.vstack([ring, ring[:, [2, 0, 1]], ring[:, [1, 2, 0]]])
    ring_xy, _, _ = camera.project(ring, 800, 600)
    # A symmetric cloud stays centred on the nucleus (perspective adds a small skew).
    assert ring_xy.mean(axis=0) == pytest.approx(origin_xy[0], abs=3.0)
    assert origin_xy[0, 0] > 400.0
    assert origin_xy[0, 1] < 300.0  # dragging up moves the view up


def test_zoom_is_clamped_and_changes_distance() -> None:
    camera = OrbitCamera()
    camera.set_zoom(10.0)
    assert camera.zoom == 2.0
    near = camera.distance
    camera.set_zoom(0.01)
    assert camera.zoom == 0.2
    assert camera.distance > near


def test_orbit_clamps_pitch() -> None:
    camera = OrbitCamera()
    camera.orbit_by(0, 10_000)
    assert camera.pitch == pytest.approx(1.35)


def test_points_behind_the_camera_are_not_visible() -> None:
    camera = OrbitCamera(yaw=0.0, pitch=0.0)
    camera.set_zoom(1.0)
    behind = np.array([[0.0, -(camera.distance + 1.0), 0.0]])  # physics -y is toward the viewer
    _, visible, _ = camera.project(behind, 800, 600)
    assert not visible[0]


def test_reset_restores_the_start_view() -> None:
    camera = OrbitCamera()
    start = (camera.yaw, camera.pitch, camera.pan_x, camera.pan_y)
    camera.orbit_by(50, 20)
    camera.pan_by(10, 10)
    camera.reset()
    camera.set_zoom(0.5)
    camera.reset()
    assert (camera.yaw, camera.pitch, camera.pan_x, camera.pan_y) == start
    assert camera.zoom == START_ZOOM


def test_matrices_are_float32_and_4x4() -> None:
    camera = OrbitCamera()
    for matrix in (camera.model_matrix(), camera.view_matrix(), camera.projection_matrix(4, 3)):
        assert matrix.shape == (4, 4)
        assert matrix.dtype == np.float32
    assert math.isfinite(float(camera.projection_matrix(0, 0)[0, 0]))


def test_largest_orbital_fits_the_starting_view() -> None:
    from quantum_orbital_visualizer.orbital_sampler import _radial_extent, display_scale

    radius = _radial_extent(7, 0, 1) * display_scale(7, 0, 1)
    camera = OrbitCamera(yaw=0.0, pitch=0.0)
    edge = np.array([[0.0, 0.0, radius], [0.0, 0.0, -radius]])
    xy, _, _ = camera.project(edge, 800, 600)
    assert np.all((xy[:, 1] >= 0) & (xy[:, 1] <= 600))


def test_fast_wheel_zoom_out_does_not_jump_to_the_minimum() -> None:
    camera = OrbitCamera()
    camera.zoom_by_wheel(-20)  # a fast trackpad flick can report many steps at once
    assert camera.zoom == pytest.approx(START_ZOOM * math.exp(-20 * 0.08))
    assert camera.zoom > 0.2


def test_wheel_in_and_out_returns_to_the_same_zoom() -> None:
    camera = OrbitCamera()
    camera.zoom_by_wheel(3)
    camera.zoom_by_wheel(-3)
    assert camera.zoom == pytest.approx(START_ZOOM)

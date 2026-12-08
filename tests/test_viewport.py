from dataclasses import replace

import numpy as np
import pytest

from quantum_orbital_visualizer import viewport_widget
from quantum_orbital_visualizer.orbital_parameters import OrbitalParameters
from quantum_orbital_visualizer.renderer_widget import OrbitalRendererWidget
from quantum_orbital_visualizer.viewport_widget import (
    SOFTWARE_POINT_LIMIT,
    OrbitalViewport,
    SoftwareOrbitalWidget,
    choose_backend,
)


@pytest.fixture
def software(qtbot):
    widget = SoftwareOrbitalWidget()
    qtbot.addWidget(widget)
    return widget


def test_animation_timer_runs_only_while_rotating_and_visible(software, qtbot) -> None:
    software.set_auto_rotate(True)
    assert not software.animation_active()  # not shown yet
    software.show()
    qtbot.waitExposed(software)
    assert software.animation_active()
    software.set_auto_rotate(False)
    assert not software.animation_active()
    software.set_auto_rotate(True)
    software.hide()
    assert not software.animation_active()


def test_gl_widget_does_not_animate_while_hidden(qtbot) -> None:
    widget = OrbitalRendererWidget()
    qtbot.addWidget(widget)
    widget.set_auto_rotate(True)
    assert not widget.animation_active()


def _one_point_at_origin() -> np.ndarray:
    return np.array([[0.0, 0.0, 0.0, 1.0, 0.9, 0.8]], dtype=np.float32)


def test_nucleus_stays_on_the_cloud_origin_after_pan_and_zoom(software) -> None:
    software.set_cloud(_one_point_at_origin())
    software.camera.pan_by(150, 90)
    software.set_zoom_multiplier(1.8)
    image = software.render_image(400, 300)
    background = image[0, 0].max()
    lit_y, lit_x = np.nonzero(image.max(axis=2) > background + 0.02)
    (origin_x, origin_y), *_ = software.camera.project(np.zeros((1, 3)), 400, 300)[0]
    assert lit_x.size > 0
    assert np.all(np.abs(lit_x - origin_x) <= 3)
    assert np.all(np.abs(lit_y - origin_y) <= 3)


def _test_cloud() -> np.ndarray:
    from quantum_orbital_visualizer.orbital_sampler import sample_orbital_cloud

    return sample_orbital_cloud(OrbitalParameters(n=2, l=1, m=0, particle_count=4_000))


def _light_above_background(image: np.ndarray) -> float:
    return float(np.clip(image - image[0, 0], 0.0, None).sum())


def test_glow_brightens_the_software_image(software) -> None:
    software.set_cloud(_test_cloud())
    software.set_shading(glow=0.1, contrast=0.5)
    dim = _light_above_background(software.render_image(320, 240))
    software.set_shading(glow=0.9, contrast=0.5)
    bright = _light_above_background(software.render_image(320, 240))
    assert bright > dim * 1.2


def test_contrast_changes_the_software_image(software) -> None:
    software.set_cloud(_test_cloud())
    software.set_shading(glow=0.5, contrast=0.1)
    low = software.render_image(320, 240)
    software.set_shading(glow=0.5, contrast=0.9)
    high = software.render_image(320, 240)
    assert not np.allclose(low, high)


def test_software_widget_keeps_at_most_its_point_limit(software) -> None:
    cloud = np.zeros((SOFTWARE_POINT_LIMIT * 3, 6), dtype=np.float32)
    software.set_cloud(cloud)
    assert software.point_count() == SOFTWARE_POINT_LIMIT


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({}, "gl"),
        ({"QT_QPA_PLATFORM": "wayland"}, "gl"),
        ({"QOV_FORCE_SOFTWARE": "1"}, "software"),
        ({"QT_QPA_PLATFORM": "offscreen"}, "software"),
        ({"QT_QPA_PLATFORM": "minimal"}, "software"),
    ],
)
def test_choose_backend(env, expected) -> None:
    assert choose_backend(env) == expected


@pytest.fixture
def sample_calls(monkeypatch):
    calls = []
    real = viewport_widget.sample_orbital_cloud

    def counting(parameters):
        calls.append(parameters)
        return real(parameters)

    monkeypatch.setattr(viewport_widget, "sample_orbital_cloud", counting)
    return calls


def test_software_viewport_samples_once_and_only_the_points_it_draws(qtbot, sample_calls) -> None:
    viewport = OrbitalViewport()
    qtbot.addWidget(viewport)
    assert viewport.backend == "software"
    assert len(sample_calls) == 1
    assert sample_calls[0].particle_count == SOFTWARE_POINT_LIMIT

    parameters = OrbitalParameters(n=4, l=3, m=0)
    viewport.apply_parameters(parameters)
    assert len(sample_calls) == 2

    viewport.apply_parameters(replace(parameters, glow=0.2, contrast=0.9))
    assert len(sample_calls) == 2


def test_failed_gl_falls_back_to_software_and_says_why(qtbot, sample_calls) -> None:
    viewport = OrbitalViewport(backend="gl")
    qtbot.addWidget(viewport)
    descriptions = []
    viewport.renderer_changed.connect(lambda text, detail: descriptions.append((text, detail)))
    viewport.apply_parameters(OrbitalParameters(n=2, l=1, m=0))
    assert viewport.backend == "gl"
    assert sample_calls[-1].particle_count == 120_000

    viewport._gl_widget.rendering_failed.emit("no GL 3.3 context")

    assert viewport.backend == "software"
    assert viewport._software_widget.point_count() == SOFTWARE_POINT_LIMIT
    text, detail = descriptions[-1]
    assert text == "Software · 12k of 120k points"
    assert "no GL 3.3 context" in detail


class _FakeBuffer:
    def __init__(self) -> None:
        self.released = False

    def release(self) -> None:
        self.released = True


class _FakeContext:
    def buffer(self, data):
        return _FakeBuffer()

    def vertex_array(self, program, content):
        return _FakeBuffer()


def test_gl_widget_releases_the_previous_buffers(qtbot) -> None:
    widget = OrbitalRendererWidget()
    qtbot.addWidget(widget)
    widget._ctx = _FakeContext()
    widget._program = object()
    widget.makeCurrent = lambda: None
    widget.doneCurrent = lambda: None

    widget.set_cloud(_one_point_at_origin())
    first_vbo, first_vao = widget._vbo, widget._vao
    widget.set_cloud(_one_point_at_origin())

    assert first_vbo.released and first_vao.released
    assert not widget._vbo.released


def _cloud(n: int, l: int, count: int) -> np.ndarray:
    from quantum_orbital_visualizer.orbital_sampler import sample_orbital_cloud

    return sample_orbital_cloud(OrbitalParameters(n=n, l=l, m=0, particle_count=count))


def test_peak_density_is_higher_for_compact_orbitals() -> None:
    from quantum_orbital_visualizer.exposure import peak_surface_density

    assert peak_surface_density(_cloud(1, 0, 20_000)) > 4 * peak_surface_density(
        _cloud(7, 0, 20_000)
    )


@pytest.mark.parametrize("state", [(1, 0), (3, 2), (7, 0)])
def test_peak_density_per_point_does_not_depend_on_the_point_count(state) -> None:
    from quantum_orbital_visualizer.exposure import peak_surface_density

    # The software renderer always draws 12k points; GL defaults to 120k. A fixed cell read
    # 7s about 50% high at 12k; what is left is seed noise in its sparse core (+-30%).
    few = peak_surface_density(_cloud(*state, 12_000)) / 12_000
    many = peak_surface_density(_cloud(*state, 120_000)) / 120_000
    assert few == pytest.approx(many, rel=0.3)


@pytest.mark.parametrize("state", [(1, 0), (3, 2), (7, 0)])
def test_software_peaks_are_bright_but_not_clipped(software, state) -> None:
    software.set_cloud(_cloud(*state, SOFTWARE_POINT_LIMIT))
    image = software.render_image(480, 360)
    peak = float(np.percentile(image.max(axis=2), 99.9))
    assert 0.55 < peak < 0.97


def test_gl_label_is_short_and_names_the_gpu_in_the_detail(qtbot) -> None:
    viewport = OrbitalViewport(backend="gl")
    qtbot.addWidget(viewport)
    viewport._gl_widget.rendering_ready.emit("Mesa Intel(R) Iris(R) Xe Graphics")
    text, detail = viewport.description()
    assert text == "OpenGL · 120k points"
    assert "Iris" in detail


def test_lost_release_does_not_leave_the_camera_dragging(software, qtbot) -> None:
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    software.show()
    qtbot.waitExposed(software)
    qtbot.mousePress(software, Qt.MouseButton.LeftButton, pos=QPoint(200, 200))
    yaw = software.camera.yaw
    # The release went to another window (e.g. a popup grabbed the mouse).
    move = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(260, 200),
        software.mapToGlobal(QPointF(260, 200)),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(software, move)
    assert software.camera.yaw == yaw
    assert not software.is_dragging()


def test_gl_watchdog_starts_at_the_first_paint_not_at_show(qtbot) -> None:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QPaintEvent, QShowEvent

    viewport = OrbitalViewport(backend="gl")
    qtbot.addWidget(viewport)
    viewport.showEvent(QShowEvent())
    assert not viewport._gl_watchdog.isActive()
    viewport.eventFilter(viewport._gl_widget, QPaintEvent(QRect(0, 0, 10, 10)))
    assert viewport._gl_watchdog.isActive()


def test_software_viewport_skips_resampling_beyond_its_point_limit(qtbot, sample_calls) -> None:
    viewport = OrbitalViewport()
    qtbot.addWidget(viewport)
    viewport.apply_parameters(OrbitalParameters(particle_count=50_000))
    viewport.apply_parameters(OrbitalParameters(particle_count=60_000))
    assert len(sample_calls) == 1


def test_minimised_window_stops_the_animation(software, qtbot) -> None:
    software.set_auto_rotate(True)
    software.show()
    qtbot.waitExposed(software)
    software.showMinimized()
    qtbot.waitUntil(lambda: software.isMinimized(), timeout=1000)
    assert not software.animation_active()
    software.showNormal()
    qtbot.waitUntil(lambda: software.animation_active(), timeout=1000)


def test_second_button_does_not_hijack_or_end_a_drag(software, qtbot) -> None:
    from PySide6.QtCore import QPoint, Qt

    software.show()
    qtbot.waitExposed(software)
    start = QPoint(200, 200)
    qtbot.mousePress(software, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mousePress(software, Qt.MouseButton.RightButton, pos=start)
    qtbot.mouseRelease(software, Qt.MouseButton.RightButton, pos=start)
    yaw = software.camera.yaw
    pan = (software.camera.pan_x, software.camera.pan_y)
    qtbot.mouseMove(software, QPoint(260, 200))
    assert software.camera.yaw > yaw
    assert (software.camera.pan_x, software.camera.pan_y) == pan
    qtbot.mouseRelease(software, Qt.MouseButton.LeftButton, pos=QPoint(260, 200))
    assert not software.is_dragging()

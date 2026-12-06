from __future__ import annotations

import math
import os
from collections.abc import Mapping
from dataclasses import replace

import numpy as np
from PySide6.QtCore import QEvent, QTimer, Signal
from PySide6.QtGui import QImage, QPainter, QPaintEvent
from PySide6.QtWidgets import QStackedLayout, QWidget

from .camera import FIELD_OF_VIEW, OrbitCamera
from .exposure import peak_surface_density
from .interaction import OrbitInteraction
from .orbital_parameters import OrbitalParameters
from .orbital_sampler import sample_orbital_cloud
from .renderer_widget import OrbitalRendererWidget

# The NumPy rasteriser redraws every point on the CPU each frame; 12k points take about
# 30 ms at the reduced resolution used while the view moves.
SOFTWARE_POINT_LIMIT = 12_000
_HEADLESS_PLATFORMS = {"offscreen", "minimal", "minimalegl", "linuxfb", "vnc"}
_BACKGROUND = np.array([0.043, 0.047, 0.055], dtype=np.float32)
_NUCLEUS_COLOR = np.array([1.0, 0.97, 0.95], dtype=np.float32)
# 3x3 splat kernel: (dx, dy, weight) per neighbour pixel.
_KERNEL_DX = np.array([0, -1, 1, 0, 0, -1, -1, 1, 1])
_KERNEL_DY = np.array([0, 0, 0, -1, 1, -1, 1, -1, 1])
_KERNEL_WEIGHT = np.array([0.72, 0.30, 0.30, 0.30, 0.30, 0.16, 0.16, 0.16, 0.16])
# Accumulated light aimed for at the cloud's peak density, before the 1 - exp(-x) curve.
SOFTWARE_EXPOSURE = 1.8
# Cap per point, so a lone point in a sparse area cannot saturate its pixel.
_MAX_POINT_ENERGY = 0.9


def choose_backend(env: Mapping[str, str]) -> str:
    """OpenGL unless software is forced or the Qt platform has no windowing GL."""
    if env.get("QOV_FORCE_SOFTWARE", "").lower() in {"1", "true", "yes"}:
        return "software"
    if env.get("QT_QPA_PLATFORM", "").lower() in _HEADLESS_PLATFORMS:
        return "software"
    return "gl"


class SoftwareOrbitalWidget(OrbitInteraction, QWidget):
    """Fallback renderer: splats up to SOFTWARE_POINT_LIMIT points into a NumPy image."""

    zoom_changed = Signal(float)

    def __init__(self, parent: QWidget | None = None, camera: OrbitCamera | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("viewportSoftware")
        self._init_interaction(camera, frame_interval_ms=33)
        self._cloud = np.zeros((0, 6), dtype=np.float32)
        self._peak_density = 1.0
        self._glow = 0.72
        self._contrast = 0.58
        self._frame: QImage | None = None
        self._frame_dirty = True

    def set_cloud(self, cloud: np.ndarray) -> None:
        self._cloud = cloud[:SOFTWARE_POINT_LIMIT]
        self._peak_density = peak_surface_density(self._cloud)
        self._camera_moved()

    def point_count(self) -> int:
        return len(self._cloud)

    def set_shading(self, glow: float, contrast: float) -> None:
        self._glow = glow
        self._contrast = contrast
        self._camera_moved()

    def paintEvent(self, event: QPaintEvent) -> None:
        # Render at reduced resolution while the view moves, sharper when it is still.
        scale = 0.45 if (self.animation_active() or self.is_dragging()) else 0.75
        width = max(320, int(self.width() * scale))
        height = max(240, int(self.height() * scale))
        frame = self._frame
        if self._frame_dirty or frame is None or frame.size().toTuple() != (width, height):
            rgb = self.render_image(width, height)
            rgba = np.empty((height, width, 4), dtype=np.uint8)
            rgba[..., :3] = (rgb * 255.0).astype(np.uint8)
            rgba[..., 3] = 255
            frame = QImage(rgba.data, width, height, width * 4, QImage.Format.Format_RGBA8888)
            self._frame = frame.copy()
            self._frame_dirty = False

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(self.rect(), self._frame)
        painter.end()

    def render_image(self, width: int, height: int) -> np.ndarray:
        """Return an (height, width, 3) float32 RGB image in [0, 1]."""
        accum = np.zeros((height, width, 3), dtype=np.float32)

        if len(self._cloud):
            xy, visible, _ = self.camera.project(self._cloud[:, :3], width, height)
            # Points per pixel at the peak is peak_density / pixels_per_unit^2; the kernel
            # spreads each point's energy with a total weight of _KERNEL_WEIGHT.sum().
            pixels_per_unit = height / 2.0 / math.tan(FIELD_OF_VIEW / 2.0) / self.camera.distance
            energy = SOFTWARE_EXPOSURE * pixels_per_unit**2
            energy /= self._peak_density * _KERNEL_WEIGHT.sum()
            energy = np.full(int(visible.sum()), min(energy, _MAX_POINT_ENERGY))
            self._splat(accum, xy[visible], self._cloud[visible, 3:6], energy)

        nucleus_xy, nucleus_visible, _ = self.camera.project(np.zeros((1, 3)), width, height)
        if nucleus_visible[0]:
            self._splat(accum, nucleus_xy, _NUCLEUS_COLOR[None, :], np.array([0.55]))

        exposure = 0.6 + 0.55 * self._glow
        light = 1.0 - np.exp(-accum * exposure)
        gamma = 1.2 - 0.42 * self._contrast  # same curve as the fragment shader
        return np.power(np.clip(_BACKGROUND + light, 0.0, 1.0), gamma).astype(np.float32)

    @staticmethod
    def _splat(accum: np.ndarray, xy: np.ndarray, colors: np.ndarray, energy: np.ndarray) -> None:
        """Add points to an (height, width, 3) image, each spread over a 3x3 kernel."""
        height, width, _ = accum.shape
        pixel_x = np.rint(xy[:, 0]).astype(np.int64)[None, :] + _KERNEL_DX[:, None]
        pixel_y = np.rint(xy[:, 1]).astype(np.int64)[None, :] + _KERNEL_DY[:, None]
        inside = (pixel_x >= 0) & (pixel_x < width) & (pixel_y >= 0) & (pixel_y < height)
        if not np.any(inside):
            return
        index = (pixel_y * width + pixel_x)[inside]
        weight = (_KERNEL_WEIGHT[:, None] * energy[None, :])[inside]
        point = np.broadcast_to(np.arange(len(energy)), inside.shape)[inside]
        flat = accum.reshape(-1, 3)
        for channel in range(3):
            flat[:, channel] += np.bincount(
                index, weights=weight * colors[point, channel], minlength=len(flat)
            )

    def _camera_moved(self) -> None:
        self._frame_dirty = True
        self.update()


class OrbitalViewport(QWidget):
    """Picks a renderer, samples the cloud once per state and falls back to software."""

    zoom_changed = Signal(float)
    renderer_changed = Signal(str, str)

    def __init__(self, parent: QWidget | None = None, backend: str | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("viewport")
        self.setMinimumSize(360, 300)

        self._camera = OrbitCamera()
        self._parameters: OrbitalParameters | None = None
        self._gl_renderer_name = ""
        self._gl_failure = ""

        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._software_widget = SoftwareOrbitalWidget(self, self._camera)
        self._software_widget.zoom_changed.connect(self.zoom_changed.emit)

        self._gl_widget: OrbitalRendererWidget | None = None
        if (backend or choose_backend(os.environ)) == "gl":
            self._gl_widget = OrbitalRendererWidget(self, self._camera)
            self._gl_widget.zoom_changed.connect(self.zoom_changed.emit)
            self._gl_widget.rendering_failed.connect(self._switch_to_software)
            self._gl_widget.rendering_ready.connect(self._on_gl_ready)
            self._gl_widget.installEventFilter(self)
            self._stack.addWidget(self._gl_widget)
        self._stack.addWidget(self._software_widget)
        self._stack.setCurrentWidget(self._gl_widget or self._software_widget)

        # If Qt never calls initializeGL (no usable context), do not leave a blank view.
        self._gl_watchdog = QTimer(self)
        self._gl_watchdog.setSingleShot(True)
        self._gl_watchdog.setInterval(1500)
        self._gl_watchdog.timeout.connect(self._check_gl_started)

        self.apply_parameters(OrbitalParameters())

    @property
    def backend(self) -> str:
        return "gl" if self._gl_widget is not None else "software"

    def description(self) -> tuple[str, str]:
        """A short label and a longer detail (shown as its tooltip)."""
        if self._parameters is None:
            return "", ""
        requested = self._parameters.particle_count
        if self._gl_widget is not None:
            detail = self._gl_renderer_name or "Waiting for the OpenGL context"
            return f"OpenGL · {requested // 1000}k points", detail
        drawn = min(requested, SOFTWARE_POINT_LIMIT)
        text = f"Software · {drawn // 1000}k of {requested // 1000}k points"
        detail = f"NumPy rasteriser on the CPU, at most {SOFTWARE_POINT_LIMIT // 1000}k points."
        if self._gl_failure:
            detail += f" OpenGL unavailable: {self._gl_failure}"
        else:
            detail += " Chosen by QOV_FORCE_SOFTWARE or a Qt platform without OpenGL."
        return text, detail

    def eventFilter(self, watched, event) -> bool:
        # Count from the GL widget's first paint, not from show: a window that opens
        # minimised or on another workspace is not exposed and gets no context yet.
        if (
            watched is self._gl_widget
            and event.type() == QEvent.Type.Paint
            and not self._gl_widget.is_ready()
            and not self._gl_watchdog.isActive()
        ):
            self._gl_watchdog.start()
        return super().eventFilter(watched, event)

    def apply_parameters(self, parameters: OrbitalParameters) -> None:
        resample = (
            self._parameters is None
            or self._sampled(parameters).sampling_key()
            != self._sampled(self._parameters).sampling_key()
        )
        self._parameters = parameters
        if resample:
            self._load_cloud()
        self._active_widget().set_shading(parameters.glow, parameters.contrast)

    def set_auto_rotate(self, enabled: bool) -> None:
        for widget in self._widgets():
            widget.set_auto_rotate(enabled)

    def set_rotation_speed(self, slider_value: int) -> None:
        for widget in self._widgets():
            widget.set_rotation_speed(slider_value)

    def set_zoom_multiplier(self, zoom_multiplier: float) -> None:
        self._active_widget().set_zoom_multiplier(zoom_multiplier)

    def reset_camera(self) -> None:
        self._active_widget().reset_camera()

    def _widgets(self) -> list[OrbitInteraction]:
        return [w for w in (self._gl_widget, self._software_widget) if w is not None]

    def _active_widget(self) -> OrbitalRendererWidget | SoftwareOrbitalWidget:
        return self._gl_widget or self._software_widget

    def _sampled(self, parameters: OrbitalParameters) -> OrbitalParameters:
        """The parameters actually sampled: the software renderer caps the point count."""
        if self._gl_widget is None:
            count = min(parameters.particle_count, SOFTWARE_POINT_LIMIT)
            return replace(parameters, particle_count=count)
        return parameters

    def _load_cloud(self) -> None:
        cloud = sample_orbital_cloud(self._sampled(self._parameters))
        self._active_widget().set_cloud(cloud)
        self.renderer_changed.emit(*self.description())

    def _on_gl_ready(self, renderer_name: str) -> None:
        self._gl_watchdog.stop()
        self._gl_renderer_name = renderer_name
        self.renderer_changed.emit(*self.description())

    def _check_gl_started(self) -> None:
        if self._gl_widget is not None and not self._gl_widget.is_ready():
            self._switch_to_software(
                self._gl_widget.failure_reason() or "no OpenGL context was created"
            )

    def _switch_to_software(self, reason: str) -> None:
        if self._gl_widget is None:
            return
        self._gl_watchdog.stop()
        self._gl_failure = reason
        self._stack.setCurrentWidget(self._software_widget)
        self._stack.removeWidget(self._gl_widget)
        self._gl_widget.deleteLater()
        self._gl_widget = None
        if self._parameters is not None:
            self._load_cloud()
            self._software_widget.set_shading(self._parameters.glow, self._parameters.contrast)

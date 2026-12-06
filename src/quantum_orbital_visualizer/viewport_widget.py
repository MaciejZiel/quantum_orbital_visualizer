from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import replace

import numpy as np
from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QImage, QPainter, QPaintEvent
from PySide6.QtWidgets import QStackedLayout, QWidget

from .camera import OrbitCamera
from .interaction import OrbitInteraction
from .orbital_parameters import OrbitalParameters
from .orbital_sampler import sample_orbital_cloud
from .renderer_widget import OrbitalRendererWidget, brightness_gain

# The NumPy rasteriser redraws every point on the CPU each frame; 12k keeps it near 30 fps.
SOFTWARE_POINT_LIMIT = 12_000
_HEADLESS_PLATFORMS = {"offscreen", "minimal", "minimalegl", "linuxfb", "vnc"}
_BACKGROUND = np.array([0.02, 0.008, 0.04], dtype=np.float32)
_NUCLEUS_COLOR = np.array([1.0, 0.97, 0.95], dtype=np.float32)
_SPLAT_KERNEL: tuple[tuple[int, int, float], ...] = (
    (0, 0, 0.72),
    (-1, 0, 0.30),
    (1, 0, 0.30),
    (0, -1, 0.30),
    (0, 1, 0.30),
    (-1, -1, 0.16),
    (-1, 1, 0.16),
    (1, -1, 0.16),
    (1, 1, 0.16),
)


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
        self._cloud = np.zeros((0, 7), dtype=np.float32)
        self._gain = 1.0
        self._glow = 0.72
        self._contrast = 0.58
        self._frame: QImage | None = None
        self._frame_dirty = True

    def set_cloud(self, cloud: np.ndarray) -> None:
        self._cloud = cloud[:SOFTWARE_POINT_LIMIT]
        self._gain = brightness_gain(self._cloud, SOFTWARE_POINT_LIMIT)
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
        accum = np.zeros((height * width, 3), dtype=np.float32)

        if len(self._cloud):
            xy, visible, depth = self.camera.project(self._cloud[:, :3], width, height)
            weights = self._cloud[:, 6]
            energy = np.clip((weights / np.maximum(depth, 1e-3)) ** 1.08, 0.08, 2.7) * self._gain
            self._splat(accum, xy[visible], self._cloud[visible, 3:6], energy[visible], width)

        nucleus_xy, nucleus_visible, _ = self.camera.project(np.zeros((1, 3)), width, height)
        if nucleus_visible[0]:
            self._splat(accum, nucleus_xy, _NUCLEUS_COLOR[None, :], np.array([0.55]), width)

        exposure = 0.6 + 0.6 * self._glow
        light = 1.0 - np.exp(-accum.reshape(height, width, 3) * exposure)
        gamma = 1.2 - 0.42 * self._contrast  # same curve as the fragment shader
        return np.power(np.clip(_BACKGROUND + light, 0.0, 1.0), gamma).astype(np.float32)

    @staticmethod
    def _splat(
        accum: np.ndarray, xy: np.ndarray, colors: np.ndarray, energy: np.ndarray, width: int
    ) -> None:
        height = accum.shape[0] // width
        pixel_x = np.rint(xy[:, 0]).astype(np.int64)
        pixel_y = np.rint(xy[:, 1]).astype(np.int64)
        weighted = colors * energy[:, None]
        for offset_x, offset_y, kernel_weight in _SPLAT_KERNEL:
            target_x = pixel_x + offset_x
            target_y = pixel_y + offset_y
            inside = (target_x >= 0) & (target_x < width) & (target_y >= 0) & (target_y < height)
            if not np.any(inside):
                continue
            index = target_y[inside] * width + target_x[inside]
            contribution = weighted[inside] * kernel_weight
            for channel in range(3):
                accum[:, channel] += np.bincount(
                    index, weights=contribution[:, channel], minlength=len(accum)
                )

    def _camera_moved(self) -> None:
        self._frame_dirty = True
        self.update()


class OrbitalViewport(QWidget):
    """Picks a renderer, samples the cloud once per state and falls back to software."""

    zoom_changed = Signal(float)
    renderer_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None, backend: str | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("viewport")
        self.setMinimumSize(640, 520)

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

    def description(self) -> str:
        if self._parameters is None:
            return ""
        requested = self._parameters.particle_count
        if self._gl_widget is not None:
            name = self._gl_renderer_name or "starting"
            return f"OpenGL ({name}), {requested // 1000}k points"
        drawn = min(requested, SOFTWARE_POINT_LIMIT)
        text = f"Software renderer (NumPy), {drawn // 1000}k of {requested // 1000}k points"
        if self._gl_failure:
            text += f". OpenGL unavailable: {self._gl_failure}"
        return text

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._gl_widget is not None and not self._gl_widget.is_ready():
            self._gl_watchdog.start()

    def apply_parameters(self, parameters: OrbitalParameters) -> None:
        resample = (
            self._parameters is None or parameters.sampling_key() != self._parameters.sampling_key()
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

    def _load_cloud(self) -> None:
        count = self._parameters.particle_count
        if self._gl_widget is None:
            count = min(count, SOFTWARE_POINT_LIMIT)
        cloud = sample_orbital_cloud(replace(self._parameters, particle_count=count))
        self._active_widget().set_cloud(cloud)
        self.renderer_changed.emit(self.description())

    def _on_gl_ready(self, renderer_name: str) -> None:
        self._gl_watchdog.stop()
        self._gl_renderer_name = renderer_name
        self.renderer_changed.emit(self.description())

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

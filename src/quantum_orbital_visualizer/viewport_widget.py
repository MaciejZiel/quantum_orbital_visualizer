from __future__ import annotations

import math
import os
import time
from dataclasses import replace

import numpy as np
from PySide6.QtCore import QPointF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPaintEvent, QPen, QWheelEvent
from PySide6.QtWidgets import QStackedLayout, QWidget

from .orbital_parameters import OrbitalParameters
from .orbital_sampler import sample_orbital_cloud
from .renderer_widget import OrbitalRendererWidget, _model_matrix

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


class SoftwareOrbitalWidget(QWidget):
    zoom_changed = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("viewportSoftware")
        self.setMinimumSize(840, 680)
        self.setMouseTracking(True)

        self._parameters = OrbitalParameters()
        self._cloud = np.zeros((0, 7), dtype="f4")
        self._yaw = math.radians(28.0)
        self._pitch = math.radians(-18.0)
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._zoom_multiplier = 1.0
        self._distance = 4.2
        self._auto_rotate = True
        self._rotation_speed = math.radians(38.0)
        self._last_frame_time = time.perf_counter()
        self._interaction_anchor: QPointF | None = None
        self._interaction_mode: str | None = None
        self._frame_image: QImage | None = None
        self._frame_dirty = True
        self._motion_decay_until = 0.0

        self._animation_timer = QTimer(self)
        self._animation_timer.setInterval(33)
        self._animation_timer.timeout.connect(self._advance_animation)
        self._animation_timer.start()
        self._update_cloud()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        frame = self._frame_image
        buffer_width, buffer_height = self._buffer_dimensions(self.width(), self.height())
        if (
            self._frame_dirty
            or frame is None
            or frame.width() != buffer_width
            or frame.height() != buffer_height
        ):
            frame = self._build_frame_image(buffer_width, buffer_height)
            self._frame_image = frame
            self._frame_dirty = False

        painter.drawImage(self.rect(), frame)
        self._draw_overlay(painter, "Software preview mode")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._interaction_mode = "orbit"
            self._interaction_anchor = event.position()
            self._mark_frame_dirty()
            event.accept()
            return

        if event.button() in {Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton}:
            self._interaction_mode = "pan"
            self._interaction_anchor = event.position()
            self._mark_frame_dirty()
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._interaction_anchor or not self._interaction_mode:
            super().mouseMoveEvent(event)
            return

        delta = event.position() - self._interaction_anchor
        self._interaction_anchor = event.position()

        if self._interaction_mode == "orbit":
            self._yaw += delta.x() * 0.008
            self._pitch = float(np.clip(self._pitch + delta.y() * 0.008, -1.35, 1.35))
        elif self._interaction_mode == "pan":
            self._pan_x += delta.x() * 0.0025
            self._pan_y -= delta.y() * 0.0025

        self._mark_frame_dirty()
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._interaction_mode = None
        self._interaction_anchor = None
        self._motion_decay_until = time.perf_counter() + 0.25
        self._mark_frame_dirty()
        event.accept()

    def wheelEvent(self, event: QWheelEvent) -> None:
        step_delta = event.angleDelta().y() / 120.0
        zoom_multiplier = float(np.clip(self._zoom_multiplier * (1.0 + step_delta * 0.08), 0.2, 2.0))
        self.set_zoom_multiplier(zoom_multiplier)
        event.accept()

    def reset_camera(self) -> None:
        self._yaw = math.radians(28.0)
        self._pitch = math.radians(-18.0)
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._mark_frame_dirty()
        self.set_zoom_multiplier(1.0)

    def set_auto_rotate(self, enabled: bool) -> None:
        self._auto_rotate = enabled

    def set_rotation_speed(self, slider_value: int) -> None:
        self._rotation_speed = math.radians(slider_value * 1.25)

    def set_zoom_multiplier(self, zoom_multiplier: float) -> None:
        clamped_zoom = float(np.clip(zoom_multiplier, 0.2, 2.0))
        self._zoom_multiplier = clamped_zoom
        self._distance = float(4.2 / math.sqrt(clamped_zoom))
        self._mark_frame_dirty()
        self.zoom_changed.emit(clamped_zoom)
        self.update()

    def apply_parameters(self, parameters: OrbitalParameters) -> None:
        requires_cloud_update = (
            parameters.seed != self._parameters.seed
            or parameters.particle_count != self._parameters.particle_count
            or parameters.n != self._parameters.n
            or parameters.l != self._parameters.l
            or parameters.m != self._parameters.m
            or parameters.preset != self._parameters.preset
        )

        self._parameters = parameters
        if requires_cloud_update:
            self._update_cloud()
        self._mark_frame_dirty()
        self.update()

    def _advance_animation(self) -> None:
        current_time = time.perf_counter()
        delta_time = min(current_time - self._last_frame_time, 0.05)
        self._last_frame_time = current_time

        if self._auto_rotate and self._interaction_mode is None:
            self._yaw += self._rotation_speed * delta_time
            self._mark_frame_dirty()
            self.update()

    def _update_cloud(self) -> None:
        preview_particles = min(self._parameters.particle_count, 12_000)
        preview_parameters = replace(self._parameters, particle_count=preview_particles)
        self._cloud = sample_orbital_cloud(preview_parameters)
        self._mark_frame_dirty()

    def _mark_frame_dirty(self) -> None:
        self._frame_dirty = True

    def _buffer_dimensions(self, width: int, height: int) -> tuple[int, int]:
        moving = self._interaction_mode is not None or time.perf_counter() < self._motion_decay_until
        render_scale = 0.42 if (self._auto_rotate or moving) else 0.72
        return max(360, int(width * render_scale)), max(240, int(height * render_scale))

    def _build_frame_image(self, width: int, height: int) -> QImage:
        image = QImage(width, height, QImage.Format.Format_RGBA8888)
        if self._cloud.size == 0:
            image.fill(QColor("#05010b"))
            return image

        rgb = self._rasterize_cloud(width, height)

        rgba = np.empty((height, width, 4), dtype=np.uint8)
        rgba[..., :3] = np.clip(rgb * 255.0, 0.0, 255.0).astype(np.uint8)
        rgba[..., 3] = 255
        return QImage(
            rgba.data,
            width,
            height,
            width * 4,
            QImage.Format.Format_RGBA8888,
        ).copy()

    def _rasterize_cloud(self, width: int, height: int) -> np.ndarray:
        model = _model_matrix(self._yaw, self._pitch, self._pan_x, self._pan_y).astype(np.float32)
        points = self._cloud[:, :3]
        colors = self._cloud[:, 3:6]
        weights = self._cloud[:, 6]

        homogenous = np.concatenate(
            (points, np.ones((points.shape[0], 1), dtype=np.float32)),
            axis=1,
        )
        world = (model @ homogenous.T).T[:, :3]
        world[:, :2] *= 1.45
        world[:, 2] *= 1.18
        camera_z = world[:, 2] - self._distance
        visible = camera_z < -0.2

        background = np.empty((height, width, 3), dtype=np.float32)
        background[:] = np.array([0.02, 0.008, 0.04], dtype=np.float32)
        if not np.any(visible):
            return background

        world = world[visible]
        camera_z = camera_z[visible]
        colors = colors[visible]
        weights = weights[visible]

        focal_length = min(width, height) * 0.92
        screen_x = world[:, 0] / -camera_z * focal_length + width * 0.5
        screen_y = -world[:, 1] / -camera_z * focal_length + height * 0.5
        point_energy = np.clip((weights / (-camera_z)) ** 1.08, 0.08, 2.7).astype(np.float32)

        pixel_x = np.rint(screen_x).astype(np.int32)
        pixel_y = np.rint(screen_y).astype(np.int32)
        inside = (
            (pixel_x >= -2)
            & (pixel_x < width + 2)
            & (pixel_y >= -2)
            & (pixel_y < height + 2)
        )
        if not np.any(inside):
            return background

        pixel_x = pixel_x[inside]
        pixel_y = pixel_y[inside]
        colors = colors[inside]
        point_energy = point_energy[inside]

        flat_size = width * height
        flat_r = np.zeros(flat_size, dtype=np.float32)
        flat_g = np.zeros(flat_size, dtype=np.float32)
        flat_b = np.zeros(flat_size, dtype=np.float32)
        flat_e = np.zeros(flat_size, dtype=np.float32)

        for offset_x, offset_y, weight in _SPLAT_KERNEL:
            target_x = pixel_x + offset_x
            target_y = pixel_y + offset_y
            valid = (
                (target_x >= 0)
                & (target_x < width)
                & (target_y >= 0)
                & (target_y < height)
            )
            if not np.any(valid):
                continue

            flat_index = target_y[valid] * width + target_x[valid]
            contribution = point_energy[valid] * weight
            flat_r += np.bincount(
                flat_index,
                weights=colors[valid, 0] * contribution,
                minlength=flat_size,
            ).astype(np.float32)
            flat_g += np.bincount(
                flat_index,
                weights=colors[valid, 1] * contribution,
                minlength=flat_size,
            ).astype(np.float32)
            flat_b += np.bincount(
                flat_index,
                weights=colors[valid, 2] * contribution,
                minlength=flat_size,
            ).astype(np.float32)
            flat_e += np.bincount(
                flat_index,
                weights=contribution * 0.9,
                minlength=flat_size,
            ).astype(np.float32)

        accum = np.stack(
            (
                flat_r.reshape(height, width),
                flat_g.reshape(height, width),
                flat_b.reshape(height, width),
            ),
            axis=-1,
        )
        energy = flat_e.reshape(height, width)

        nucleus_x = int(width * 0.5 + self._pan_x * 90.0)
        nucleus_y = int(height * 0.5 - self._pan_y * 90.0)
        for offset_x, offset_y, weight in _SPLAT_KERNEL[:9]:
            target_x = nucleus_x + offset_x
            target_y = nucleus_y + offset_y
            if 0 <= target_x < width and 0 <= target_y < height:
                strength = 0.55 * weight
                accum[target_y, target_x, :] += np.array([1.0, 0.97, 0.95], dtype=np.float32) * strength
                energy[target_y, target_x] += strength

        glow = 1.0 - np.exp(-accum * np.array([1.04, 0.96, 1.16], dtype=np.float32))
        violet_haze = np.clip(energy[..., None] * np.array([0.02, 0.01, 0.07], dtype=np.float32), 0.0, 0.14)
        warm_highlight = np.clip(energy[..., None] * np.array([0.12, 0.05, 0.0], dtype=np.float32), 0.0, 0.24)
        white_highlight = np.clip(energy[..., None] * 0.025, 0.0, 0.14)
        rgb = np.clip(background + glow * 0.92 + violet_haze + warm_highlight, 0.0, 1.0)
        rgb = rgb * (1.0 - white_highlight * 0.22) + white_highlight
        return np.power(np.clip(rgb, 0.0, 1.0), 0.82).astype(np.float32)

    def _draw_overlay(self, painter: QPainter, text: str) -> None:
        overlay_rect = self.rect().adjusted(18, 18, -18, -18)
        painter.setPen(QPen(QColor("#ecdfff")))
        painter.setBrush(QColor(8, 4, 14, 176))
        painter.drawRoundedRect(overlay_rect.left(), overlay_rect.top(), 220, 40, 12.0, 12.0)
        painter.drawText(overlay_rect.left() + 14, overlay_rect.top() + 26, text)


class OrbitalViewport(QWidget):
    zoom_changed = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("viewport")
        self.setMinimumSize(840, 680)

        self._parameters = OrbitalParameters()
        self._auto_rotate = True
        self._rotation_speed_slider = 34
        self._zoom_multiplier = 1.0

        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)

        self._software_widget = SoftwareOrbitalWidget(self)
        self._software_widget.zoom_changed.connect(self.zoom_changed.emit)

        self._gl_widget: OrbitalRendererWidget | None = None
        self._backend_check_timer = QTimer(self)
        self._backend_check_timer.setSingleShot(True)
        self._backend_check_timer.setInterval(250)
        self._backend_check_timer.timeout.connect(self._ensure_visible_backend)

        platform_name = os.environ.get("QT_QPA_PLATFORM", "").lower()
        prefer_gl = os.environ.get("QOV_ENABLE_GL", "").lower() in {"1", "true", "yes"}
        force_software = (
            not prefer_gl
            or os.environ.get("QOV_FORCE_SOFTWARE", "").lower() in {"1", "true", "yes"}
            or platform_name in {"offscreen", "minimal", "minimalegl", "linuxfb"}
        )
        if not force_software:
            self._gl_widget = OrbitalRendererWidget(self)
            self._gl_widget.zoom_changed.connect(self.zoom_changed.emit)
            self._gl_widget.rendering_failed.connect(self._switch_to_software)
            self._gl_widget.rendering_ready.connect(self._keep_gl_backend)
            self._stack.addWidget(self._gl_widget)

        self._stack.addWidget(self._software_widget)
        if self._gl_widget is not None:
            self._stack.setCurrentWidget(self._gl_widget)
        else:
            self._stack.setCurrentWidget(self._software_widget)

        self.apply_parameters(self._parameters)
        self.set_auto_rotate(self._auto_rotate)
        self.set_rotation_speed(self._rotation_speed_slider)
        self.set_zoom_multiplier(self._zoom_multiplier)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._gl_widget is not None and self._stack.currentWidget() is self._gl_widget:
            self._backend_check_timer.start()

    def apply_parameters(self, parameters: OrbitalParameters) -> None:
        self._parameters = parameters
        if self._gl_widget is not None:
            self._gl_widget.apply_parameters(parameters)
        self._software_widget.apply_parameters(parameters)

    def set_auto_rotate(self, enabled: bool) -> None:
        self._auto_rotate = enabled
        if self._gl_widget is not None:
            self._gl_widget.set_auto_rotate(enabled)
        self._software_widget.set_auto_rotate(enabled)

    def set_rotation_speed(self, slider_value: int) -> None:
        self._rotation_speed_slider = slider_value
        if self._gl_widget is not None:
            self._gl_widget.set_rotation_speed(slider_value)
        self._software_widget.set_rotation_speed(slider_value)

    def set_zoom_multiplier(self, zoom_multiplier: float) -> None:
        self._zoom_multiplier = zoom_multiplier
        if self._gl_widget is not None:
            self._gl_widget.set_zoom_multiplier(zoom_multiplier)
        self._software_widget.set_zoom_multiplier(zoom_multiplier)

    def reset_camera(self) -> None:
        if self._gl_widget is not None:
            self._gl_widget.reset_camera()
        self._software_widget.reset_camera()

    def _ensure_visible_backend(self) -> None:
        if self._gl_widget is None:
            return
        if not self._gl_widget.is_ready():
            self._switch_to_software(self._gl_widget.failure_reason())

    def _keep_gl_backend(self) -> None:
        if self._gl_widget is not None:
            self._backend_check_timer.stop()
            self._stack.setCurrentWidget(self._gl_widget)

    def _switch_to_software(self, _reason: str = "") -> None:
        self._backend_check_timer.stop()
        self._stack.setCurrentWidget(self._software_widget)
        if self._gl_widget is not None:
            self._stack.removeWidget(self._gl_widget)
            self._gl_widget.deleteLater()
            self._gl_widget = None

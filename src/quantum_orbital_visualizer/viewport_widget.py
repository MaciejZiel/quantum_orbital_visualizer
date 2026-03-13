from __future__ import annotations

import math
import os
import time
from dataclasses import replace

import numpy as np
from PySide6.QtCore import QPointF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen, QWheelEvent
from PySide6.QtWidgets import QStackedLayout, QWidget

from .orbital_parameters import OrbitalParameters
from .orbital_sampler import sample_orbital_cloud
from .renderer_widget import OrbitalRendererWidget, _model_matrix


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

        self._animation_timer = QTimer(self)
        self._animation_timer.setInterval(33)
        self._animation_timer.timeout.connect(self._advance_animation)
        self._animation_timer.start()
        self._update_cloud()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#05010b"))

        if self._cloud.size == 0:
            self._draw_overlay(painter, "Software preview waiting for cloud data")
            return

        model = _model_matrix(self._yaw, self._pitch, self._pan_x, self._pan_y).astype(np.float32)
        points = self._cloud[:, :3]
        colors = self._cloud[:, 3:6]
        weights = self._cloud[:, 6]

        homogenous = np.concatenate(
            (points, np.ones((points.shape[0], 1), dtype=np.float32)),
            axis=1,
        )
        world = (model @ homogenous.T).T[:, :3]
        world[:, :2] *= 1.4
        world[:, 2] *= 1.2
        camera_z = world[:, 2] - self._distance
        visible = camera_z < -0.2
        if not np.any(visible):
            self._draw_overlay(painter, "Software preview active, but current camera clipped the cloud")
            return

        world = world[visible]
        camera_z = camera_z[visible]
        colors = colors[visible]
        weights = weights[visible]

        focal_length = min(self.width(), self.height()) * 0.94
        screen_x = world[:, 0] / -camera_z * focal_length + self.width() * 0.5
        screen_y = -world[:, 1] / -camera_z * focal_length + self.height() * 0.5
        radius = np.clip(0.7 + weights * 4.0 / (-camera_z), 0.8, 4.5)

        inside = (
            (screen_x >= -12.0)
            & (screen_x <= self.width() + 12.0)
            & (screen_y >= -12.0)
            & (screen_y <= self.height() + 12.0)
        )
        if not np.any(inside):
            self._draw_overlay(painter, "Software preview active, but all particles are outside the viewport")
            return

        screen_x = screen_x[inside]
        screen_y = screen_y[inside]
        camera_z = camera_z[inside]
        colors = colors[inside]
        radius = radius[inside]

        order = np.argsort(camera_z)
        painter.setPen(Qt.PenStyle.NoPen)
        for index in order:
            alpha = max(42, min(210, int(70 + radius[index] * 20)))
            color = QColor.fromRgbF(
                float(colors[index, 0]),
                float(colors[index, 1]),
                float(colors[index, 2]),
                alpha / 255.0,
            )
            painter.setBrush(color)
            point_radius = float(radius[index])
            painter.drawEllipse(
                QPointF(float(screen_x[index]), float(screen_y[index])),
                point_radius,
                point_radius,
            )

        nucleus_color = QColor("#fff8ff")
        painter.setBrush(nucleus_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(
            QPointF(self.width() * 0.5 + self._pan_x * 120.0, self.height() * 0.5 - self._pan_y * 120.0),
            6.0,
            6.0,
        )
        self._draw_overlay(painter, "Software preview mode")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._interaction_mode = "orbit"
            self._interaction_anchor = event.position()
            event.accept()
            return

        if event.button() in {Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton}:
            self._interaction_mode = "pan"
            self._interaction_anchor = event.position()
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

        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._interaction_mode = None
        self._interaction_anchor = None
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
        self.set_zoom_multiplier(1.0)

    def set_auto_rotate(self, enabled: bool) -> None:
        self._auto_rotate = enabled

    def set_rotation_speed(self, slider_value: int) -> None:
        self._rotation_speed = math.radians(slider_value * 1.25)

    def set_zoom_multiplier(self, zoom_multiplier: float) -> None:
        clamped_zoom = float(np.clip(zoom_multiplier, 0.2, 2.0))
        self._zoom_multiplier = clamped_zoom
        self._distance = float(4.2 / math.sqrt(clamped_zoom))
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
        self.update()

    def _advance_animation(self) -> None:
        current_time = time.perf_counter()
        delta_time = min(current_time - self._last_frame_time, 0.05)
        self._last_frame_time = current_time

        if self._auto_rotate and self._interaction_mode is None:
            self._yaw += self._rotation_speed * delta_time
            self.update()

    def _update_cloud(self) -> None:
        preview_particles = min(self._parameters.particle_count, 24_000)
        preview_parameters = replace(self._parameters, particle_count=preview_particles)
        self._cloud = sample_orbital_cloud(preview_parameters)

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

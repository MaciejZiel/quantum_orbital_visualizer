"""Mouse orbit/pan/zoom and auto-rotation shared by both renderer widgets."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent, QWheelEvent

from .camera import OrbitCamera


class OrbitInteraction:
    """Mixin for a QWidget subclass that defines a `zoom_changed = Signal(float)`.

    Subclasses call `_init_interaction()` in `__init__` and implement `_camera_moved()`.
    The animation timer runs only while auto-rotate is on and the widget is on screen.
    """

    def _init_interaction(self, camera: OrbitCamera | None, frame_interval_ms: int) -> None:
        self.camera = camera or OrbitCamera()
        self._auto_rotate = True
        self._rotation_speed = math.radians(34 * 1.25)
        self._drag_mode: str | None = None
        self._drag_button = Qt.MouseButton.NoButton
        self._drag_anchor: QPointF | None = None
        self._last_frame_time = time.perf_counter()
        self._animation_timer = QTimer(self)
        self._animation_timer.setInterval(frame_interval_ms)
        self._animation_timer.timeout.connect(self._advance_animation)
        self.setMouseTracking(True)

    def _camera_moved(self) -> None:
        raise NotImplementedError

    def animation_active(self) -> bool:
        return self._animation_timer.isActive()

    def is_dragging(self) -> bool:
        return self._drag_mode is not None

    def set_auto_rotate(self, enabled: bool) -> None:
        self._auto_rotate = enabled
        self._sync_animation_timer()

    def set_rotation_speed(self, slider_value: int) -> None:
        self._rotation_speed = math.radians(slider_value * 1.25)

    def set_zoom_multiplier(self, zoom_multiplier: float) -> None:
        self.camera.set_zoom(zoom_multiplier)
        self.zoom_changed.emit(self.camera.zoom)
        self._camera_moved()

    def reset_camera(self) -> None:
        self.camera.reset()
        self.zoom_changed.emit(self.camera.zoom)
        self._camera_moved()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_animation_timer()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._sync_animation_timer()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._drag_mode is not None:
            event.accept()  # a second button during a drag changes nothing
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_mode = "orbit"
        elif event.button() in {Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton}:
            self._drag_mode = "pan"
        else:
            super().mousePressEvent(event)
            return
        self._drag_button = event.button()
        self._drag_anchor = event.position()
        self._sync_animation_timer()
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_anchor is None or self._drag_mode is None:
            super().mouseMoveEvent(event)
            return
        if not event.buttons() & self._drag_button:
            # The release went elsewhere (another window grabbed the mouse): end the drag.
            self._end_drag()
            event.accept()
            return
        delta = event.position() - self._drag_anchor
        self._drag_anchor = event.position()
        if self._drag_mode == "orbit":
            self.camera.orbit_by(delta.x(), delta.y())
        else:
            self.camera.pan_by(delta.x(), delta.y())
        self._camera_moved()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != self._drag_button:
            event.accept()
            return
        self._end_drag()
        event.accept()

    def _end_drag(self) -> None:
        self._drag_button = Qt.MouseButton.NoButton
        self._drag_mode = None
        self._drag_anchor = None
        self._sync_animation_timer()
        self._camera_moved()

    def wheelEvent(self, event: QWheelEvent) -> None:
        self.camera.zoom_by_wheel(event.angleDelta().y() / 120.0)
        self.zoom_changed.emit(self.camera.zoom)
        self._camera_moved()
        event.accept()

    def _sync_animation_timer(self) -> None:
        should_run = (
            self._auto_rotate
            and self._drag_mode is None
            and self.isVisible()
            and not self.window().isMinimized()
        )
        if should_run and not self._animation_timer.isActive():
            self._last_frame_time = time.perf_counter()
            self._animation_timer.start()
        elif not should_run:
            self._animation_timer.stop()

    def _advance_animation(self) -> None:
        now = time.perf_counter()
        delta_time = min(now - self._last_frame_time, 0.05)
        self._last_frame_time = now
        self.camera.yaw += self._rotation_speed * delta_time
        self._camera_moved()

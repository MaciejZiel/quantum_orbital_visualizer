from __future__ import annotations

import math
import time

import moderngl
import numpy as np
from PySide6.QtCore import QPointF, QTimer, Qt, Signal
from PySide6.QtGui import QMouseEvent, QSurfaceFormat, QWheelEvent
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from .orbital_parameters import OrbitalParameters


def configure_surface_format() -> None:
    surface_format = QSurfaceFormat()
    surface_format.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
    surface_format.setVersion(3, 3)
    surface_format.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    surface_format.setDepthBufferSize(24)
    surface_format.setSamples(4)
    QSurfaceFormat.setDefaultFormat(surface_format)


def generate_synthetic_cloud(parameters: OrbitalParameters) -> np.ndarray:
    rng = np.random.default_rng(parameters.seed)
    point_count = parameters.particle_count

    core_count = point_count // 4
    shell_count = point_count // 3
    lobe_count = point_count - core_count - shell_count
    upper_lobe_count = lobe_count // 2
    lower_lobe_count = lobe_count - upper_lobe_count

    core = rng.normal(loc=0.0, scale=0.18, size=(core_count, 3))

    shell_dirs = rng.normal(size=(shell_count, 3))
    shell_dirs /= np.linalg.norm(shell_dirs, axis=1, keepdims=True)
    shell_radius = np.clip(rng.normal(loc=0.92, scale=0.14, size=(shell_count, 1)), 0.4, 1.35)
    shell = shell_dirs * shell_radius + rng.normal(loc=0.0, scale=0.05, size=(shell_count, 3))

    upper_lobe = rng.normal(
        loc=(0.0, 0.0, 0.62),
        scale=(0.22, 0.22, 0.36),
        size=(upper_lobe_count, 3),
    )
    lower_lobe = rng.normal(
        loc=(0.0, 0.0, -0.62),
        scale=(0.22, 0.22, 0.36),
        size=(lower_lobe_count, 3),
    )

    positions = np.vstack((core, shell, upper_lobe, lower_lobe)).astype("f4")
    radius = np.linalg.norm(positions, axis=1)

    central_glow = np.exp(-2.7 * radius**2)
    shell_glow = np.clip(1.0 - np.abs(radius - 0.9) * 2.6, 0.0, 1.0)
    lobe_glow = np.clip(np.abs(positions[:, 2]) * 1.15, 0.0, 1.0)

    purple = np.array([0.58, 0.18, 0.96], dtype="f4")
    magenta = np.array([0.88, 0.30, 0.98], dtype="f4")
    orange = np.array([1.00, 0.44, 0.18], dtype="f4")
    white = np.array([1.00, 0.97, 0.95], dtype="f4")

    shell_mix = shell_glow[:, None]
    center_mix = central_glow[:, None]
    lobe_mix = lobe_glow[:, None] * 0.35

    colors = (
        purple * (1.0 - shell_mix)
        + magenta * (shell_mix * 0.55)
        + orange * (shell_mix * 0.65 + lobe_mix * 0.35)
        + white * center_mix
    )
    colors = np.clip(colors, 0.0, 1.0)

    point_weight = np.clip(1.2 + central_glow * 3.2 + shell_glow * 1.4 + lobe_glow * 0.7, 1.2, 5.5)
    return np.column_stack((positions, colors, point_weight)).astype("f4")


def _perspective_matrix(width: int, height: int) -> np.ndarray:
    aspect_ratio = max(width, 1) / max(height, 1)
    fov = math.radians(50.0)
    near = 0.1
    far = 20.0
    f = 1.0 / math.tan(fov / 2.0)

    return np.array(
        [
            [f / aspect_ratio, 0.0, 0.0, 0.0],
            [0.0, f, 0.0, 0.0],
            [0.0, 0.0, (far + near) / (near - far), (2.0 * far * near) / (near - far)],
            [0.0, 0.0, -1.0, 0.0],
        ],
        dtype="f4",
    )


def _translation_matrix(x: float, y: float, z: float) -> np.ndarray:
    return np.array(
        [
            [1.0, 0.0, 0.0, x],
            [0.0, 1.0, 0.0, y],
            [0.0, 0.0, 1.0, z],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype="f4",
    )


def _rotation_x_matrix(angle: float) -> np.ndarray:
    return np.array(
        [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, math.cos(angle), -math.sin(angle), 0.0],
            [0.0, math.sin(angle), math.cos(angle), 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype="f4",
    )


def _rotation_y_matrix(angle: float) -> np.ndarray:
    return np.array(
        [
            [math.cos(angle), 0.0, math.sin(angle), 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [-math.sin(angle), 0.0, math.cos(angle), 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype="f4",
    )


def _model_matrix(yaw: float, pitch: float, pan_x: float, pan_y: float) -> np.ndarray:
    return _translation_matrix(pan_x, pan_y, 0.0) @ _rotation_x_matrix(pitch) @ _rotation_y_matrix(yaw)


class OrbitalRendererWidget(QOpenGLWidget):
    zoom_changed = Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("viewport")
        self.setMinimumSize(840, 680)
        self.setMouseTracking(True)

        self._ctx: moderngl.Context | None = None
        self._program: moderngl.Program | None = None
        self._vbo: moderngl.Buffer | None = None
        self._vao: moderngl.VertexArray | None = None

        self._projection = _perspective_matrix(self.width(), self.height())
        self._view = _translation_matrix(0.0, 0.0, -4.2)
        self._model = np.identity(4, dtype="f4")
        self._parameters = OrbitalParameters()
        self._glow_strength = self._parameters.glow
        self._contrast = self._parameters.contrast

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
        self._animation_timer.setInterval(16)
        self._animation_timer.timeout.connect(self._advance_animation)
        self._animation_timer.start()
        self._rebuild_matrices()

    def initializeGL(self) -> None:
        self._ctx = moderngl.create_context()
        self._ctx.enable(moderngl.BLEND | moderngl.PROGRAM_POINT_SIZE)
        self._ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE

        self._program = self._ctx.program(
            vertex_shader="""
                #version 330

                uniform mat4 u_projection;
                uniform mat4 u_view;
                uniform mat4 u_model;
                uniform float u_point_scale;

                in vec3 in_position;
                in vec3 in_color;
                in float in_weight;

                out vec3 v_color;
                out float v_weight;

                void main() {
                    vec4 world_position = u_model * vec4(in_position, 1.0);
                    vec4 view_position = u_view * world_position;
                    gl_Position = u_projection * view_position;
                    gl_PointSize = max(1.2, in_weight * u_point_scale / max(0.6, -view_position.z));
                    v_color = in_color;
                    v_weight = in_weight;
                }
            """,
            fragment_shader="""
                #version 330

                uniform float u_glow_strength;
                uniform float u_contrast;

                in vec3 v_color;
                in float v_weight;

                out vec4 fragColor;

                void main() {
                    vec2 centered = gl_PointCoord - vec2(0.5);
                    float distance_to_center = dot(centered, centered);
                    float glow = smoothstep(0.32, 0.01, distance_to_center);
                    float alpha = pow(glow, mix(1.4, 0.75, u_glow_strength));
                    alpha *= min(1.0, 0.16 + v_weight * 0.08);
                    vec3 color = v_color * (0.85 + glow * mix(0.35, 1.1, u_glow_strength));
                    color = pow(color, vec3(mix(1.2, 0.78, u_contrast)));
                    fragColor = vec4(color, alpha);
                }
            """,
        )

        self._upload_cloud()

    def paintGL(self) -> None:
        if not self._ctx or not self._program or not self._vao:
            return

        self._ctx.viewport = (0, 0, self.width(), self.height())
        self._ctx.clear(0.02, 0.008, 0.04, 1.0)
        self._program["u_projection"].write(self._projection.T.tobytes())
        self._program["u_view"].write(self._view.T.tobytes())
        self._program["u_model"].write(self._model.T.tobytes())
        self._program["u_glow_strength"].value = self._glow_strength
        self._program["u_contrast"].value = self._contrast
        self._program["u_point_scale"].value = 28.0
        self._vao.render(mode=moderngl.POINTS)

    def resizeGL(self, width: int, height: int) -> None:
        self._projection = _perspective_matrix(width, height)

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

        self._rebuild_matrices()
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
        self._rebuild_matrices()
        self.zoom_changed.emit(clamped_zoom)
        self.update()

    def apply_parameters(self, parameters: OrbitalParameters) -> None:
        should_regenerate_cloud = (
            parameters.seed != self._parameters.seed
            or parameters.particle_count != self._parameters.particle_count
            or parameters.n != self._parameters.n
            or parameters.l != self._parameters.l
            or parameters.m != self._parameters.m
            or parameters.preset != self._parameters.preset
        )

        self._parameters = parameters
        self._glow_strength = parameters.glow
        self._contrast = parameters.contrast

        if should_regenerate_cloud and self._ctx and self._program:
            self._upload_cloud()

        self.update()

    def _advance_animation(self) -> None:
        current_time = time.perf_counter()
        delta_time = min(current_time - self._last_frame_time, 0.05)
        self._last_frame_time = current_time

        if self._auto_rotate and self._interaction_mode is None:
            self._yaw += self._rotation_speed * delta_time
            self._rebuild_matrices()

        self.update()

    def _rebuild_matrices(self) -> None:
        self._model = _model_matrix(self._yaw, self._pitch, self._pan_x, self._pan_y)
        self._view = _translation_matrix(0.0, 0.0, -self._distance)

    def _upload_cloud(self) -> None:
        if not self._ctx or not self._program:
            return

        cloud = generate_synthetic_cloud(self._parameters)
        self._vbo = self._ctx.buffer(cloud.tobytes())
        self._vao = self._ctx.vertex_array(
            self._program,
            [
                (self._vbo, "3f 3f 1f", "in_position", "in_color", "in_weight"),
            ],
        )

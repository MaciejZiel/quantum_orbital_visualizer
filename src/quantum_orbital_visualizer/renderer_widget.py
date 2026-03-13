from __future__ import annotations

import math

import moderngl
import numpy as np
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtOpenGLWidgets import QOpenGLWidget


def configure_surface_format() -> None:
    surface_format = QSurfaceFormat()
    surface_format.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
    surface_format.setVersion(3, 3)
    surface_format.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    surface_format.setDepthBufferSize(24)
    surface_format.setSamples(4)
    QSurfaceFormat.setDefaultFormat(surface_format)


def generate_synthetic_cloud(point_count: int = 140_000, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)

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
    packed = np.column_stack((positions, colors, point_weight)).astype("f4")
    return packed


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


def _view_matrix() -> np.ndarray:
    translate = np.array(
        [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, -4.2],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype="f4",
    )

    angle_x = math.radians(-18.0)
    angle_y = math.radians(28.0)

    rotate_x = np.array(
        [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, math.cos(angle_x), math.sin(angle_x), 0.0],
            [0.0, -math.sin(angle_x), math.cos(angle_x), 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype="f4",
    )

    rotate_y = np.array(
        [
            [math.cos(angle_y), 0.0, -math.sin(angle_y), 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [math.sin(angle_y), 0.0, math.cos(angle_y), 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype="f4",
    )

    return rotate_x @ rotate_y @ translate


class OrbitalRendererWidget(QOpenGLWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("viewport")
        self.setMinimumSize(840, 680)
        self._ctx: moderngl.Context | None = None
        self._program: moderngl.Program | None = None
        self._vao: moderngl.VertexArray | None = None
        self._projection = _perspective_matrix(self.width(), self.height())
        self._view = _view_matrix()

    def initializeGL(self) -> None:
        self._ctx = moderngl.create_context()
        self._ctx.enable(moderngl.BLEND | moderngl.PROGRAM_POINT_SIZE)
        self._ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE

        self._program = self._ctx.program(
            vertex_shader="""
                #version 330

                uniform mat4 u_projection;
                uniform mat4 u_view;
                uniform float u_point_scale;

                in vec3 in_position;
                in vec3 in_color;
                in float in_weight;

                out vec3 v_color;
                out float v_weight;

                void main() {
                    vec4 view_position = u_view * vec4(in_position, 1.0);
                    gl_Position = u_projection * view_position;
                    gl_PointSize = max(1.2, in_weight * u_point_scale / max(0.6, -view_position.z));
                    v_color = in_color;
                    v_weight = in_weight;
                }
            """,
            fragment_shader="""
                #version 330

                in vec3 v_color;
                in float v_weight;

                out vec4 fragColor;

                void main() {
                    vec2 centered = gl_PointCoord - vec2(0.5);
                    float distance_to_center = dot(centered, centered);
                    float glow = smoothstep(0.32, 0.01, distance_to_center);
                    float alpha = glow * min(1.0, 0.16 + v_weight * 0.08);
                    vec3 color = v_color * (0.85 + glow * 0.6);
                    fragColor = vec4(color, alpha);
                }
            """,
        )

        cloud = generate_synthetic_cloud()
        buffer = self._ctx.buffer(cloud.tobytes())
        self._vao = self._ctx.vertex_array(
            self._program,
            [
                (buffer, "3f 3f 1f", "in_position", "in_color", "in_weight"),
            ],
        )

    def paintGL(self) -> None:
        if not self._ctx or not self._program or not self._vao:
            return

        self._ctx.viewport = (0, 0, self.width(), self.height())
        self._ctx.clear(0.02, 0.008, 0.04, 1.0)
        self._program["u_projection"].write(self._projection.T.tobytes())
        self._program["u_view"].write(self._view.T.tobytes())
        self._program["u_point_scale"].value = 28.0
        self._vao.render(mode=moderngl.POINTS)

    def resizeGL(self, width: int, height: int) -> None:
        self._projection = _perspective_matrix(width, height)

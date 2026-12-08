from __future__ import annotations

import math

import moderngl
import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from .camera import FIELD_OF_VIEW, OrbitCamera
from .exposure import peak_surface_density
from .interaction import OrbitInteraction

_VERTEX_SHADER = """
#version 330

uniform mat4 u_projection;
uniform mat4 u_view;
uniform mat4 u_model;
uniform float u_point_scale;

in vec3 in_position;
in vec3 in_color;

out vec3 v_color;
out float v_energy;

void main() {
    vec4 view_position = u_view * u_model * vec4(in_position, 1.0);
    gl_Position = u_projection * view_position;
    float size = u_point_scale / max(0.6, -view_position.z);
    gl_PointSize = max(1.0, size);
    // A sprite clamped up to 1 px covers more area than sprite_intensity assumes; dim it
    // so its total light stays the same.
    v_energy = min(1.0, size * size);
    v_color = in_color;
}
"""

# Density shows up once, through how many points overlap. Every sprite has the same size
# and alpha, and its colour is never scaled above 1, so a lone sprite cannot saturate.
_FRAGMENT_SHADER = """
#version 330

uniform float u_glow_strength;
uniform float u_contrast;
uniform float u_intensity;

in vec3 v_color;
in float v_energy;

out vec4 fragColor;

void main() {
    vec2 centered = gl_PointCoord - vec2(0.5);
    float falloff = smoothstep(0.25, 0.0, dot(centered, centered));
    float alpha = pow(falloff, mix(1.6, 0.8, u_glow_strength)) * u_intensity * v_energy;
    vec3 color = v_color * mix(0.6, 1.0, u_glow_strength);
    color = pow(color, vec3(mix(1.2, 0.78, u_contrast)));
    fragColor = vec4(color, alpha);
}
"""

# Sprite diameter in logical pixels at unit depth.
POINT_SCALE = 7.0
# Summed alpha aimed for in the densest part of the cloud (1.0 = white at full colour).
EXPOSURE = 1.3
# Integral of the sprite falloff over its square at the default glow (pi * 0.25 * ~0.5).
_SPRITE_COVERAGE = 0.4


def sprite_intensity(peak_density: float, viewport_height: float) -> float:
    """Per-sprite alpha that brings the summed alpha at the peak density to EXPOSURE.

    A scene unit at depth d spans (height / 2) * f / d pixels and a sprite spans
    POINT_SCALE / d, so depth cancels and so does the device pixel ratio.
    """
    focal = 1.0 / math.tan(FIELD_OF_VIEW / 2.0)
    pixels_per_unit_at_unit_depth = viewport_height / 2.0 * focal
    sprite_area_in_units = (POINT_SCALE / pixels_per_unit_at_unit_depth) ** 2 * _SPRITE_COVERAGE
    return float(min(1.0, EXPOSURE / (peak_density * sprite_area_in_units)))


def configure_surface_format() -> None:
    surface_format = QSurfaceFormat()
    surface_format.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
    surface_format.setVersion(3, 3)
    surface_format.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    surface_format.setDepthBufferSize(24)
    surface_format.setSamples(4)
    QSurfaceFormat.setDefaultFormat(surface_format)


class OrbitalRendererWidget(OrbitInteraction, QOpenGLWidget):
    """Draws the cloud as additive point sprites with ModernGL."""

    zoom_changed = Signal(float)
    rendering_ready = Signal(str)
    rendering_failed = Signal(str)

    def __init__(self, parent=None, camera: OrbitCamera | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("viewportGL")
        self._init_interaction(camera, frame_interval_ms=16)

        self._ctx: moderngl.Context | None = None
        self._program: moderngl.Program | None = None
        self._vbo: moderngl.Buffer | None = None
        self._vao: moderngl.VertexArray | None = None
        self._screen: moderngl.Framebuffer | None = None
        self._screen_id = -1
        self._cloud: np.ndarray | None = None
        self._peak_density = 1.0
        self._is_ready = False
        self._failure_reason = ""
        self._glow = 0.72
        self._contrast = 0.58

    def is_ready(self) -> bool:
        return self._is_ready

    def failure_reason(self) -> str:
        return self._failure_reason

    def set_cloud(self, cloud: np.ndarray) -> None:
        self._cloud = cloud
        self._peak_density = peak_surface_density(cloud)
        if self._ctx is not None and self._program is not None:
            self.makeCurrent()
            try:
                self._upload_cloud()
            finally:
                self.doneCurrent()
        self.update()

    def set_shading(self, glow: float, contrast: float) -> None:
        self._glow = glow
        self._contrast = contrast
        self.update()

    def initializeGL(self) -> None:
        try:
            self._ctx = moderngl.create_context()
            if self._ctx.version_code < 330:
                raise RuntimeError(f"OpenGL 3.3 is required, got {self._ctx.version_code}")
            self._ctx.enable(moderngl.BLEND | moderngl.PROGRAM_POINT_SIZE)
            self._ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE
            self._program = self._ctx.program(
                vertex_shader=_VERTEX_SHADER, fragment_shader=_FRAGMENT_SHADER
            )
            if self._cloud is not None:
                self._upload_cloud()
            self.context().aboutToBeDestroyed.connect(self._release_gl)
        except Exception as exc:
            self._failure_reason = str(exc) or type(exc).__name__
            self._is_ready = False
            self.rendering_failed.emit(self._failure_reason)
            return
        self._is_ready = True
        self.rendering_ready.emit(self._ctx.info.get("GL_RENDERER", "unknown GPU"))

    def paintGL(self) -> None:
        if not self._is_ready or self._ctx is None or self._program is None:
            return

        # Qt renders this widget into its own FBO, which it recreates on resize, so look up
        # the current one instead of trusting what ModernGL saw at context creation.
        fbo_id = self.defaultFramebufferObject()
        if fbo_id != self._screen_id:
            self._screen = self._ctx.detect_framebuffer(fbo_id)
            self._screen_id = fbo_id
        self._screen.use()
        ratio = self.devicePixelRatioF()
        self._ctx.viewport = (0, 0, round(self.width() * ratio), round(self.height() * ratio))
        self._ctx.clear(0.043, 0.047, 0.055, 1.0)
        if self._vao is None:
            return

        program = self._program
        program["u_projection"].write(
            self.camera.projection_matrix(self.width(), self.height()).T.tobytes()
        )
        program["u_view"].write(self.camera.view_matrix().T.tobytes())
        program["u_model"].write(self.camera.model_matrix().T.tobytes())
        program["u_glow_strength"].value = self._glow
        program["u_contrast"].value = self._contrast
        program["u_point_scale"].value = POINT_SCALE * ratio
        program["u_intensity"].value = sprite_intensity(self._peak_density, self.height())
        self._vao.render(mode=moderngl.POINTS)

    def _camera_moved(self) -> None:
        self.update()

    def _upload_cloud(self) -> None:
        self._release_buffers()
        self._vbo = self._ctx.buffer(np.ascontiguousarray(self._cloud, dtype="f4").tobytes())
        self._vao = self._ctx.vertex_array(
            self._program, [(self._vbo, "3f 3f", "in_position", "in_color")]
        )

    def _release_buffers(self) -> None:
        if self._vao is not None:
            self._vao.release()
            self._vao = None
        if self._vbo is not None:
            self._vbo.release()
            self._vbo = None

    def _release_gl(self) -> None:
        if self._ctx is None:
            return
        self.makeCurrent()
        self._release_buffers()
        if self._program is not None:
            self._program.release()
            self._program = None
        self._ctx.release()
        self.doneCurrent()
        self._ctx = None
        self._screen = None
        self._screen_id = -1
        self._is_ready = False

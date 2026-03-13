from __future__ import annotations

import moderngl
import numpy as np

from ..config import ClipSettings, VisualSettings
from ..sampling import CloudData

VERTEX_SHADER = """
#version 330

uniform mat4 u_projection;
uniform mat4 u_view;
uniform float u_point_size;
uniform float u_extent;

in vec3 in_position;
in float in_intensity;

out float v_intensity;
out vec3 v_cloud_position;

void main() {
    vec4 view_position = u_view * vec4(in_position, 1.0);
    gl_Position = u_projection * view_position;
    gl_PointSize = clamp(u_point_size * 180.0 / max(1.0, -view_position.z), 1.0, 30.0);
    v_intensity = in_intensity;
    v_cloud_position = in_position / max(u_extent, 0.0001);
}
"""

FRAGMENT_SHADER = """
#version 330

uniform vec3 u_clip_min;
uniform vec3 u_clip_max;
uniform float u_glow_intensity;
uniform float u_density_floor;
uniform float u_density_power;
uniform float u_color_bias;
uniform float u_exposure;

in float v_intensity;
in vec3 v_cloud_position;

out vec4 frag_color;

vec3 ramp(float value) {
    vec3 low = vec3(0.74, 0.16, 0.96);
    vec3 warm = vec3(0.97, 0.22, 0.16);
    vec3 hot = vec3(1.00, 0.83, 0.23);
    vec3 white = vec3(1.00, 0.99, 0.94);

    float adjusted = clamp(value * u_color_bias, 0.0, 1.0);
    vec3 mixed = mix(low, warm, smoothstep(0.08, 0.42, adjusted));
    mixed = mix(mixed, hot, smoothstep(0.36, 0.82, adjusted));
    mixed = mix(mixed, white, smoothstep(0.70, 0.98, adjusted));
    return mixed;
}

void main() {
    if (any(lessThan(v_cloud_position, u_clip_min)) || any(greaterThan(v_cloud_position, u_clip_max))) {
        discard;
    }

    vec2 centered = gl_PointCoord * 2.0 - 1.0;
    float radius_squared = dot(centered, centered);
    if (radius_squared > 1.0) {
        discard;
    }

    float radial_falloff = exp(-radius_squared * 5.0);
    float density = clamp((v_intensity - u_density_floor) / max(0.0001, 1.0 - u_density_floor), 0.0, 1.0);
    density = pow(density, u_density_power);

    float energy = radial_falloff * mix(0.045, 1.0, density) * u_glow_intensity * u_exposure;
    vec3 color = ramp(density);
    frag_color = vec4(color * energy, energy);
}
"""


class PointCloudRenderer:
    def __init__(self, ctx: moderngl.Context) -> None:
        self._ctx = ctx
        self._program = ctx.program(
            vertex_shader=VERTEX_SHADER,
            fragment_shader=FRAGMENT_SHADER,
        )
        self._buffer: moderngl.Buffer | None = None
        self._vao: moderngl.VertexArray | None = None
        self._point_count = 0
        self._extent = 1.0

    def upload_cloud(self, cloud: CloudData) -> None:
        vertices = np.column_stack((cloud.positions, cloud.intensity)).astype(
            np.float32,
            copy=False,
        )
        if self._buffer is not None:
            self._buffer.release()
        if self._vao is not None:
            self._vao.release()
        self._buffer = self._ctx.buffer(vertices.astype("f4", copy=False).tobytes())
        self._vao = self._ctx.vertex_array(
            self._program,
            [(self._buffer, "3f 1f", "in_position", "in_intensity")],
        )
        self._point_count = cloud.point_count
        self._extent = cloud.extent

    def render(
        self,
        projection_matrix: np.ndarray,
        view_matrix: np.ndarray,
        visuals: VisualSettings,
        clipping: ClipSettings,
    ) -> None:
        if self._vao is None:
            return

        self._program["u_projection"].write(projection_matrix.T.astype("f4", copy=False).tobytes())
        self._program["u_view"].write(view_matrix.T.astype("f4", copy=False).tobytes())
        self._program["u_point_size"].value = visuals.point_size
        self._program["u_extent"].value = self._extent
        self._program["u_glow_intensity"].value = visuals.glow_intensity
        self._program["u_density_floor"].value = visuals.density_floor
        self._program["u_density_power"].value = visuals.density_power
        self._program["u_color_bias"].value = visuals.color_bias
        self._program["u_exposure"].value = visuals.exposure
        self._program["u_clip_min"].value = (
            clipping.x.minimum,
            clipping.y.minimum,
            clipping.z.minimum,
        )
        self._program["u_clip_max"].value = (
            clipping.x.maximum,
            clipping.y.maximum,
            clipping.z.maximum,
        )
        self._vao.render(mode=moderngl.POINTS)

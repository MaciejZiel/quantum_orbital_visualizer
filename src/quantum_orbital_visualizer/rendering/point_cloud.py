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
uniform float u_time;
uniform float u_pass_point_scale;

in vec3 in_position;
in float in_intensity;

out float v_intensity;
out vec3 v_cloud_position;
out float v_seed;
out float v_view_depth;

float hash13(vec3 value) {
    vec3 p3 = fract(value * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

vec3 hash33(vec3 value) {
    return vec3(
        hash13(value + vec3(1.0, 0.0, 0.0)),
        hash13(value + vec3(0.0, 1.0, 0.0)),
        hash13(value + vec3(0.0, 0.0, 1.0))
    );
}

void main() {
    float seed = hash13(in_position * 0.173 + vec3(in_intensity * 0.31));
    vec3 drift_dir = normalize(hash33(in_position * 0.111 + seed) * 2.0 - 1.0 + vec3(0.001));
    float drift_phase = u_time * (0.38 + seed * 0.82) + seed * 6.2831853;
    float drift_scale = u_extent * 0.0032 * (0.18 + 0.82 * in_intensity);
    vec3 animated_position = in_position + drift_dir * sin(drift_phase) * drift_scale;

    vec4 view_position = u_view * vec4(animated_position, 1.0);
    float depth = max(1.5, -view_position.z);
    float size_bias = mix(0.42, 0.95, pow(in_intensity, 0.72));
    gl_Position = u_projection * view_position;
    gl_PointSize = clamp(u_point_size * u_pass_point_scale * size_bias * 26.0 / depth, 1.2, 32.0);
    v_intensity = in_intensity;
    v_cloud_position = animated_position / max(u_extent, 0.0001);
    v_seed = seed;
    v_view_depth = depth;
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
uniform float u_time;
uniform float u_pass_energy_scale;
uniform float u_pass_density_bias;
uniform float u_pass_core_mix;

in float v_intensity;
in vec3 v_cloud_position;
in float v_seed;
in float v_view_depth;

out vec4 frag_color;

vec3 ramp(float value) {
    vec3 low = vec3(0.55, 0.08, 0.98);
    vec3 mid = vec3(0.93, 0.16, 0.76);
    vec3 warm = vec3(1.00, 0.34, 0.16);
    vec3 hot = vec3(1.00, 0.84, 0.25);
    vec3 white = vec3(1.00, 0.99, 0.94);

    float adjusted = clamp(value * u_color_bias, 0.0, 1.0);
    vec3 mixed = mix(low, mid, smoothstep(0.04, 0.24, adjusted));
    mixed = mix(mixed, warm, smoothstep(0.18, 0.52, adjusted));
    mixed = mix(mixed, hot, smoothstep(0.46, 0.84, adjusted));
    mixed = mix(mixed, white, smoothstep(0.70, 0.98, adjusted));
    return mixed;
}

void main() {
    if (any(lessThan(v_cloud_position, u_clip_min)) || any(greaterThan(v_cloud_position, u_clip_max))) {
        discard;
    }

    vec2 centered = gl_PointCoord * 2.0 - 1.0;
    float radius_squared = dot(centered, centered);
    float edge_mask = 1.0 - smoothstep(0.42, 1.05, radius_squared);
    if (edge_mask <= 0.001) {
        discard;
    }

    float density = clamp(
        (v_intensity - u_density_floor + u_pass_density_bias) / max(0.0001, 1.0 - u_density_floor),
        0.0,
        1.0
    );
    density = pow(density, mix(u_density_power * 0.58, u_density_power * 1.08, u_pass_core_mix));
    float dense_core = pow(density, 0.95);
    float diffuse_density = pow(density, 0.22);

    float veil = exp(-radius_squared * mix(0.42, 1.55, u_pass_core_mix));
    float haze = exp(-radius_squared * mix(1.1, 4.8, u_pass_core_mix));
    float plume = exp(-radius_squared * mix(4.0, 15.0, dense_core));
    float sparkle = exp(-radius_squared * mix(18.0, 28.0, u_pass_core_mix));

    float shimmer = 0.88 + 0.12 * sin(u_time * (1.4 + v_seed * 2.2) + v_seed * 37.0 + radius_squared * 13.0);
    float grain = 0.82 + 0.18 * sin(u_time * 0.9 + v_seed * 53.0 + centered.x * 17.0 - centered.y * 11.0);
    float depth_fade = mix(1.0, 0.68, clamp(v_view_depth / 42.0, 0.0, 1.0));

    float veil_energy = veil * mix(0.035, 0.22, diffuse_density) * mix(1.0, 0.22, u_pass_core_mix);
    float haze_energy = haze * mix(0.010, 0.30, diffuse_density);
    float plume_energy = plume * mix(0.0, 0.90, dense_core) * mix(0.18, 1.0, u_pass_core_mix);
    float sparkle_energy = sparkle * pow(density, mix(1.7, 2.8, u_pass_core_mix)) * mix(0.06, 0.22, u_pass_core_mix);
    float energy = (veil_energy + haze_energy + plume_energy + sparkle_energy) * edge_mask * shimmer * grain;
    energy *= u_glow_intensity * u_exposure * depth_fade * u_pass_energy_scale;

    vec3 color = ramp(mix(density * 0.72, density, 0.62 + 0.38 * shimmer));
    color = mix(color, vec3(0.73, 0.14, 0.96), (1.0 - dense_core) * (1.0 - u_pass_core_mix) * 0.28);
    color = mix(color, vec3(1.0, 0.985, 0.92), dense_core * (0.30 + 0.38 * u_pass_core_mix) + sparkle_energy * 1.8);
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

    def _set_common_uniforms(
        self,
        projection_matrix: np.ndarray,
        view_matrix: np.ndarray,
        visuals: VisualSettings,
        clipping: ClipSettings,
        time_seconds: float,
    ) -> None:
        self._program["u_projection"].write(projection_matrix.T.astype("f4", copy=False).tobytes())
        self._program["u_view"].write(view_matrix.T.astype("f4", copy=False).tobytes())
        self._program["u_point_size"].value = visuals.point_size
        self._program["u_extent"].value = self._extent
        self._program["u_glow_intensity"].value = visuals.glow_intensity
        self._program["u_density_floor"].value = visuals.density_floor
        self._program["u_density_power"].value = visuals.density_power
        self._program["u_color_bias"].value = visuals.color_bias
        self._program["u_exposure"].value = visuals.exposure
        self._program["u_time"].value = time_seconds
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
        time_seconds: float,
    ) -> None:
        if self._vao is None:
            return

        self._set_common_uniforms(
            projection_matrix=projection_matrix,
            view_matrix=view_matrix,
            visuals=visuals,
            clipping=clipping,
            time_seconds=time_seconds,
        )

        for point_scale, energy_scale, density_bias, core_mix in (
            (3.2, 0.45, 0.07, 0.0),
            (1.0, 1.0, 0.0, 1.0),
        ):
            self._program["u_pass_point_scale"].value = point_scale
            self._program["u_pass_energy_scale"].value = energy_scale
            self._program["u_pass_density_bias"].value = density_bias
            self._program["u_pass_core_mix"].value = core_mix
            self._vao.render(mode=moderngl.POINTS)

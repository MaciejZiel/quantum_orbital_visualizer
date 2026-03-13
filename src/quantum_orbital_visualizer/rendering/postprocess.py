from __future__ import annotations

import moderngl
import numpy as np

FULLSCREEN_VERTEX_SHADER = """
#version 330

in vec2 in_position;
out vec2 v_uv;

void main() {
    v_uv = in_position * 0.5 + 0.5;
    gl_Position = vec4(in_position, 0.0, 1.0);
}
"""

PREFILTER_FRAGMENT_SHADER = """
#version 330

uniform sampler2D u_source;

in vec2 v_uv;
out vec4 frag_color;

void main() {
    vec3 color = texture(u_source, v_uv).rgb;
    float brightness = max(max(color.r, color.g), color.b);
    float threshold = smoothstep(0.04, 0.22, brightness);
    vec3 boosted = color * threshold * (0.65 + brightness * 1.45);
    frag_color = vec4(boosted, 1.0);
}
"""

BLUR_FRAGMENT_SHADER = """
#version 330

uniform sampler2D u_source;
uniform vec2 u_direction;
uniform vec2 u_texel;

in vec2 v_uv;
out vec4 frag_color;

void main() {
    vec2 step_uv = u_direction * u_texel;
    vec3 color = texture(u_source, v_uv).rgb * 0.227027;
    color += texture(u_source, v_uv + step_uv * 1.384615).rgb * 0.316216;
    color += texture(u_source, v_uv - step_uv * 1.384615).rgb * 0.316216;
    color += texture(u_source, v_uv + step_uv * 3.230769).rgb * 0.070270;
    color += texture(u_source, v_uv - step_uv * 3.230769).rgb * 0.070270;
    frag_color = vec4(color, 1.0);
}
"""

COMPOSITE_FRAGMENT_SHADER = """
#version 330

uniform sampler2D u_scene;
uniform sampler2D u_bloom;

in vec2 v_uv;
out vec4 frag_color;

vec3 aces_filmic(vec3 value) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((value * (a * value + b)) / (value * (c * value + d) + e), 0.0, 1.0);
}

void main() {
    vec3 scene = texture(u_scene, v_uv).rgb;
    vec3 bloom = texture(u_bloom, v_uv).rgb;

    vec2 centered = v_uv * 2.0 - 1.0;
    float vignette = 1.0 - dot(centered * vec2(0.86, 1.04), centered * vec2(0.86, 1.04)) * 0.16;
    vignette = clamp(vignette, 0.76, 1.0);

    vec3 color = scene + bloom * 2.35;
    float luminance = dot(color, vec3(0.2126, 0.7152, 0.0722));
    color = mix(vec3(luminance), color, 1.14);
    color *= vignette * 1.08;
    color = aces_filmic(color * 1.12);
    color = pow(color, vec3(0.92));

    frag_color = vec4(color, 1.0);
}
"""


class CloudPostprocess:
    def __init__(self, ctx: moderngl.Context, size: tuple[int, int]) -> None:
        self._ctx = ctx
        self._size = (1, 1)
        self._bloom_size = (1, 1)
        self._scene_texture: moderngl.Texture | None = None
        self._scene_fbo: moderngl.Framebuffer | None = None
        self._bloom_texture_a: moderngl.Texture | None = None
        self._bloom_fbo_a: moderngl.Framebuffer | None = None
        self._bloom_texture_b: moderngl.Texture | None = None
        self._bloom_fbo_b: moderngl.Framebuffer | None = None

        triangle = np.array(
            [
                -1.0,
                -1.0,
                3.0,
                -1.0,
                -1.0,
                3.0,
            ],
            dtype="f4",
        )
        self._triangle = ctx.buffer(triangle.tobytes())

        self._prefilter_program = ctx.program(
            vertex_shader=FULLSCREEN_VERTEX_SHADER,
            fragment_shader=PREFILTER_FRAGMENT_SHADER,
        )
        self._blur_program = ctx.program(
            vertex_shader=FULLSCREEN_VERTEX_SHADER,
            fragment_shader=BLUR_FRAGMENT_SHADER,
        )
        self._composite_program = ctx.program(
            vertex_shader=FULLSCREEN_VERTEX_SHADER,
            fragment_shader=COMPOSITE_FRAGMENT_SHADER,
        )
        self._prefilter_vao = ctx.vertex_array(
            self._prefilter_program,
            [(self._triangle, "2f", "in_position")],
        )
        self._blur_vao = ctx.vertex_array(
            self._blur_program,
            [(self._triangle, "2f", "in_position")],
        )
        self._composite_vao = ctx.vertex_array(
            self._composite_program,
            [(self._triangle, "2f", "in_position")],
        )
        self.resize(*size)

    def resize(self, width: int, height: int) -> None:
        width = max(1, width)
        height = max(1, height)
        self._size = (width, height)
        self._bloom_size = (max(1, width // 2), max(1, height // 2))
        self._release_targets()

        self._scene_texture = self._create_texture(self._size)
        self._scene_fbo = self._ctx.framebuffer(color_attachments=[self._scene_texture])

        self._bloom_texture_a = self._create_texture(self._bloom_size)
        self._bloom_fbo_a = self._ctx.framebuffer(color_attachments=[self._bloom_texture_a])

        self._bloom_texture_b = self._create_texture(self._bloom_size)
        self._bloom_fbo_b = self._ctx.framebuffer(color_attachments=[self._bloom_texture_b])

    def begin_scene(self) -> None:
        assert self._scene_fbo is not None
        self._scene_fbo.use()
        self._ctx.viewport = (0, 0, *self._size)
        self._ctx.enable(moderngl.BLEND | moderngl.PROGRAM_POINT_SIZE)
        self._ctx.blend_func = moderngl.ONE, moderngl.ONE
        self._scene_fbo.clear(0.0, 0.0, 0.0, 1.0)

    def composite_to_screen(self) -> None:
        assert self._scene_texture is not None
        assert self._bloom_texture_a is not None
        assert self._bloom_texture_b is not None
        assert self._bloom_fbo_a is not None
        assert self._bloom_fbo_b is not None

        self._ctx.disable(moderngl.BLEND)

        self._bloom_fbo_a.use()
        self._ctx.viewport = (0, 0, *self._bloom_size)
        self._scene_texture.use(location=0)
        self._prefilter_program["u_source"].value = 0
        self._prefilter_vao.render(mode=moderngl.TRIANGLES)

        for source, target, direction in (
            (self._bloom_texture_a, self._bloom_fbo_b, (1.0, 0.0)),
            (self._bloom_texture_b, self._bloom_fbo_a, (0.0, 1.0)),
            (self._bloom_texture_a, self._bloom_fbo_b, (1.0, 0.0)),
            (self._bloom_texture_b, self._bloom_fbo_a, (0.0, 1.0)),
        ):
            target.use()
            self._ctx.viewport = (0, 0, *self._bloom_size)
            source.use(location=0)
            self._blur_program["u_source"].value = 0
            self._blur_program["u_direction"].value = direction
            self._blur_program["u_texel"].value = (
                1.0 / self._bloom_size[0],
                1.0 / self._bloom_size[1],
            )
            self._blur_vao.render(mode=moderngl.TRIANGLES)

        self._ctx.screen.use()
        self._ctx.viewport = (0, 0, *self._size)
        self._scene_texture.use(location=0)
        self._bloom_texture_a.use(location=1)
        self._composite_program["u_scene"].value = 0
        self._composite_program["u_bloom"].value = 1
        self._composite_vao.render(mode=moderngl.TRIANGLES)

    def _create_texture(self, size: tuple[int, int]) -> moderngl.Texture:
        texture = self._ctx.texture(size, components=4, dtype="f2")
        texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
        texture.repeat_x = False
        texture.repeat_y = False
        return texture

    def _release_targets(self) -> None:
        for resource_name in (
            "_scene_fbo",
            "_scene_texture",
            "_bloom_fbo_a",
            "_bloom_texture_a",
            "_bloom_fbo_b",
            "_bloom_texture_b",
        ):
            resource = getattr(self, resource_name)
            if resource is not None:
                resource.release()
                setattr(self, resource_name, None)

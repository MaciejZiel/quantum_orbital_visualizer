from __future__ import annotations

import argparse
from dataclasses import replace
from time import perf_counter

from .clipping import adjust_clip, reset_clipping
from .camera import OrbitCamera
from .config import DEFAULT_CONFIG
from .perf import CloudCache, CloudCacheKey, CloudGenerationWorker
from .presets import DEFAULT_PRESET_INDEX, PRESETS
from .sampling import CloudData
from .sampling import generate_orbital_cloud


def _is_runtime_window_error(error: Exception) -> bool:
    name = type(error).__name__
    message = str(error)
    return name in {"NoSuchDisplayException", "NoSuchConfigException"} or "Cannot connect" in message


def _preview_point_count(full_point_count: int) -> int:
    preview_ratio = DEFAULT_CONFIG.sampling.preview_points / DEFAULT_CONFIG.sampling.full_points
    return max(24_000, int(full_point_count * preview_ratio))


def build_startup_cloud() -> tuple[OrbitCamera, CloudData]:
    preset = PRESETS[DEFAULT_PRESET_INDEX]
    camera = OrbitCamera.from_settings(DEFAULT_CONFIG.camera)
    cloud = generate_orbital_cloud(
        orbital=preset.orbital,
        settings=DEFAULT_CONFIG.sampling,
        point_count=preset.recommended_sample_count,
        accept_power=DEFAULT_CONFIG.sampling.full_accept_power,
        extent_scale=preset.extent_scale,
    )
    return camera, cloud


def run_window() -> None:
    import moderngl
    import pyglet
    from pyglet import gl
    from pyglet.window import key, mouse

    from .rendering import CloudPostprocess, PointCloudRenderer

    pyglet.options["debug_gl"] = False
    startup_camera, startup_cloud = build_startup_cloud()

    class OrbitalWindow(pyglet.window.Window):
        def __init__(self) -> None:
            window_config = gl.Config(
                major_version=3,
                minor_version=3,
                depth_size=24,
                double_buffer=True,
                sample_buffers=1,
                samples=4,
            )
            super().__init__(
                width=DEFAULT_CONFIG.window.width,
                height=DEFAULT_CONFIG.window.height,
                caption=DEFAULT_CONFIG.window.caption,
                resizable=True,
                config=window_config,
            )
            self.set_minimum_size(900, 700)
            self.ctx = moderngl.create_context()
            self.ctx.enable(moderngl.BLEND | moderngl.PROGRAM_POINT_SIZE)
            self.ctx.blend_func = moderngl.ONE, moderngl.ONE
            self.renderer = PointCloudRenderer(self.ctx)
            self.postprocess = CloudPostprocess(self.ctx, (self.width, self.height))
            self.start_time = perf_counter()
            self.camera = startup_camera
            default_preset = PRESETS[DEFAULT_PRESET_INDEX]
            self.orbital = default_preset.orbital
            self.visuals = DEFAULT_CONFIG.visuals
            self.clipping = DEFAULT_CONFIG.clipping
            self.extent_scale = default_preset.extent_scale
            self.selected_clip_axis = "x"
            self.preset_index: int | None = DEFAULT_PRESET_INDEX
            self.hud_visible = True
            self.full_point_count = default_preset.recommended_sample_count
            self.preview_point_count = _preview_point_count(self.full_point_count)
            self.cache = CloudCache(max_entries=12)
            self.worker = CloudGenerationWorker(DEFAULT_CONFIG.sampling, self.cache)
            self.generation_id = 0
            self.uploaded_quality_rank = 1
            self.cloud_status = f"full {startup_cloud.point_count:,} pts"
            self._apply_preset_render_defaults(default_preset)
            self.cache.store(
                CloudCacheKey(
                    orbital=self.orbital,
                    point_count=startup_cloud.point_count,
                    accept_power=DEFAULT_CONFIG.sampling.full_accept_power,
                    extent_scale=self.extent_scale,
                    seed=DEFAULT_CONFIG.sampling.seed,
                ),
                startup_cloud,
            )
            self.renderer.upload_cloud(startup_cloud)
            self.hud_label = pyglet.text.Label(
                "",
                x=18,
                y=self.height - 18,
                width=460,
                multiline=True,
                font_name="Courier New",
                font_size=11,
                anchor_x="left",
                anchor_y="top",
                color=(255, 212, 185, 235),
            )
            self.preset_list_label = pyglet.text.Label(
                "",
                x=self.width - 18,
                y=self.height - 18,
                width=320,
                multiline=True,
                font_name="Courier New",
                font_size=11,
                anchor_x="right",
                anchor_y="top",
                color=(214, 186, 255, 220),
            )
            self._update_hud()
            pyglet.clock.schedule_interval(self._tick, 1.0 / 144.0)

        def _tick(self, _dt: float) -> None:
            self._drain_cloud_results()
            self.invalid = True

        def _update_hud(self) -> None:
            selected_clip = getattr(self.clipping, self.selected_clip_axis)
            if self.preset_index is not None:
                preset = PRESETS[self.preset_index]
                loaded_preset = f"{preset.display_name} [{preset.preset_id}]"
                preset_description = preset.description
            else:
                loaded_preset = "Custom hydrogenic orbital"
                preset_description = (
                    "Manual tweak of the current hydrogenic basis orbital; values no longer match a curated preset."
                )
            self.hud_label.text = "\n".join(
                (
                    "Mouse: LMB orbit | RMB/MMB pan | Wheel zoom",
                    f"Cloud: {self.cloud_status}",
                    f"Loaded preset [ / ]: {loaded_preset}",
                    f"Info: {preset_description}",
                    f"Orbital I/O n={self.orbital.n} | K/L l={self.orbital.l} | N/M m={self.orbital.m}",
                    f"Exposure 1/2 {self.visuals.exposure:.2f} | Density 3/4 {self.visuals.density_power:.2f}",
                    (
                        f"Point size 5/6 {self.visuals.point_size:.2f} | "
                        f"Glow 7/8 {self.visuals.glow_intensity:.2f} | "
                        f"Color 9/0 {self.visuals.color_bias:.2f}"
                    ),
                    (
                        f"Clip {self.selected_clip_axis.upper()} via X/Y/Z | "
                        f"min ,/. {selected_clip.minimum:.2f} | "
                        f"max ;/' {selected_clip.maximum:.2f}"
                    ),
                    "Space reset clip | R reset camera | H hide HUD",
                )
            )
            preset_lines = ["Preset list:"]
            for index, preset in enumerate(PRESETS):
                marker = ">" if index == self.preset_index else " "
                preset_lines.append(
                    f"{marker} {index + 1}. {preset.display_name} ({preset.recommended_sample_count // 1000}k)"
                )
            preset_lines.append("[ / ] load preset")
            self.preset_list_label.text = "\n".join(preset_lines)

        def _reset_camera(self) -> None:
            self.camera = OrbitCamera.from_settings(DEFAULT_CONFIG.camera)

        def _apply_preset_render_defaults(self, preset) -> None:
            self.visuals = replace(
                DEFAULT_CONFIG.visuals,
                density_power=preset.density_power,
                point_size=preset.point_size,
                glow_intensity=(
                    preset.glow_intensity
                    if preset.glow_intensity is not None
                    else DEFAULT_CONFIG.visuals.glow_intensity
                ),
                exposure=(
                    preset.exposure
                    if preset.exposure is not None
                    else DEFAULT_CONFIG.visuals.exposure
                ),
                color_bias=(
                    preset.color_bias
                    if preset.color_bias is not None
                    else DEFAULT_CONFIG.visuals.color_bias
                ),
            )
            self.full_point_count = preset.recommended_sample_count
            self.preview_point_count = _preview_point_count(self.full_point_count)

        def _queue_cloud_refresh(self) -> None:
            self.generation_id += 1
            self.uploaded_quality_rank = -1
            self.cloud_status = "preview queued"
            self._update_hud()
            self.worker.submit(
                request_id=self.generation_id,
                quality="preview",
                orbital=self.orbital,
                point_count=self.preview_point_count,
                accept_power=DEFAULT_CONFIG.sampling.preview_accept_power,
                extent_scale=self.extent_scale,
            )
            pyglet.clock.unschedule(self._queue_full_quality)
            pyglet.clock.schedule_once(self._queue_full_quality, 0.18, self.generation_id)

        def _queue_full_quality(self, _dt: float, request_id: int) -> None:
            if request_id != self.generation_id:
                return
            self.worker.submit(
                request_id=request_id,
                quality="full",
                orbital=self.orbital,
                point_count=self.full_point_count,
                accept_power=DEFAULT_CONFIG.sampling.full_accept_power,
                extent_scale=self.extent_scale,
            )

        def _drain_cloud_results(self) -> None:
            while True:
                result = self.worker.poll_result()
                if result is None:
                    return
                if result.request_id != self.generation_id:
                    continue

                quality_rank = 0 if result.quality == "preview" else 1
                if quality_rank < self.uploaded_quality_rank:
                    continue

                self.renderer.upload_cloud(result.cloud)
                self.uploaded_quality_rank = quality_rank
                source = "cache" if result.cached else "generated"
                self.cloud_status = f"{result.quality} {result.cloud.point_count:,} pts ({source})"
                self._update_hud()

        def _apply_preset(self, step: int) -> None:
            current_index = self.preset_index if self.preset_index is not None else 0
            self.preset_index = (current_index + step) % len(PRESETS)
            preset = PRESETS[self.preset_index]
            self.orbital = preset.orbital
            self.extent_scale = preset.extent_scale
            self._apply_preset_render_defaults(preset)
            self._reset_camera()
            self._queue_cloud_refresh()

        def _adjust_orbital(self, n_delta: int = 0, l_delta: int = 0, m_delta: int = 0) -> None:
            self.orbital = replace(
                self.orbital,
                n=self.orbital.n + n_delta,
                l=self.orbital.l + l_delta,
                m=self.orbital.m + m_delta,
            ).normalized()
            self.preset_index = None
            self._queue_cloud_refresh()

        def on_resize(self, width: int, height: int) -> None:
            if not hasattr(self, "ctx"):
                return
            self.ctx.viewport = (0, 0, width, height)
            self.postprocess.resize(width, height)
            if hasattr(self, "hud_label"):
                self.hud_label.y = height - 18
                self.hud_label.width = max(240, min(520, width - 32))
            if hasattr(self, "preset_list_label"):
                self.preset_list_label.x = width - 18
                self.preset_list_label.y = height - 18
                self.preset_list_label.width = max(240, min(340, width // 3))

        def on_draw(self) -> None:
            self.postprocess.begin_scene()
            aspect_ratio = max(self.width / max(self.height, 1), 1e-4)
            projection = self.camera.projection_matrix(aspect_ratio)
            view = self.camera.view_matrix()
            self.renderer.render(
                projection,
                view,
                self.visuals,
                self.clipping,
                perf_counter() - self.start_time,
            )
            self.postprocess.composite_to_screen()
            if self.hud_visible:
                self.ctx.enable(moderngl.BLEND)
                self.ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
                self.hud_label.draw()
                self.preset_list_label.draw()

        def on_mouse_drag(
            self,
            _x: int,
            _y: int,
            dx: int,
            dy: int,
            buttons: int,
            _modifiers: int,
        ) -> None:
            if buttons & mouse.LEFT:
                self.camera.orbit(dx, dy)
            if buttons & mouse.RIGHT or buttons & mouse.MIDDLE:
                self.camera.pan(dx, dy)

        def on_mouse_scroll(self, _x: int, _y: int, _scroll_x: float, scroll_y: float) -> None:
            self.camera.zoom(scroll_y)

        def on_key_press(self, symbol: int, _modifiers: int) -> None:
            if symbol == key.BRACKETLEFT:
                self._apply_preset(-1)
                return
            if symbol == key.BRACKETRIGHT:
                self._apply_preset(1)
                return
            if symbol == key.I:
                self._adjust_orbital(n_delta=-1)
                return
            if symbol == key.O:
                self._adjust_orbital(n_delta=1)
                return
            if symbol == key.K:
                self._adjust_orbital(l_delta=-1)
                return
            if symbol == key.L:
                self._adjust_orbital(l_delta=1)
                return
            if symbol == key.N:
                self._adjust_orbital(m_delta=-1)
                return
            if symbol == key.M:
                self._adjust_orbital(m_delta=1)
                return
            if symbol == key._1:
                self.visuals = replace(self.visuals, exposure=max(0.2, self.visuals.exposure - 0.08))
            elif symbol == key._2:
                self.visuals = replace(self.visuals, exposure=min(3.0, self.visuals.exposure + 0.08))
            elif symbol == key._3:
                self.visuals = replace(
                    self.visuals,
                    density_power=max(0.12, self.visuals.density_power - 0.03),
                )
            elif symbol == key._4:
                self.visuals = replace(
                    self.visuals,
                    density_power=min(0.95, self.visuals.density_power + 0.03),
                )
            elif symbol == key._5:
                self.visuals = replace(
                    self.visuals,
                    point_size=max(1.5, self.visuals.point_size - 0.3),
                )
            elif symbol == key._6:
                self.visuals = replace(
                    self.visuals,
                    point_size=min(10.0, self.visuals.point_size + 0.3),
                )
            elif symbol == key._7:
                self.visuals = replace(
                    self.visuals,
                    glow_intensity=max(0.25, self.visuals.glow_intensity - 0.08),
                )
            elif symbol == key._8:
                self.visuals = replace(
                    self.visuals,
                    glow_intensity=min(3.5, self.visuals.glow_intensity + 0.08),
                )
            elif symbol == key._9:
                self.visuals = replace(
                    self.visuals,
                    color_bias=max(0.55, self.visuals.color_bias - 0.04),
                )
            elif symbol == key._0:
                self.visuals = replace(
                    self.visuals,
                    color_bias=min(1.35, self.visuals.color_bias + 0.04),
                )
            elif symbol == key.X:
                self.selected_clip_axis = "x"
            elif symbol == key.Y:
                self.selected_clip_axis = "y"
            elif symbol == key.Z:
                self.selected_clip_axis = "z"
            elif symbol == key.COMMA:
                self.clipping = adjust_clip(self.clipping, self.selected_clip_axis, "minimum", -0.05)
            elif symbol == key.PERIOD:
                self.clipping = adjust_clip(self.clipping, self.selected_clip_axis, "minimum", 0.05)
            elif symbol == key.SEMICOLON:
                self.clipping = adjust_clip(self.clipping, self.selected_clip_axis, "maximum", -0.05)
            elif symbol == key.APOSTROPHE:
                self.clipping = adjust_clip(self.clipping, self.selected_clip_axis, "maximum", 0.05)
            elif symbol == key.SPACE:
                self.clipping = reset_clipping()
            elif symbol == key.R:
                self._reset_camera()
            elif symbol == key.H:
                self.hud_visible = not self.hud_visible

            self._update_hud()

        def on_close(self) -> None:
            pyglet.clock.unschedule(self._queue_full_quality)
            self.worker.stop()
            super().on_close()

    OrbitalWindow()
    pyglet.app.run(interval=1.0 / 144.0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quantum orbital cloud visualizer")
    parser.add_argument(
        "--benchmark",
        action="store_true",
        help="Run the headless sampling benchmark instead of opening the window.",
    )
    args = parser.parse_args(argv)
    if args.benchmark:
        from .benchmarks import run_sampling_benchmark

        return run_sampling_benchmark()
    try:
        run_window()
    except Exception as error:
        if _is_runtime_window_error(error):
            print("Failed to start the OpenGL window in the current environment.")
            print("Use --benchmark on headless machines or run the app on a desktop session.")
            return 1
        raise
    return 0

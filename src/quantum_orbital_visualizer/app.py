from __future__ import annotations

import argparse

from .camera import OrbitCamera
from .config import DEFAULT_CONFIG
from .sampling import CloudData
from .sampling import generate_orbital_cloud


def build_startup_cloud() -> tuple[OrbitCamera, CloudData]:
    camera = OrbitCamera.from_settings(DEFAULT_CONFIG.camera)
    cloud = generate_orbital_cloud(
        orbital=DEFAULT_CONFIG.orbital,
        settings=DEFAULT_CONFIG.sampling,
        point_count=DEFAULT_CONFIG.sampling.full_points,
        accept_power=DEFAULT_CONFIG.sampling.full_accept_power,
    )
    return camera, cloud


def run_window() -> None:
    import moderngl
    import pyglet
    from pyglet import gl
    from pyglet.window import mouse

    from .rendering import PointCloudRenderer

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
            self.camera = startup_camera
            self.visuals = DEFAULT_CONFIG.visuals
            self.clipping = DEFAULT_CONFIG.clipping
            self.renderer.upload_cloud(startup_cloud)
            pyglet.clock.schedule_interval(self._tick, 1.0 / 144.0)

        def _tick(self, _dt: float) -> None:
            self.invalid = True

        def on_resize(self, width: int, height: int) -> None:
            if not hasattr(self, "ctx"):
                return
            self.ctx.viewport = (0, 0, width, height)

        def on_draw(self) -> None:
            self.clear()
            self.ctx.clear(0.0, 0.0, 0.0, 1.0)
            aspect_ratio = max(self.width / max(self.height, 1), 1e-4)
            projection = self.camera.projection_matrix(aspect_ratio)
            view = self.camera.view_matrix()
            self.renderer.render(projection, view, self.visuals, self.clipping)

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

    OrbitalWindow()
    pyglet.app.run(interval=1.0 / 144.0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quantum orbital cloud visualizer")
    parser.parse_args(argv)
    run_window()
    return 0

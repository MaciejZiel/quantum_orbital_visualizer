"""Orbit camera shared by the OpenGL and software renderers."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

START_YAW = math.radians(28.0)
START_PITCH = math.radians(-18.0)
BASE_DISTANCE = 4.2
FIELD_OF_VIEW = math.radians(50.0)
NEAR_PLANE = 0.1
FAR_PLANE = 40.0
MIN_ZOOM, MAX_ZOOM = 0.2, 2.0
# At this zoom the largest orbital in the UI (7s) still fits the view vertically.
START_ZOOM = 1.25

# Sampler coordinates are physics axes (z = quantisation axis). Draw z up and y into the screen.
_PHYSICS_TO_SCENE = np.array(
    [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, -1.0, 0.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ],
    dtype=np.float32,
)


def _translation(x: float, y: float, z: float) -> np.ndarray:
    matrix = np.identity(4, dtype=np.float32)
    matrix[:3, 3] = (x, y, z)
    return matrix


def _rotation_x(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array(
        [[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]],
        dtype=np.float32,
    )


def _rotation_y(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array(
        [[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1]],
        dtype=np.float32,
    )


@dataclass
class OrbitCamera:
    yaw: float = START_YAW
    pitch: float = START_PITCH
    pan_x: float = 0.0
    pan_y: float = 0.0
    zoom: float = START_ZOOM

    @property
    def distance(self) -> float:
        return BASE_DISTANCE / math.sqrt(self.zoom)

    def orbit_by(self, dx_pixels: float, dy_pixels: float) -> None:
        self.yaw += dx_pixels * 0.008
        self.pitch = float(np.clip(self.pitch + dy_pixels * 0.008, -1.35, 1.35))

    def pan_by(self, dx_pixels: float, dy_pixels: float) -> None:
        self.pan_x += dx_pixels * 0.0025
        self.pan_y -= dy_pixels * 0.0025

    def set_zoom(self, zoom: float) -> None:
        self.zoom = float(np.clip(zoom, MIN_ZOOM, MAX_ZOOM))

    def zoom_by_wheel(self, steps: float) -> None:
        # Exponential, so a large flick cannot make the factor negative.
        self.set_zoom(self.zoom * math.exp(steps * 0.08))

    def reset(self) -> None:
        self.yaw, self.pitch = START_YAW, START_PITCH
        self.pan_x = self.pan_y = 0.0
        self.zoom = START_ZOOM

    def model_matrix(self) -> np.ndarray:
        return (
            _translation(self.pan_x, self.pan_y, 0.0)
            @ _rotation_x(self.pitch)
            @ _rotation_y(self.yaw)
            @ _PHYSICS_TO_SCENE
        )

    def view_matrix(self) -> np.ndarray:
        return _translation(0.0, 0.0, -self.distance)

    @staticmethod
    def projection_matrix(width: int, height: int) -> np.ndarray:
        aspect = max(width, 1) / max(height, 1)
        f = 1.0 / math.tan(FIELD_OF_VIEW / 2.0)
        near, far = NEAR_PLANE, FAR_PLANE
        return np.array(
            [
                [f / aspect, 0.0, 0.0, 0.0],
                [0.0, f, 0.0, 0.0],
                [0.0, 0.0, (far + near) / (near - far), (2.0 * far * near) / (near - far)],
                [0.0, 0.0, -1.0, 0.0],
            ],
            dtype=np.float32,
        )

    def project(
        self, points: np.ndarray, width: int, height: int
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Project (N, 3) points to pixel coordinates.

        Returns pixel xy, a visibility mask (in front of the camera) and the view depth.
        """
        homogeneous = np.column_stack((points, np.ones(len(points), dtype=np.float32)))
        view = (self.view_matrix() @ self.model_matrix() @ homogeneous.T).T
        clip = (self.projection_matrix(width, height) @ view.T).T
        depth = -view[:, 2]
        visible = depth > NEAR_PLANE
        w = np.where(visible, clip[:, 3], 1.0)
        xy = np.column_stack(
            (
                (clip[:, 0] / w + 1.0) * 0.5 * width,
                (1.0 - clip[:, 1] / w) * 0.5 * height,
            )
        )
        return xy, visible, depth

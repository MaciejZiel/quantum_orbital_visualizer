from __future__ import annotations

from dataclasses import dataclass, field
from math import cos, radians, sin, tan

import numpy as np

from .config import CameraSettings


def _normalize(vector: np.ndarray) -> np.ndarray:
    length = np.linalg.norm(vector)
    if length < 1e-8:
        return vector
    return vector / length


@dataclass(slots=True)
class OrbitCamera:
    distance: float
    min_distance: float
    max_distance: float
    yaw: float = radians(35.0)
    pitch: float = radians(25.0)
    target: np.ndarray = field(default_factory=lambda: np.zeros(3, dtype=np.float32))
    fov_degrees: float = 42.0
    near_plane: float = 0.1
    far_plane: float = 200.0

    @classmethod
    def from_settings(cls, settings: CameraSettings) -> "OrbitCamera":
        return cls(
            distance=settings.distance,
            min_distance=settings.min_distance,
            max_distance=settings.max_distance,
        )

    @property
    def position(self) -> np.ndarray:
        direction = np.array(
            [
                cos(self.pitch) * cos(self.yaw),
                sin(self.pitch),
                cos(self.pitch) * sin(self.yaw),
            ],
            dtype=np.float32,
        )
        return self.target + direction * self.distance

    def view_matrix(self) -> np.ndarray:
        eye = self.position.astype(np.float32, copy=False)
        target = self.target.astype(np.float32, copy=False)
        up = np.array([0.0, 1.0, 0.0], dtype=np.float32)

        forward = _normalize(target - eye)
        right = _normalize(np.cross(forward, up))
        corrected_up = np.cross(right, forward)

        view = np.identity(4, dtype=np.float32)
        view[0, :3] = right
        view[1, :3] = corrected_up
        view[2, :3] = -forward
        view[0, 3] = -np.dot(right, eye)
        view[1, 3] = -np.dot(corrected_up, eye)
        view[2, 3] = np.dot(forward, eye)
        return view

    def projection_matrix(self, aspect_ratio: float) -> np.ndarray:
        focal_length = 1.0 / tan(radians(self.fov_degrees) * 0.5)
        projection = np.zeros((4, 4), dtype=np.float32)
        projection[0, 0] = focal_length / aspect_ratio
        projection[1, 1] = focal_length
        projection[2, 2] = (self.far_plane + self.near_plane) / (
            self.near_plane - self.far_plane
        )
        projection[2, 3] = (2.0 * self.far_plane * self.near_plane) / (
            self.near_plane - self.far_plane
        )
        projection[3, 2] = -1.0
        return projection

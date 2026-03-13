from __future__ import annotations

import math
import sys

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QMouseEvent, QPainter, QPen, QPolygonF, QRadialGradient, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..config import DEFAULT_CONFIG
from ..presets import DEFAULT_PRESET_INDEX, OrbitalPreset, PRESETS
from ..sampling import generate_orbital_cloud
from .theme import apply_app_theme


def _section_card(title: str) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("SectionCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(12)

    title_label = QLabel(title)
    title_label.setObjectName("SectionTitle")
    layout.addWidget(title_label)
    return frame, layout


def _make_readout(value: str) -> QLabel:
    label = QLabel(value)
    label.setObjectName("ValueBadge")
    label.setWordWrap(True)
    return label


class OrbitalPreviewWidget(QWidget):
    def __init__(self, preset: OrbitalPreset, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._preset = preset
        self._phase = 0.0
        self._yaw = 0.0
        self._pitch = 0.0
        self._target_yaw = 0.0
        self._target_pitch = 0.0
        self._zoom = 1.0
        self._target_zoom = 1.0
        self._auto_motion_enabled = True
        self._last_drag_position: QPointF | None = None
        self._base_positions = np.zeros((0, 3), dtype=np.float32)
        self._density = np.zeros((0,), dtype=np.float32)
        self._intensity = np.zeros((0,), dtype=np.float32)
        self._phase_offsets = np.zeros((0,), dtype=np.float32)
        self._drift_dirs = np.zeros((0, 3), dtype=np.float32)
        self._swirl_dirs = np.zeros((0, 3), dtype=np.float32)
        self._bucket_ids = np.zeros((0,), dtype=np.int8)
        self.setObjectName("ViewportFrame")
        self.setMinimumSize(780, 720)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._rebuild_particle_preview()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance_animation)
        self._timer.start(16)

    def set_preset(self, preset: OrbitalPreset) -> None:
        self._preset = preset
        self._rebuild_particle_preview()
        self.update()

    def set_auto_motion_enabled(self, enabled: bool) -> None:
        self._auto_motion_enabled = enabled

    def _advance_animation(self) -> None:
        self._phase = (self._phase + 0.017) % (math.tau * 100.0)
        if self._auto_motion_enabled and self._last_drag_position is None:
            self._target_yaw += 0.0032
            self._target_pitch = math.sin(self._phase * 0.23) * 0.12

        self._yaw += (self._target_yaw - self._yaw) * 0.09
        self._pitch += (self._target_pitch - self._pitch) * 0.09
        self._zoom += (self._target_zoom - self._zoom) * 0.1
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(5, 6, 10))

        rect = self.rect().adjusted(24, 24, -24, -24)
        center = QPointF(rect.center())
        radius = min(rect.width(), rect.height()) * 0.36 * self._zoom
        self._draw_background(painter, rect, center, radius)
        self._draw_particle_cloud(painter, rect, center, radius)
        self._draw_viewport_badges(painter, rect)

    def _rebuild_particle_preview(self) -> None:
        sampling = DEFAULT_CONFIG.sampling
        point_count = max(6_500, min(16_000, self._preset.recommended_sample_count // 18))
        cloud = generate_orbital_cloud(
            orbital=self._preset.orbital,
            settings=sampling,
            point_count=point_count,
            accept_power=sampling.preview_accept_power,
            extent_scale=self._preset.extent_scale,
        )
        if cloud.point_count == 0:
            self._base_positions = np.zeros((0, 3), dtype=np.float32)
            self._density = np.zeros((0,), dtype=np.float32)
            self._intensity = np.zeros((0,), dtype=np.float32)
            self._phase_offsets = np.zeros((0,), dtype=np.float32)
            self._drift_dirs = np.zeros((0, 3), dtype=np.float32)
            self._swirl_dirs = np.zeros((0, 3), dtype=np.float32)
            self._bucket_ids = np.zeros((0,), dtype=np.int8)
            return

        radial_extent = float(np.quantile(np.linalg.norm(cloud.positions, axis=1), 0.995) + 1e-6)
        positions = (cloud.positions / radial_extent).astype(np.float32, copy=False)
        density = np.clip(cloud.density, 0.0, 1.0).astype(np.float32, copy=False)
        intensity = np.clip(cloud.intensity, 0.0, 1.0).astype(np.float32, copy=False)

        anchor = positions @ np.array([11.37, 7.91, 5.63], dtype=np.float32)
        phase_offsets = np.mod(anchor * 3.17 + density * 6.4, math.tau).astype(np.float32, copy=False)

        drift_dirs = np.stack(
            (
                np.sin(anchor * 0.71 + positions[:, 1] * 5.2),
                np.cos(anchor * 1.09 - positions[:, 2] * 4.7),
                np.sin(anchor * 0.43 + positions[:, 0] * 6.1),
            ),
            axis=1,
        ).astype(np.float32, copy=False)
        drift_dirs /= np.maximum(np.linalg.norm(drift_dirs, axis=1, keepdims=True), 1e-6)

        swirl_dirs = np.cross(positions, drift_dirs)
        swirl_dirs /= np.maximum(np.linalg.norm(swirl_dirs, axis=1, keepdims=True), 1e-6)

        intensity_response = np.clip(np.power(intensity, 0.72), 0.0, 1.0)
        bucket_ids = np.clip(np.floor(intensity_response * 6.0), 0, 5).astype(np.int8, copy=False)

        self._base_positions = positions
        self._density = density
        self._intensity = intensity
        self._phase_offsets = phase_offsets
        self._drift_dirs = drift_dirs
        self._swirl_dirs = swirl_dirs.astype(np.float32, copy=False)
        self._bucket_ids = bucket_ids

    def _draw_background(self, painter: QPainter, rect: QRectF, center: QPointF, radius: float) -> None:
        vignette = QRadialGradient(center, max(rect.width(), rect.height()) * 0.58)
        vignette.setColorAt(0.0, QColor(14, 12, 21, 255))
        vignette.setColorAt(0.45, QColor(9, 8, 15, 245))
        vignette.setColorAt(1.0, QColor(2, 3, 6, 255))
        painter.fillRect(rect, QBrush(vignette))

        drift_center = QPointF(
            center.x() + math.sin(self._phase * 0.18 + self._yaw) * radius * 0.08 + self._yaw * radius * 0.18,
            center.y() - math.cos(self._phase * 0.22) * radius * 0.05 + self._pitch * radius * 0.42,
        )
        outer = QRadialGradient(drift_center, radius * 1.6)
        outer.setColorAt(0.0, QColor(116, 23, 255, 38))
        outer.setColorAt(0.32, QColor(192, 41, 170, 28))
        outer.setColorAt(0.7, QColor(255, 102, 40, 12))
        outer.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(outer))
        painter.drawEllipse(drift_center, radius * 1.6, radius * 1.45)

    def _draw_particle_cloud(self, painter: QPainter, rect: QRectF, center: QPointF, radius: float) -> None:
        if self._base_positions.shape[0] == 0:
            return

        drift_phase = self._phase * 0.92 + self._phase_offsets
        shimmer_phase = self._phase * 0.53 + self._phase_offsets * 1.73
        outer_weight = 1.0 - self._intensity
        drift_amount = 0.012 + outer_weight * 0.022
        shimmer_amount = 0.006 + outer_weight * 0.013

        animated_positions = (
            self._base_positions
            + self._drift_dirs * (np.sin(drift_phase)[:, None] * drift_amount[:, None])
            + self._swirl_dirs * (np.cos(shimmer_phase)[:, None] * shimmer_amount[:, None])
        )

        cos_yaw = math.cos(self._yaw)
        sin_yaw = math.sin(self._yaw)
        cos_pitch = math.cos(self._pitch)
        sin_pitch = math.sin(self._pitch)

        x1 = animated_positions[:, 0] * cos_yaw + animated_positions[:, 2] * sin_yaw
        z1 = -animated_positions[:, 0] * sin_yaw + animated_positions[:, 2] * cos_yaw
        y2 = animated_positions[:, 1] * cos_pitch - z1 * sin_pitch
        z2 = animated_positions[:, 1] * sin_pitch + z1 * cos_pitch

        camera_distance = 3.35
        depth = z2 + camera_distance
        visible_mask = depth > 0.55
        if not np.any(visible_mask):
            return

        projection = radius * 0.96 / np.maximum(depth, 0.55)
        screen_x = center.x() + x1 * projection
        screen_y = center.y() - y2 * projection

        visible_mask &= (
            (screen_x >= rect.left() - radius * 0.12)
            & (screen_x <= rect.right() + radius * 0.12)
            & (screen_y >= rect.top() - radius * 0.12)
            & (screen_y <= rect.bottom() + radius * 0.12)
        )
        if not np.any(visible_mask):
            return

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode_Plus)

        halo_specs = (
            (QColor(90, 34, 255, 14), 4.6),
            (QColor(154, 44, 255, 16), 4.3),
            (QColor(226, 46, 182, 18), 4.0),
            (QColor(255, 92, 82, 18), 3.7),
            (QColor(255, 162, 68, 20), 3.2),
            (QColor(255, 225, 148, 24), 2.8),
        )
        core_specs = (
            QColor(150, 80, 255, 30),
            QColor(214, 76, 246, 36),
            QColor(255, 86, 170, 42),
            QColor(255, 112, 72, 48),
            QColor(255, 206, 102, 62),
            QColor(255, 246, 232, 84),
        )
        sparkle_specs = (
            None,
            None,
            None,
            None,
            None,
            QColor(255, 252, 245, 92),
        )

        visible_buckets = self._bucket_ids[visible_mask]
        visible_x = screen_x[visible_mask]
        visible_y = screen_y[visible_mask]

        for bucket_index, (color, width) in enumerate(halo_specs):
            bucket_mask = visible_buckets == bucket_index
            if not np.any(bucket_mask):
                continue
            points = QPolygonF(
                [QPointF(float(x), float(y)) for x, y in zip(visible_x[bucket_mask], visible_y[bucket_mask])]
            )
            painter.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPoints(points)

        for bucket_index, color in enumerate(core_specs):
            bucket_mask = visible_buckets == bucket_index
            if not np.any(bucket_mask):
                continue
            width = 0.95 + bucket_index * 0.12
            points = QPolygonF(
                [QPointF(float(x), float(y)) for x, y in zip(visible_x[bucket_mask], visible_y[bucket_mask])]
            )
            painter.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPoints(points)

        hot_mask = visible_mask & (self._intensity > 0.9)
        if np.any(hot_mask):
            sparkle_points = QPolygonF(
                [QPointF(float(x), float(y)) for x, y in zip(screen_x[hot_mask], screen_y[hot_mask])]
            )
            painter.setPen(QPen(sparkle_specs[-1], 0.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPoints(sparkle_points)

        painter.restore()

    def _draw_viewport_badges(self, painter: QPainter, rect: QRectF) -> None:
        badge_rect = QRectF(rect.left() + 18, rect.bottom() - 54, 380, 36)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(16, 19, 29, 195))
        painter.drawRoundedRect(badge_rect, 14, 14)
        painter.setPen(QColor(255, 243, 222))
        painter.drawText(
            badge_rect.adjusted(14, 0, -14, 0),
            Qt.AlignVCenter | Qt.AlignLeft,
            f"Particle preview · drag to orbit · wheel to zoom · {self._preset.display_name}",
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._last_drag_position = event.position()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._last_drag_position is None:
            super().mouseMoveEvent(event)
            return
        delta = event.position() - self._last_drag_position
        self._last_drag_position = event.position()
        self._target_yaw += delta.x() * 0.006
        self._target_pitch = max(-0.45, min(0.45, self._target_pitch + delta.y() * 0.0038))
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._last_drag_position = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        delta = event.angleDelta().y() / 120.0
        self._target_zoom = max(0.78, min(1.36, self._target_zoom + delta * 0.05))
        event.accept()


class ProductDemoWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(DEFAULT_CONFIG.window.caption)
        self.resize(DEFAULT_CONFIG.window.width, DEFAULT_CONFIG.window.height)
        self.setMinimumSize(1280, 820)

        self._preset = PRESETS[DEFAULT_PRESET_INDEX]

        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        side_panel = self._build_side_panel()
        side_panel.setObjectName("SidePanel")
        root_layout.addWidget(side_panel, 0)

        self.viewport = OrbitalPreviewWidget(self._preset)
        root_layout.addWidget(self.viewport, 1)

        self.preset_combo.setCurrentIndex(DEFAULT_PRESET_INDEX)
        self._apply_preset(self._preset)

    def _build_side_panel(self) -> QWidget:
        wrapper = QFrame()
        wrapper.setFixedWidth(386)

        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        layout.addWidget(scroll)

        container = QWidget()
        scroll.setWidget(container)
        panel = QVBoxLayout(container)
        panel.setContentsMargins(22, 24, 22, 24)
        panel.setSpacing(18)

        hero, hero_layout = _section_card("Orbital Demo")
        title = QLabel("Quantum Orbital")
        title.setObjectName("HeroTitle")
        subtitle = QLabel("Rebuild shell for a polished desktop experience with a dedicated control panel and animated viewport.")
        subtitle.setObjectName("HeroSubtitle")
        subtitle.setWordWrap(True)
        hero_layout.addWidget(title)
        hero_layout.addWidget(subtitle)
        self.active_preset_badge = _make_readout("")
        hero_layout.addWidget(self.active_preset_badge)
        panel.addWidget(hero)

        presets_card, presets_layout = _section_card("Presets")
        self.preset_combo = QComboBox()
        for preset in PRESETS:
            self.preset_combo.addItem(preset.display_name, preset)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        presets_layout.addWidget(self.preset_combo)
        self.preset_description = QLabel("")
        self.preset_description.setObjectName("DescriptionText")
        self.preset_description.setWordWrap(True)
        presets_layout.addWidget(self.preset_description)
        panel.addWidget(presets_card)

        orbital_card, orbital_layout = _section_card("Orbital")
        orbital_form = QFormLayout()
        orbital_form.setLabelAlignment(Qt.AlignLeft)
        orbital_form.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
        orbital_form.setHorizontalSpacing(12)
        orbital_form.setVerticalSpacing(10)
        self.n_spin = QSpinBox()
        self.l_spin = QSpinBox()
        self.m_spin = QSpinBox()
        for spin in (self.n_spin, self.l_spin, self.m_spin):
            spin.setRange(-9, 9)
            spin.setReadOnly(True)
            spin.setButtonSymbols(QSpinBox.NoButtons)
        orbital_form.addRow("Principal n", self.n_spin)
        orbital_form.addRow("Angular l", self.l_spin)
        orbital_form.addRow("Magnetic m", self.m_spin)
        orbital_layout.addLayout(orbital_form)
        panel.addWidget(orbital_card)

        rendering_card, rendering_layout = _section_card("Rendering")
        self.glow_slider = self._make_slider(0, 100, 64)
        self.exposure_slider = self._make_slider(0, 100, 58)
        self.contrast_slider = self._make_slider(0, 100, 72)
        rendering_layout.addWidget(QLabel("Glow intensity"))
        rendering_layout.addWidget(self.glow_slider)
        rendering_layout.addWidget(QLabel("Exposure"))
        rendering_layout.addWidget(self.exposure_slider)
        rendering_layout.addWidget(QLabel("Density contrast"))
        rendering_layout.addWidget(self.contrast_slider)
        panel.addWidget(rendering_card)

        animation_card, animation_layout = _section_card("Animation")
        self.auto_rotate_toggle = QCheckBox("Enable gentle auto-rotation")
        self.auto_rotate_toggle.setChecked(True)
        self.auto_rotate_toggle.toggled.connect(self._on_auto_motion_toggled)
        self.drift_slider = self._make_slider(0, 100, 54)
        self.shimmer_slider = self._make_slider(0, 100, 63)
        animation_layout.addWidget(self.auto_rotate_toggle)
        animation_layout.addWidget(QLabel("Cloud drift"))
        animation_layout.addWidget(self.drift_slider)
        animation_layout.addWidget(QLabel("Shimmer"))
        animation_layout.addWidget(self.shimmer_slider)
        panel.addWidget(animation_card)

        camera_card, camera_layout = _section_card("Camera")
        self.camera_speed = QDoubleSpinBox()
        self.camera_speed.setRange(0.1, 2.0)
        self.camera_speed.setSingleStep(0.05)
        self.camera_speed.setValue(0.85)
        self.camera_speed.setReadOnly(True)
        self.camera_speed.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.camera_hint = QLabel("Next rebuild step: damped orbit camera and cinematic idle motion in the new viewport.")
        self.camera_hint.setObjectName("MutedText")
        self.camera_hint.setWordWrap(True)
        camera_layout.addWidget(QLabel("Orbit feel"))
        camera_layout.addWidget(self.camera_speed)
        camera_layout.addWidget(self.camera_hint)
        panel.addWidget(camera_card)

        clipping_card, clipping_layout = _section_card("Clipping")
        clipping_form = QFormLayout()
        clipping_form.addRow("X", _make_readout("-1.00 … 1.00"))
        clipping_form.addRow("Y", _make_readout("-1.00 … 1.00"))
        clipping_form.addRow("Z", _make_readout("-1.00 … 1.00"))
        clipping_layout.addLayout(clipping_form)
        panel.addWidget(clipping_card)

        export_card, export_layout = _section_card("Export")
        export_hint = QLabel("High-resolution screenshots and animation export will return after the viewport rebuild.")
        export_hint.setObjectName("MutedText")
        export_hint.setWordWrap(True)
        export_button = QPushButton("Export Screenshot")
        export_button.setEnabled(False)
        export_layout.addWidget(export_hint)
        export_layout.addWidget(export_button)
        panel.addWidget(export_card)
        panel.addStretch(1)
        return wrapper

    def _make_slider(self, minimum: int, maximum: int, value: int) -> QSlider:
        slider = QSlider(Qt.Horizontal)
        slider.setRange(minimum, maximum)
        slider.setValue(value)
        return slider

    def _on_preset_changed(self, index: int) -> None:
        preset = self.preset_combo.itemData(index)
        if isinstance(preset, OrbitalPreset):
            self._apply_preset(preset)

    def _apply_preset(self, preset: OrbitalPreset) -> None:
        self._preset = preset
        self.active_preset_badge.setText(f"Active preset · {preset.display_name}")
        self.preset_description.setText(preset.description)
        self.n_spin.setValue(preset.orbital.n)
        self.l_spin.setValue(preset.orbital.l)
        self.m_spin.setValue(preset.orbital.m)
        self.viewport.set_preset(preset)
        self.viewport.set_auto_motion_enabled(self.auto_rotate_toggle.isChecked())

    def _on_auto_motion_toggled(self, enabled: bool) -> None:
        self.viewport.set_auto_motion_enabled(enabled)


def run_desktop_shell(auto_quit_ms: int | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    apply_app_theme(app)

    window = ProductDemoWindow()
    window.show()

    if auto_quit_ms is not None:
        QTimer.singleShot(auto_quit_ms, app.quit)

    return app.exec()

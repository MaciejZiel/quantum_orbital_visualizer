from __future__ import annotations

import math
import sys

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QMouseEvent, QPainter, QPainterPath, QPen, QRadialGradient, QWheelEvent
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
        self.setObjectName("ViewportFrame")
        self.setMinimumSize(780, 720)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance_animation)
        self._timer.start(16)

    def set_preset(self, preset: OrbitalPreset) -> None:
        self._preset = preset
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
        self._draw_orbital_shape(painter, center, radius)
        self._draw_viewport_badges(painter, rect)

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

    def _draw_orbital_shape(self, painter: QPainter, center: QPointF, radius: float) -> None:
        orbital = self._preset.orbital
        pulse = 0.96 + math.sin(self._phase * 0.9) * 0.04

        if orbital.l == 0 and orbital.n == 1:
            self._draw_glow(painter, center, radius * 0.72 * pulse, (1.0, 1.0))
            self._draw_glow(painter, center, radius * 0.28 * pulse, (1.0, 1.0), hot=True)
            return

        if orbital.l == 0 and orbital.n == 2:
            self._draw_glow(painter, center, radius * 0.92 * pulse, (1.0, 1.0))
            painter.setBrush(QColor(5, 6, 10, 220))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(center, radius * 0.36, radius * 0.36)
            self._draw_glow(painter, center, radius * 0.30 * pulse, (1.0, 1.0), hot=True)
            return

        if orbital.l == 1:
            phase = math.sin(self._phase * 0.75) * radius * 0.025
            lobes = (
                self._project_point(center, radius, 0.0, -0.56 - phase / radius),
                self._project_point(center, radius, 0.0, 0.56 + phase / radius),
            )
            for lobe_center in lobes:
                self._draw_glow(painter, lobe_center, radius * 0.56 * pulse, (0.92, 1.14))
                self._draw_glow(painter, lobe_center, radius * 0.20 * pulse, (0.95, 1.10), hot=True)
            painter.setBrush(QColor(5, 6, 10, 210))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(
                QRectF(center.x() - radius * 0.08, center.y() - radius * 0.82, radius * 0.16, radius * 1.64),
                18,
                18,
            )
            return

        if orbital.l == 2 and orbital.m == 0:
            phase = math.sin(self._phase * 0.82) * radius * 0.03
            top = self._project_point(center, radius, 0.0, -0.62 - phase / radius)
            bottom = self._project_point(center, radius, 0.0, 0.62 + phase / radius)
            self._draw_glow(painter, top, radius * 0.48 * pulse, (0.92, 1.18))
            self._draw_glow(painter, bottom, radius * 0.48 * pulse, (0.92, 1.18))
            self._draw_ring(painter, center, radius * 0.60, radius * 0.24)
            return

        lobe_angle = 0.0 if orbital.m > 0 else math.pi / 4.0
        for index in range(4):
            angle = lobe_angle + index * math.pi * 0.5
            drift = math.sin(self._phase * 0.7 + index * 0.6) * radius * 0.018
            lobe_center = self._project_point(
                center,
                radius,
                math.cos(angle) * (0.60 + drift / radius),
                math.sin(angle) * (0.60 + drift / radius),
            )
            self._draw_glow(painter, lobe_center, radius * 0.36 * pulse, (1.0, 1.0))
            self._draw_glow(painter, lobe_center, radius * 0.16 * pulse, (1.0, 1.0), hot=True)

    def _project_point(self, center: QPointF, radius: float, nx: float, ny: float) -> QPointF:
        cos_yaw = math.cos(self._yaw)
        sin_yaw = math.sin(self._yaw)
        rotated_x = nx * cos_yaw - ny * sin_yaw
        rotated_y = nx * sin_yaw + ny * cos_yaw
        return QPointF(
            center.x() + rotated_x * radius + self._yaw * radius * 0.24,
            center.y() + rotated_y * radius * (0.92 + abs(self._pitch) * 0.18) + self._pitch * radius * 0.58,
        )

    def _draw_glow(
        self,
        painter: QPainter,
        center: QPointF,
        radius: float,
        stretch: tuple[float, float],
        hot: bool = False,
    ) -> None:
        painter.save()
        painter.translate(center)
        painter.scale(stretch[0], stretch[1])
        painter.translate(-center)

        gradient = QRadialGradient(center, radius)
        gradient.setColorAt(0.0, QColor(255, 248, 230, 245 if hot else 170))
        gradient.setColorAt(0.16, QColor(255, 215, 78, 225 if hot else 145))
        gradient.setColorAt(0.36, QColor(255, 90, 38, 155))
        gradient.setColorAt(0.64, QColor(214, 46, 160, 96))
        gradient.setColorAt(0.88, QColor(122, 28, 255, 42))
        gradient.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawEllipse(center, radius, radius)
        painter.restore()

    def _draw_ring(self, painter: QPainter, center: QPointF, width_radius: float, height_radius: float) -> None:
        rect = QRectF(
            center.x() - width_radius,
            center.y() - height_radius,
            width_radius * 2.0,
            height_radius * 2.0,
        )
        path = QPainterPath()
        path.addEllipse(rect)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(178, 35, 238, 110))
        gradient.setColorAt(0.35, QColor(255, 110, 40, 128))
        gradient.setColorAt(0.75, QColor(255, 224, 120, 120))
        gradient.setColorAt(1.0, QColor(198, 52, 174, 96))
        painter.setPen(
            QPen(QBrush(gradient), max(12.0, rect.height() * 0.42), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        )
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)

    def _draw_viewport_badges(self, painter: QPainter, rect: QRectF) -> None:
        badge_rect = QRectF(rect.left() + 18, rect.bottom() - 54, 380, 36)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(16, 19, 29, 195))
        painter.drawRoundedRect(badge_rect, 14, 14)
        painter.setPen(QColor(255, 243, 222))
        painter.drawText(
            badge_rect.adjusted(14, 0, -14, 0),
            Qt.AlignVCenter | Qt.AlignLeft,
            f"Drag to orbit · wheel to zoom · {self._preset.display_name}",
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

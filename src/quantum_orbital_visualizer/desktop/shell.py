from __future__ import annotations

import math
import sys
import time
from dataclasses import replace

import moderngl
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QMouseEvent, QSurfaceFormat, QWheelEvent
from PySide6.QtOpenGLWidgets import QOpenGLWidget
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

from ..camera import OrbitCamera
from ..config import DEFAULT_CONFIG, VisualSettings
from ..presets import DEFAULT_PRESET_INDEX, OrbitalPreset, PRESETS
from ..rendering import CloudPostprocess, PointCloudRenderer
from ..sampling import CloudData, generate_orbital_cloud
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


class OrbitalPreviewWidget(QOpenGLWidget):
    def __init__(self, preset: OrbitalPreset, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._preset = preset
        self._visuals = self._visuals_for_preset(preset)
        self._auto_motion_enabled = True
        self._last_drag_position: QPointF | None = None
        self._ctx: moderngl.Context | None = None
        self._renderer: PointCloudRenderer | None = None
        self._postprocess: CloudPostprocess | None = None
        self._pending_cloud = self._build_cloud(preset)
        self._gl_failed = False
        self._start_time = time.perf_counter()
        self._camera = OrbitCamera.from_settings(DEFAULT_CONFIG.camera)
        self._target_yaw = self._camera.yaw
        self._target_pitch = self._camera.pitch
        self._target_distance = self._camera.distance
        self._rest_pitch = self._camera.pitch
        self._idle_phase = 0.0
        self.setObjectName("ViewportFrame")
        self.setMinimumSize(780, 720)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setUpdateBehavior(QOpenGLWidget.NoPartialUpdate)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance_animation)
        self._timer.start(16)

    def set_preset(self, preset: OrbitalPreset) -> None:
        self._preset = preset
        self._visuals = self._visuals_for_preset(preset)
        self._pending_cloud = self._build_cloud(preset)
        if self._renderer is not None:
            self.makeCurrent()
            try:
                self._renderer.upload_cloud(self._pending_cloud)
            finally:
                self.doneCurrent()
        self.update()

    def set_auto_motion_enabled(self, enabled: bool) -> None:
        self._auto_motion_enabled = enabled

    def _advance_animation(self) -> None:
        self._idle_phase = (self._idle_phase + 0.016) % (math.tau * 100.0)
        if self._auto_motion_enabled and self._last_drag_position is None:
            self._target_yaw += 0.0026
            self._target_pitch = self._rest_pitch + math.sin(self._idle_phase * 0.21) * 0.07

        self._camera.yaw += (self._target_yaw - self._camera.yaw) * 0.1
        self._camera.pitch += (self._target_pitch - self._camera.pitch) * 0.1
        self._camera.distance += (self._target_distance - self._camera.distance) * 0.12
        self.update()

    def _build_cloud(self, preset: OrbitalPreset) -> CloudData:
        sampling = DEFAULT_CONFIG.sampling
        point_count = min(sampling.preview_points, max(36_000, preset.recommended_sample_count // 3))
        return generate_orbital_cloud(
            orbital=preset.orbital,
            settings=sampling,
            point_count=point_count,
            accept_power=sampling.preview_accept_power,
            extent_scale=preset.extent_scale,
        )

    def _visuals_for_preset(self, preset: OrbitalPreset) -> VisualSettings:
        return replace(
            DEFAULT_CONFIG.visuals,
            point_size=preset.point_size,
            glow_intensity=preset.glow_intensity
            if preset.glow_intensity is not None
            else DEFAULT_CONFIG.visuals.glow_intensity,
            density_power=preset.density_power,
            color_bias=preset.color_bias
            if preset.color_bias is not None
            else DEFAULT_CONFIG.visuals.color_bias,
            exposure=preset.exposure if preset.exposure is not None else DEFAULT_CONFIG.visuals.exposure,
        )

    def initializeGL(self) -> None:  # noqa: N802
        try:
            self._ctx = moderngl.create_context()
            self._ctx.gc_mode = "auto"
            self._renderer = PointCloudRenderer(self._ctx)
            self._postprocess = CloudPostprocess(self._ctx, self._framebuffer_size())
            self._renderer.upload_cloud(self._pending_cloud)
        except Exception:
            self._gl_failed = True
            self._ctx = None
            self._renderer = None
            self._postprocess = None

    def resizeGL(self, width: int, height: int) -> None:  # noqa: N802
        if self._postprocess is not None:
            self._postprocess.resize(max(1, int(width * self.devicePixelRatioF())), max(1, int(height * self.devicePixelRatioF())))

    def paintGL(self) -> None:  # noqa: N802
        if self._gl_failed or self._renderer is None or self._postprocess is None:
            return

        self._postprocess.begin_scene()
        aspect_ratio = max(1.0, self.width() / max(1.0, self.height()))
        self._renderer.render(
            projection_matrix=self._camera.projection_matrix(aspect_ratio),
            view_matrix=self._camera.view_matrix(),
            visuals=self._visuals,
            clipping=DEFAULT_CONFIG.clipping,
            time_seconds=time.perf_counter() - self._start_time,
        )
        self._postprocess.composite_to_screen()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._timer.stop()
        super().closeEvent(event)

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
        self._target_yaw += delta.x() * DEFAULT_CONFIG.camera.orbit_sensitivity
        self._target_pitch = max(
            math.radians(-72.0),
            min(math.radians(72.0), self._target_pitch + delta.y() * DEFAULT_CONFIG.camera.orbit_sensitivity),
        )
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._last_drag_position = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        delta = event.angleDelta().y() / 120.0
        zoom_factor = math.exp(-delta * DEFAULT_CONFIG.camera.zoom_sensitivity * 0.1)
        self._target_distance = max(
            DEFAULT_CONFIG.camera.min_distance,
            min(DEFAULT_CONFIG.camera.max_distance, self._target_distance * zoom_factor),
        )
        event.accept()

    def _framebuffer_size(self) -> tuple[int, int]:
        return (
            max(1, int(self.width() * self.devicePixelRatioF())),
            max(1, int(self.height() * self.devicePixelRatioF())),
        )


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
        subtitle = QLabel("GPU particle viewport with a dedicated control panel and cinematic idle motion.")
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
        self.camera_hint = QLabel("Viewport rendering is now GPU batched; interaction stays on the Qt main thread and only updates camera state.")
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


def _configure_gl_surface() -> None:
    format = QSurfaceFormat()
    format.setRenderableType(QSurfaceFormat.OpenGL)
    format.setVersion(3, 3)
    format.setProfile(QSurfaceFormat.CoreProfile)
    format.setDepthBufferSize(24)
    format.setStencilBufferSize(8)
    format.setSwapBehavior(QSurfaceFormat.DoubleBuffer)
    format.setSamples(0)
    QSurfaceFormat.setDefaultFormat(format)


def run_desktop_shell(auto_quit_ms: int | None = None) -> int:
    if QApplication.instance() is None:
        _configure_gl_surface()
    app = QApplication.instance() or QApplication(sys.argv)
    apply_app_theme(app)

    window = ProductDemoWindow()
    window.show()

    if auto_quit_ms is not None:
        QTimer.singleShot(auto_quit_ms, app.quit)

    return app.exec()

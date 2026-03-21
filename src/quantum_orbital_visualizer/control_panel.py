from __future__ import annotations

import random

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .orbital_parameters import OrbitalParameters, PRESET_STATES


class OrbitalControlPanel(QWidget):
    parameters_changed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("controlPanel")
        self.setMinimumWidth(320)
        self.setMaximumWidth(360)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(16)

        title = QLabel("Orbital Controls")
        title.setObjectName("panelTitle")

        subtitle = QLabel(
            "Adjust the quantum state, motion, and cloud styling without leaving the main view."
        )
        subtitle.setWordWrap(True)
        subtitle.setObjectName("panelSubtitle")

        root.addWidget(title)
        root.addWidget(subtitle)
        root.addWidget(self._build_quantum_group())
        root.addWidget(self._build_motion_group())
        root.addWidget(self._build_appearance_group())
        root.addStretch(1)
        root.addWidget(self._build_footer())

        self._sync_quantum_bounds(self.n_spin.value())
        self._connect_parameter_controls()
        self.randomize_button.clicked.connect(self._randomize_seed)

    def _build_quantum_group(self) -> QGroupBox:
        group = QGroupBox("Quantum State")
        layout = QFormLayout(group)
        layout.setSpacing(12)

        self.preset_combo = QComboBox()
        self.preset_combo.addItems(PRESET_STATES)
        self.preset_combo.setCurrentText("Hydrogen 3d")

        self.n_spin = QSpinBox()
        self.n_spin.setRange(1, 7)
        self.n_spin.setValue(3)
        self.n_spin.valueChanged.connect(self._sync_quantum_bounds)

        self.l_spin = QSpinBox()
        self.l_spin.setRange(0, 2)
        self.l_spin.setValue(2)
        self.l_spin.valueChanged.connect(self._sync_m_bounds)

        self.m_spin = QSpinBox()
        self.m_spin.setRange(-2, 2)
        self.m_spin.setValue(1)

        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(0, 999_999)
        self.seed_spin.setValue(7)

        layout.addRow("Preset", self.preset_combo)
        layout.addRow("n", self.n_spin)
        layout.addRow("l", self.l_spin)
        layout.addRow("m", self.m_spin)
        layout.addRow("Seed", self.seed_spin)
        return group

    def _build_motion_group(self) -> QGroupBox:
        group = QGroupBox("Motion")
        layout = QVBoxLayout(group)
        layout.setSpacing(12)

        self.auto_rotate_checkbox = QCheckBox("Auto rotate")
        self.auto_rotate_checkbox.setChecked(True)
        layout.addWidget(self.auto_rotate_checkbox)

        (
            rotation_row,
            self.rotation_slider,
            self.rotation_value,
        ) = self._build_slider(
            "Rotation speed", 0, 100, 34, "0.34x"
        )
        self.rotation_slider.valueChanged.connect(
            lambda value: self.rotation_value.setText(f"{value / 100:.2f}x")
        )
        layout.addWidget(rotation_row)

        zoom_row, self.zoom_slider, self.zoom_value = self._build_slider(
            "Zoom", 20, 200, 145, "1.45x"
        )
        self.zoom_slider.valueChanged.connect(
            lambda value: self.zoom_value.setText(f"{value / 100:.2f}x")
        )
        layout.addWidget(zoom_row)

        return group

    def _build_appearance_group(self) -> QGroupBox:
        group = QGroupBox("Appearance")
        layout = QVBoxLayout(group)
        layout.setSpacing(12)

        (
            particle_row,
            self.particle_slider,
            self.particle_value,
        ) = self._build_slider(
            "Particle count", 10, 200, 120, "120k"
        )
        self.particle_slider.valueChanged.connect(
            lambda value: self.particle_value.setText(f"{value}k")
        )

        glow_row, self.glow_slider, self.glow_value = self._build_slider(
            "Glow", 0, 100, 72, "72%"
        )
        self.glow_slider.valueChanged.connect(
            lambda value: self.glow_value.setText(f"{value}%")
        )

        contrast_row, self.contrast_slider, self.contrast_value = self._build_slider(
            "Contrast", 0, 100, 58, "58%"
        )
        self.contrast_slider.valueChanged.connect(
            lambda value: self.contrast_value.setText(f"{value}%")
        )

        layout.addWidget(particle_row)
        layout.addWidget(glow_row)
        layout.addWidget(contrast_row)
        return group

    def _build_footer(self) -> QWidget:
        footer = QFrame()
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self.randomize_button = QPushButton("Randomize Seed")
        self.reset_button = QPushButton("Reset View")

        layout.addWidget(self.randomize_button)
        layout.addWidget(self.reset_button)
        return footer

    def _build_slider(
        self,
        label: str,
        minimum: int,
        maximum: int,
        value: int,
        value_text: str,
    ) -> tuple[QFrame, QSlider, QLabel]:
        container = QFrame()
        container.setObjectName("sliderRow")
        layout = QHBoxLayout(container)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(12)

        title = QLabel(label)
        title.setObjectName("sliderLabel")

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(minimum, maximum)
        slider.setValue(value)

        value_label = QLabel(value_text)
        value_label.setObjectName("sliderValue")
        value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(title, 0)
        layout.addWidget(slider, 1)
        layout.addWidget(value_label, 0)
        return container, slider, value_label

    def current_parameters(self) -> OrbitalParameters:
        return OrbitalParameters(
            preset=self.preset_combo.currentText(),
            n=self.n_spin.value(),
            l=self.l_spin.value(),
            m=self.m_spin.value(),
            seed=self.seed_spin.value(),
            particle_count=self.particle_slider.value() * 1_000,
            glow=self.glow_slider.value() / 100.0,
            contrast=self.contrast_slider.value() / 100.0,
        )

    def _connect_parameter_controls(self) -> None:
        self.preset_combo.currentTextChanged.connect(self._apply_preset)

        parameter_widgets = [
            self.n_spin,
            self.l_spin,
            self.m_spin,
            self.seed_spin,
            self.particle_slider,
            self.glow_slider,
            self.contrast_slider,
        ]
        for widget in parameter_widgets:
            widget.valueChanged.connect(self._emit_parameters_changed)

    def _apply_preset(self, preset_name: str) -> None:
        n, l, m = PRESET_STATES[preset_name]
        blockers = [
            QSignalBlocker(self.n_spin),
            QSignalBlocker(self.l_spin),
            QSignalBlocker(self.m_spin),
        ]
        self.n_spin.setValue(n)
        self.l_spin.setValue(l)
        self.m_spin.setValue(m)
        del blockers
        self._sync_quantum_bounds(self.n_spin.value())
        self._emit_parameters_changed()

    def _emit_parameters_changed(self) -> None:
        self.parameters_changed.emit(self.current_parameters())

    def _randomize_seed(self) -> None:
        self.seed_spin.setValue(random.randint(0, 999_999))

    def _sync_quantum_bounds(self, n: int) -> None:
        self.l_spin.setMaximum(max(0, n - 1))
        if self.l_spin.value() > self.l_spin.maximum():
            self.l_spin.setValue(self.l_spin.maximum())
        self._sync_m_bounds(self.l_spin.value())

    def _sync_m_bounds(self, l: int) -> None:
        self.m_spin.setRange(-l, l)
        if self.m_spin.value() < -l:
            self.m_spin.setValue(-l)
        if self.m_spin.value() > l:
            self.m_spin.setValue(l)

from __future__ import annotations

from PySide6.QtCore import Qt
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


class OrbitalControlPanel(QWidget):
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
            "Kontroluj stan kwantowy, ruch i wyglad chmury bez przechodzenia do osobnych okien."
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

    def _build_quantum_group(self) -> QGroupBox:
        group = QGroupBox("Quantum State")
        layout = QFormLayout(group)
        layout.setSpacing(12)

        self.preset_combo = QComboBox()
        self.preset_combo.addItems(
            [
                "Hydrogen 1s",
                "Hydrogen 2p",
                "Hydrogen 3d",
                "Neon-style Glow",
            ]
        )

        self.n_spin = QSpinBox()
        self.n_spin.setRange(1, 7)
        self.n_spin.setValue(2)
        self.n_spin.valueChanged.connect(self._sync_quantum_bounds)

        self.l_spin = QSpinBox()
        self.l_spin.setRange(0, 1)
        self.l_spin.setValue(1)
        self.l_spin.valueChanged.connect(self._sync_m_bounds)

        self.m_spin = QSpinBox()
        self.m_spin.setRange(-1, 1)
        self.m_spin.setValue(0)

        layout.addRow("Preset", self.preset_combo)
        layout.addRow("n", self.n_spin)
        layout.addRow("l", self.l_spin)
        layout.addRow("m", self.m_spin)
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
            "Zoom", 20, 200, 100, "1.00x"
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

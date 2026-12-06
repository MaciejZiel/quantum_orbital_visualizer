from __future__ import annotations

import random

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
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

from .camera import START_ZOOM
from .orbital_parameters import PRESET_STATES, OrbitalParameters
from .orbital_sampler import NEGATIVE_COLORS, POSITIVE_COLORS, mean_radius, orbital_label

# Resampling 200k points takes 0.1-0.2 s, so wait for the slider to pause first.
PARTICLE_DEBOUNCE_MS = 200


class OrbitalControlPanel(QWidget):
    parameters_changed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("controlPanel")
        self.setMinimumWidth(320)
        self.setMaximumWidth(360)

        self._emit_timer = QTimer(self)
        self._emit_timer.setSingleShot(True)
        self._emit_timer.timeout.connect(self._emit_parameters_changed)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(8)

        title = QLabel("Hydrogen orbitals")
        title.setObjectName("panelTitle")
        self.state_summary = QLabel()
        self.state_summary.setObjectName("stateSummary")

        self.legend = QLabel(_legend_html())
        self.legend.setObjectName("legend")
        self.legend.setWordWrap(True)

        root.addWidget(title)
        root.addWidget(self.state_summary)
        root.addWidget(self.legend)
        root.addWidget(self._build_quantum_group())
        root.addWidget(self._build_motion_group())
        root.addWidget(self._build_appearance_group())
        root.addStretch(1)
        self.renderer_label = QLabel()
        self.renderer_label.setObjectName("rendererLabel")
        root.addWidget(self.renderer_label)

        self._set_state(3, 2, 1)
        self._connect_parameter_controls()
        self.randomize_button.clicked.connect(self._randomize_seed)

    def _build_quantum_group(self) -> QGroupBox:
        group = QGroupBox("Quantum state")
        layout = QFormLayout(group)
        layout.setSpacing(6)

        self.preset_combo = QComboBox()
        self.preset_combo.setPlaceholderText("Custom")
        for state in PRESET_STATES:
            self.preset_combo.addItem(orbital_label(*state))

        self.n_spin = QSpinBox()
        self.n_spin.setRange(1, 7)
        self.l_spin = QSpinBox()
        self.m_spin = QSpinBox()
        self.z_spin = QSpinBox()
        self.z_spin.setRange(1, 10)
        self.z_spin.setToolTip("Nuclear charge. Z > 1 is a one-electron ion such as He⁺ (Z = 2).")
        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(0, 999_999)
        self.seed_spin.setValue(7)

        layout.addRow("Preset", self.preset_combo)
        layout.addRow("n", self.n_spin)
        layout.addRow("l", self.l_spin)
        layout.addRow("m", self.m_spin)
        layout.addRow("Z", self.z_spin)

        seed_row = QWidget()
        seed_layout = QHBoxLayout(seed_row)
        seed_layout.setContentsMargins(0, 0, 0, 0)
        seed_layout.setSpacing(8)
        self.randomize_button = QPushButton("New seed")
        self.randomize_button.setToolTip("Draw a different random sample of the same state.")
        seed_layout.addWidget(self.seed_spin, 1)
        seed_layout.addWidget(self.randomize_button)
        layout.addRow("Seed", seed_row)
        return group

    def _build_motion_group(self) -> QGroupBox:
        group = QGroupBox("View")
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        self.auto_rotate_checkbox = QCheckBox("Auto-rotate")
        self.auto_rotate_checkbox.setChecked(True)
        layout.addWidget(self.auto_rotate_checkbox)

        rotation_row, self.rotation_slider, self.rotation_value = self._build_slider(
            "Rotation speed", 0, 100, 34, "0.34x"
        )
        self.rotation_slider.valueChanged.connect(
            lambda value: self.rotation_value.setText(f"{value / 100:.2f}x")
        )
        layout.addWidget(rotation_row)

        zoom_row, self.zoom_slider, self.zoom_value = self._build_slider(
            "Zoom", 20, 200, round(START_ZOOM * 100), f"{START_ZOOM:.2f}x"
        )
        self.zoom_slider.valueChanged.connect(
            lambda value: self.zoom_value.setText(f"{value / 100:.2f}x")
        )
        layout.addWidget(zoom_row)
        self.reset_button = QPushButton("Reset view")
        layout.addWidget(self.reset_button)
        return group

    def _build_appearance_group(self) -> QGroupBox:
        group = QGroupBox("Appearance")
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        particle_row, self.particle_slider, self.particle_value = self._build_slider(
            "Points", 10, 200, 120, "120k"
        )
        self.particle_slider.valueChanged.connect(
            lambda value: self.particle_value.setText(f"{value}k")
        )
        glow_row, self.glow_slider, self.glow_value = self._build_slider("Glow", 0, 100, 72, "72%")
        self.glow_slider.valueChanged.connect(lambda value: self.glow_value.setText(f"{value}%"))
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

    def _build_slider(
        self, label: str, minimum: int, maximum: int, value: int, value_text: str
    ) -> tuple[QFrame, QSlider, QLabel]:
        container = QFrame()
        container.setObjectName("sliderRow")
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        title = QLabel(label)
        title.setObjectName("sliderLabel")
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(minimum, maximum)
        slider.setValue(value)
        slider.setAccessibleName(label)
        value_label = QLabel(value_text)
        value_label.setObjectName("sliderValue")
        value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(title, 0)
        layout.addWidget(slider, 1)
        layout.addWidget(value_label, 0)
        return container, slider, value_label

    def current_parameters(self) -> OrbitalParameters:
        return OrbitalParameters(
            n=self.n_spin.value(),
            l=self.l_spin.value(),
            m=self.m_spin.value(),
            z=self.z_spin.value(),
            seed=self.seed_spin.value(),
            particle_count=self.particle_slider.value() * 1_000,
            glow=self.glow_slider.value() / 100.0,
            contrast=self.contrast_slider.value() / 100.0,
        )

    def _connect_parameter_controls(self) -> None:
        self.preset_combo.currentIndexChanged.connect(self._apply_preset_index)
        self.n_spin.valueChanged.connect(self._on_state_edited)
        self.l_spin.valueChanged.connect(self._on_state_edited)
        self.m_spin.valueChanged.connect(self._on_state_edited)
        self.z_spin.valueChanged.connect(self._on_state_edited)
        for widget in (self.seed_spin, self.glow_slider, self.contrast_slider):
            widget.valueChanged.connect(self._schedule_emit)
        self.particle_slider.valueChanged.connect(
            lambda _value: self._schedule_emit(PARTICLE_DEBOUNCE_MS)
        )

    def _apply_preset_index(self, index: int) -> None:
        if index < 0:
            return
        n, l, m = PRESET_STATES[index]
        if (n, l, m) != self._spin_state():
            self._set_state(n, l, m)
            self._schedule_emit()

    def _on_state_edited(self) -> None:
        # Keep l and m inside their allowed ranges, then report one consistent state.
        self._set_state(self.n_spin.value(), self.l_spin.value(), self.m_spin.value())
        self._schedule_emit()

    def _set_state(self, n: int, l: int, m: int) -> None:
        blockers = [
            QSignalBlocker(widget)
            for widget in (self.n_spin, self.l_spin, self.m_spin, self.preset_combo)
        ]
        self.n_spin.setValue(n)
        self.l_spin.setRange(0, n - 1)
        self.l_spin.setValue(min(l, n - 1))
        l = self.l_spin.value()
        self.m_spin.setRange(-l, l)
        self.m_spin.setValue(max(-l, min(m, l)))
        state = self._spin_state()
        self.preset_combo.setCurrentIndex(
            PRESET_STATES.index(state) if state in PRESET_STATES else -1
        )
        del blockers
        self._update_summary()

    def _spin_state(self) -> tuple[int, int, int]:
        return self.n_spin.value(), self.l_spin.value(), self.m_spin.value()

    def _update_summary(self) -> None:
        n, l, m = self._spin_state()
        z = self.z_spin.value()
        text = f"{orbital_label(n, l, m)}, ⟨r⟩ = {mean_radius(n, l, z):g} a₀"
        if z > 1:
            text += f" (Z = {z})"
        self.state_summary.setText(text)

    def _schedule_emit(self, delay_ms: int = 0) -> None:
        self._emit_timer.start(delay_ms)

    def _emit_parameters_changed(self) -> None:
        self.parameters_changed.emit(self.current_parameters())

    def _randomize_seed(self) -> None:
        self.seed_spin.setValue(random.randint(0, 999_999))


def _hex(rgb) -> str:
    return "#" + "".join(f"{round(channel * 255):02x}" for channel in rgb)


def _legend_html() -> str:
    def swatch(rgb) -> str:
        return f'<span style="color:{_hex(rgb)}">&#9679;</span>'

    return (
        f"{swatch(POSITIVE_COLORS[1])} ψ &gt; 0&nbsp;&nbsp; {swatch(NEGATIVE_COLORS[1])} ψ &lt; 0"
        "&nbsp;&nbsp; brightness |ψ|²<br>"
        "Drawn size grows with the cube root of the real size."
    )

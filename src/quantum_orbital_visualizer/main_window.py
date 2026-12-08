from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMainWindow, QScrollArea, QWidget

from .control_panel import OrbitalControlPanel
from .viewport_widget import OrbitalViewport

_ICON_DIR = Path(__file__).resolve().parent / "icons"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Quantum Orbital Visualizer")
        self.fit_to(self.screen().availableGeometry())
        self._fitted_on_show = False

        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.control_panel = OrbitalControlPanel()
        self.viewport = OrbitalViewport()

        # On short screens the panel scrolls instead of squashing its rows together.
        panel_scroll = QScrollArea()
        panel_scroll.setObjectName("panelScroll")
        panel_scroll.setWidget(self.control_panel)
        panel_scroll.setWidgetResizable(True)
        panel_scroll.setFrameShape(QFrame.Shape.NoFrame)
        panel_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        panel_scroll.setFixedWidth(self.control_panel.maximumWidth() + 12)

        layout.addWidget(panel_scroll)
        layout.addWidget(self.viewport, 1)
        self.setCentralWidget(root)
        self.setStyleSheet(_MAIN_WINDOW_STYLESHEET.replace("ICONS", _ICON_DIR.as_posix()))
        self._bind_controls()

    def fit_to(self, available: QRect) -> None:
        # 1460x920 is too tall for a 1080p screen at 125% scaling (1536x864 available).
        self.resize(
            min(1460, int(available.width() * 0.85)), min(920, int(available.height() * 0.85))
        )

    def showEvent(self, event: QShowEvent) -> None:
        # Before the first show, screen() is the primary screen, which may not be the one
        # the window opens on.
        if not self._fitted_on_show:
            self._fitted_on_show = True
            available = self.screen().availableGeometry()
            if self.width() > available.width() or self.height() > available.height():
                self.fit_to(available)
        super().showEvent(event)

    def _bind_controls(self) -> None:
        self.control_panel.parameters_changed.connect(self.viewport.apply_parameters)
        self.control_panel.auto_rotate_checkbox.toggled.connect(self.viewport.set_auto_rotate)
        self.control_panel.rotation_slider.valueChanged.connect(self.viewport.set_rotation_speed)
        self.control_panel.zoom_slider.valueChanged.connect(
            lambda value: self.viewport.set_zoom_multiplier(value / 100.0)
        )
        self.control_panel.reset_button.clicked.connect(self.viewport.reset_camera)
        self.viewport.zoom_changed.connect(self._sync_zoom_slider)
        self.viewport.renderer_changed.connect(self._show_renderer)
        self.viewport.apply_parameters(self.control_panel.current_parameters())
        self.viewport.set_auto_rotate(self.control_panel.auto_rotate_checkbox.isChecked())
        self.viewport.set_rotation_speed(self.control_panel.rotation_slider.value())
        self.viewport.set_zoom_multiplier(self.control_panel.zoom_slider.value() / 100.0)
        self._show_renderer(*self.viewport.description())

    def _show_renderer(self, text: str, detail: str) -> None:
        self.control_panel.renderer_label.setText(text)
        self.control_panel.renderer_label.setToolTip(detail)

    def _sync_zoom_slider(self, zoom_multiplier: float) -> None:
        slider_value = round(zoom_multiplier * 100.0)
        if slider_value == self.control_panel.zoom_slider.value():
            return

        self.control_panel.zoom_slider.blockSignals(True)
        self.control_panel.zoom_slider.setValue(slider_value)
        self.control_panel.zoom_slider.blockSignals(False)
        self.control_panel.zoom_value.setText(f"{zoom_multiplier:.2f}x")


# Neutral grey chrome, so the only colour on screen is the data (orange/blue = sign of psi).
# The one accent is a light grey used for the slider handles, checked state and focus.
_MAIN_WINDOW_STYLESHEET = """
QMainWindow, QScrollArea#panelScroll, QWidget#controlPanel {
    background: #141518;
}
QScrollArea#panelScroll {
    border-right: 1px solid #26282d;
}
QLabel {
    color: #e6e7ea;
    font-size: 13px;
}
QLabel#panelTitle {
    font-size: 20px;
    font-weight: 600;
}
QLabel#stateSummary {
    font-size: 15px;
}
QLabel#legend, QLabel#rendererLabel {
    color: #9b9ea6;
    font-size: 12px;
}
QGroupBox {
    color: #9b9ea6;
    font-size: 12px;
    font-weight: 600;
    border: 1px solid #26282d;
    border-radius: 8px;
    margin-top: 10px;
    padding: 12px 10px 8px 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}
QComboBox, QSpinBox {
    min-height: 26px;
    border: 1px solid #33363c;
    border-radius: 5px;
    background: #1c1d21;
    color: #e6e7ea;
    padding: 0 6px;
}
QComboBox:focus, QSpinBox:focus, QPushButton:focus, QSlider:focus {
    border: 1px solid #c9ccd3;
}
QSpinBox::up-button, QSpinBox::down-button {
    subcontrol-origin: border;
    width: 18px;
    border: none;
    background: transparent;
}
QSpinBox::up-button {
    subcontrol-position: top right;
}
QSpinBox::down-button {
    subcontrol-position: bottom right;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background: #2a2c31;
}
QSpinBox::up-arrow {
    image: url("ICONS/arrow-up.svg");
    width: 10px;
    height: 7px;
}
QSpinBox::down-arrow, QComboBox::down-arrow {
    image: url("ICONS/arrow-down.svg");
    width: 10px;
    height: 7px;
}
QSpinBox::up-arrow:disabled, QSpinBox::up-arrow:off {
    image: url("ICONS/arrow-up-off.svg");
}
QSpinBox::down-arrow:disabled, QSpinBox::down-arrow:off {
    image: url("ICONS/arrow-down-off.svg");
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background: #1c1d21;
    color: #e6e7ea;
    selection-background-color: #33363c;
}
QCheckBox {
    color: #e6e7ea;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border-radius: 3px;
    border: 1px solid #4a4d54;
    background: #1c1d21;
}
QCheckBox::indicator:checked {
    background: #c9ccd3;
    border-color: #c9ccd3;
}
QPushButton {
    min-height: 28px;
    padding: 0 12px;
    border-radius: 5px;
    border: 1px solid #33363c;
    background: #1c1d21;
    color: #e6e7ea;
}
QPushButton:hover {
    background: #25272b;
}
QPushButton:pressed {
    background: #17181b;
}
QLabel#sliderValue {
    min-width: 42px;
    color: #c9ccd3;
}
QSlider::groove:horizontal {
    height: 4px;
    border-radius: 2px;
    background: #33363c;
}
QSlider::handle:horizontal {
    margin: -6px 0;
    width: 14px;
    border-radius: 7px;
    background: #c9ccd3;
}
QScrollBar:vertical {
    background: #141518;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #33363c;
    border-radius: 4px;
    min-height: 32px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QToolTip {
    color: #e6e7ea;
    background: #1c1d21;
    border: 1px solid #33363c;
}
"""

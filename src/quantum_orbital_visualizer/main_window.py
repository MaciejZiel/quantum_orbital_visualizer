from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMainWindow, QScrollArea, QWidget

from .control_panel import OrbitalControlPanel
from .viewport_widget import OrbitalViewport


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Quantum Orbital Visualizer")
        self.resize(1460, 920)
        self.setMinimumSize(1000, 720)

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
        self.setStyleSheet(_MAIN_WINDOW_STYLESHEET)
        self._bind_controls()

    def _bind_controls(self) -> None:
        self.control_panel.parameters_changed.connect(self.viewport.apply_parameters)
        self.control_panel.auto_rotate_checkbox.toggled.connect(self.viewport.set_auto_rotate)
        self.control_panel.rotation_slider.valueChanged.connect(self.viewport.set_rotation_speed)
        self.control_panel.zoom_slider.valueChanged.connect(
            lambda value: self.viewport.set_zoom_multiplier(value / 100.0)
        )
        self.control_panel.reset_button.clicked.connect(self.viewport.reset_camera)
        self.viewport.zoom_changed.connect(self._sync_zoom_slider)
        self.viewport.renderer_changed.connect(self.control_panel.renderer_label.setText)
        self.viewport.apply_parameters(self.control_panel.current_parameters())
        self.viewport.set_auto_rotate(self.control_panel.auto_rotate_checkbox.isChecked())
        self.viewport.set_rotation_speed(self.control_panel.rotation_slider.value())
        self.viewport.set_zoom_multiplier(self.control_panel.zoom_slider.value() / 100.0)
        self.control_panel.renderer_label.setText(self.viewport.description())

    def _sync_zoom_slider(self, zoom_multiplier: float) -> None:
        slider_value = round(zoom_multiplier * 100.0)
        if slider_value == self.control_panel.zoom_slider.value():
            return

        self.control_panel.zoom_slider.blockSignals(True)
        self.control_panel.zoom_slider.setValue(slider_value)
        self.control_panel.zoom_slider.blockSignals(False)
        self.control_panel.zoom_value.setText(f"{zoom_multiplier:.2f}x")


_MAIN_WINDOW_STYLESHEET = """
QMainWindow {
    background: #040208;
}
QScrollArea#panelScroll, QWidget#controlPanel {
    background: #0d0614;
    border-right: 1px solid #241130;
}
QLabel#panelTitle {
    color: #faf5ff;
    font-size: 22px;
    font-weight: 700;
}
QLabel#stateSummary {
    color: #e9d9ff;
    font-size: 15px;
}
QLabel#rendererLabel {
    color: #a993c4;
    font-size: 12px;
}
QGroupBox {
    color: #f2e4ff;
    font-size: 14px;
    font-weight: 600;
    border: 1px solid #2d183a;
    border-radius: 16px;
    margin-top: 12px;
    padding: 14px 12px 10px 12px;
    background: rgba(10, 5, 16, 0.92);
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 8px;
    color: #c9aef2;
}
QLabel {
    color: #f2eaff;
}
QComboBox, QSpinBox {
    min-height: 30px;
    border: 1px solid #3a2350;
    border-radius: 10px;
    background: #12081a;
    color: #fcf7ff;
    padding: 0 10px;
}
QComboBox::drop-down {
    border: none;
    width: 28px;
}
QAbstractButton {
    color: #fdf9ff;
    font-size: 13px;
}
QCheckBox {
    spacing: 10px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 6px;
    border: 1px solid #60407d;
    background: #12081a;
}
QCheckBox::indicator:checked {
    background: #c86bff;
    border-color: #e6bcff;
}
QPushButton {
    min-height: 34px;
    border-radius: 12px;
    border: 1px solid #4d2f66;
    background: #1b0d27;
}
QPushButton:hover {
    background: #2b123d;
}
QPushButton:pressed {
    background: #13081d;
}
QFrame#sliderRow {
    border: 1px solid #2a1738;
    border-radius: 12px;
    background: rgba(23, 9, 31, 0.92);
}
QLabel#sliderLabel {
    color: #f5eeff;
    font-size: 13px;
}
QLabel#sliderValue {
    min-width: 48px;
    color: #d8bffd;
    font-weight: 600;
}
QSlider::groove:horizontal {
    height: 6px;
    border-radius: 3px;
    background: #2f1842;
}
QSlider::handle:horizontal {
    margin: -6px 0;
    width: 18px;
    border-radius: 9px;
    background: #f9f2ff;
    border: 2px solid #c576ff;
}
QScrollBar:vertical {
    background: #0d0614;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #3a2350;
    border-radius: 4px;
    min-height: 32px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QWidget#viewport,
QOpenGLWidget#viewportGL,
QWidget#viewportSoftware {
    background: transparent;
}
"""

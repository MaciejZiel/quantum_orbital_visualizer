from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QWidget

from .control_panel import OrbitalControlPanel
from .renderer_widget import OrbitalRendererWidget


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Quantum Orbital Visualizer")
        self.resize(1460, 920)
        self.setMinimumSize(1200, 760)

        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.control_panel = OrbitalControlPanel()
        self.viewport = OrbitalRendererWidget()

        layout.addWidget(self.control_panel)
        layout.addWidget(self.viewport, 1)
        self.setCentralWidget(root)
        self.setStyleSheet(_MAIN_WINDOW_STYLESHEET)


_MAIN_WINDOW_STYLESHEET = """
QMainWindow {
    background: #040208;
}
QWidget#controlPanel {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #13071f, stop:1 #09040f);
    border-right: 1px solid #241130;
}
QLabel#panelTitle {
    color: #faf5ff;
    font-size: 26px;
    font-weight: 700;
    letter-spacing: 0.5px;
}
QLabel#panelSubtitle {
    color: #b89dd4;
    font-size: 13px;
    line-height: 1.5;
}
QGroupBox {
    color: #f2e4ff;
    font-size: 14px;
    font-weight: 600;
    border: 1px solid #2d183a;
    border-radius: 16px;
    margin-top: 14px;
    padding: 18px 14px 14px 14px;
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
    min-height: 36px;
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
    min-height: 40px;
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
QWidget#viewport {
    background: transparent;
}
"""

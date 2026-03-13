from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory


def apply_app_theme(app: QApplication) -> None:
    app.setStyle(QStyleFactory.create("Fusion"))

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(7, 8, 12))
    palette.setColor(QPalette.WindowText, QColor(241, 236, 255))
    palette.setColor(QPalette.Base, QColor(15, 17, 25))
    palette.setColor(QPalette.AlternateBase, QColor(19, 22, 32))
    palette.setColor(QPalette.ToolTipBase, QColor(20, 22, 31))
    palette.setColor(QPalette.ToolTipText, QColor(241, 236, 255))
    palette.setColor(QPalette.Text, QColor(241, 236, 255))
    palette.setColor(QPalette.Button, QColor(20, 22, 31))
    palette.setColor(QPalette.ButtonText, QColor(241, 236, 255))
    palette.setColor(QPalette.BrightText, QColor(255, 255, 255))
    palette.setColor(QPalette.Highlight, QColor(116, 87, 255))
    palette.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    app.setPalette(palette)

    app.setStyleSheet(
        """
        QWidget {
            background: #07080c;
            color: #f1ecff;
            font-family: "Inter", "Segoe UI", "Noto Sans", sans-serif;
            font-size: 14px;
        }
        QMainWindow {
            background: #05060a;
        }
        QFrame#SidePanel {
            background: #0d0f16;
            border-right: 1px solid #1d2331;
        }
        QFrame#ViewportFrame {
            background: #05060a;
        }
        QFrame#SectionCard {
            background: #141826;
            border: 1px solid #20283a;
            border-radius: 18px;
        }
        QLabel#HeroTitle {
            font-size: 28px;
            font-weight: 700;
            color: #fff8f0;
        }
        QLabel#HeroSubtitle {
            font-size: 13px;
            color: #9fa9c2;
        }
        QLabel#SectionTitle {
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.18em;
            color: #8b93ab;
            text-transform: uppercase;
        }
        QLabel#ValueBadge {
            background: #1b2031;
            border: 1px solid #2b3350;
            border-radius: 12px;
            padding: 6px 10px;
            color: #fff2da;
            font-weight: 600;
        }
        QLabel#DescriptionText {
            color: #c8cfe2;
            line-height: 1.4em;
        }
        QLabel#MutedText {
            color: #8c93aa;
        }
        QComboBox, QSpinBox, QDoubleSpinBox, QSlider, QPushButton, QCheckBox {
            background: #111522;
            border: 1px solid #27304a;
            border-radius: 12px;
            padding: 8px 10px;
        }
        QComboBox::drop-down {
            border: none;
            width: 24px;
        }
        QComboBox QAbstractItemView {
            background: #10141f;
            border: 1px solid #2c3653;
            selection-background-color: #2a3352;
            color: #f1ecff;
        }
        QPushButton {
            background: #1a2032;
            padding: 10px 12px;
            font-weight: 600;
        }
        QPushButton:disabled {
            color: #66708a;
            border-color: #1b2133;
            background: #0d1018;
        }
        QScrollArea {
            border: none;
        }
        QScrollBar:vertical {
            background: #0d1119;
            width: 10px;
            margin: 6px 0 6px 0;
        }
        QScrollBar::handle:vertical {
            background: #2b3450;
            border-radius: 5px;
            min-height: 24px;
        }
        """
    )

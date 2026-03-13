from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Quantum Orbital Visualizer")
        self.resize(1280, 800)

        label = QLabel("Quantum Orbital Visualizer")
        label.setStyleSheet(
            "background-color: #05010b;"
            "color: #f4ecff;"
            "font-size: 28px;"
            "font-weight: 600;"
            "padding: 24px;"
        )
        label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        self.setCentralWidget(label)


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

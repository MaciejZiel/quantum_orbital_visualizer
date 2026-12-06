from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow
from .renderer_widget import configure_surface_format


def main() -> int:
    configure_surface_format()
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    started_file = os.environ.get("QOV_STARTED_FILE")
    if started_file:
        # run_qov.py: the platform plugin works, so do not retry on another one.
        Path(started_file).touch()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

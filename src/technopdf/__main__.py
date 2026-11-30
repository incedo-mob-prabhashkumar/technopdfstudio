"""Launch the native TechnoPDF Studio application."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from technopdf.ui import MainWindow


def _open_paths(window: MainWindow, paths: list[Path]) -> None:
    for path in paths:
        window.open_path(path)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("TechnoPDF Studio")
    window = MainWindow()
    window.show()
    paths = [Path(argument) for argument in sys.argv[1:] if argument.lower().endswith(".pdf")]
    if paths:
        QTimer.singleShot(0, lambda: _open_paths(window, paths))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

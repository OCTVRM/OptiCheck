"""Punto de entrada principal de OptiCheck."""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from opticheck import __app_name__, __version__
from opticheck.ui.main_window import MainWindow
from opticheck.utils.logger import AppLogger


def main() -> int:
    # Mantener escalado nítido Per-Monitor DPI en Windows 10/11
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("OptiCheck")

    AppLogger.get().info(f"Iniciando {__app_name__} v{__version__}...")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())


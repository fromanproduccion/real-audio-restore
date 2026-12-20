"""Punto de entrada de la aplicación de escritorio Real Audio Restore."""

from __future__ import annotations

import sys


def main() -> int:
    from PySide6.QtWidgets import QApplication

    from real_audio_restore import APP_NAME, VERSION
    from real_audio_restore.ui.main_window import MainWindow
    from real_audio_restore.ui.theme import STUDIO_DARK_QSS

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setStyleSheet(STUDIO_DARK_QSS)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

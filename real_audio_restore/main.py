"""Punto de entrada de la aplicación de escritorio Real Audio Restore."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    # Despacho interno para builds empaquetados (PyInstaller):
    # permite que el ejecutable lance workers aislados en subprocesos sin abrir otra ventana.
    if len(args) >= 2 and args[0] == "--run-worker":
        worker_name = args[1]
        worker_args = args[2:]
        if worker_name == "separate_worker":
            from real_audio_restore.workers.separate_worker import main as worker_main

            return worker_main(worker_args)
        sys.stderr.write(f"Worker desconocido: {worker_name}\n")
        return 2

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

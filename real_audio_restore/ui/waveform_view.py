"""Visualizador de forma de onda con playhead y selección de tramo (para Repaint)."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QWidget


class WaveformView(QWidget):
    """Dibuja picos normalizados de audio y permite seleccionar un rango [0..1]."""

    selectionChanged = Signal(float, float)  # (start_ratio, end_ratio)
    seekRequested = Signal(float)  # position_ratio

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(110)
        self._peaks = np.zeros(0, dtype=np.float32)
        self._playhead = 0.0
        self._sel_start: float | None = None
        self._sel_end: float | None = None
        self._dragging = False
        self._drag_origin = 0.0
        self.setCursor(Qt.CursorShape.CrossCursor)

    def set_peaks(self, peaks: np.ndarray) -> None:
        self._peaks = np.asarray(peaks, dtype=np.float32)
        self._playhead = 0.0
        self.clear_selection()
        self.update()

    def set_playhead(self, ratio: float) -> None:
        self._playhead = float(np.clip(ratio, 0.0, 1.0))
        self.update()

    def clear_selection(self) -> None:
        self._sel_start = None
        self._sel_end = None
        self.update()

    def get_selection(self) -> tuple[float, float] | None:
        if self._sel_start is None or self._sel_end is None:
            return None
        lo, hi = sorted((self._sel_start, self._sel_end))
        if hi - lo < 0.005:
            return None
        return lo, hi

    def _x_to_ratio(self, x: float) -> float:
        w = max(self.width(), 1)
        return float(np.clip(x / w, 0.0, 1.0))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            ratio = self._x_to_ratio(event.position().x())
            self._dragging = True
            self._drag_origin = ratio
            self._sel_start = ratio
            self._sel_end = ratio
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._sel_end = self._x_to_ratio(event.position().x())
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            ratio = self._x_to_ratio(event.position().x())
            if abs(ratio - self._drag_origin) < 0.008:
                self.clear_selection()
                self.seekRequested.emit(ratio)
            else:
                lo, hi = sorted((self._drag_origin, ratio))
                self._sel_start, self._sel_end = lo, hi
                self.selectionChanged.emit(lo, hi)
                self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        w, h = self.width(), self.height()
        mid_y = h / 2.0
        painter.fillRect(0, 0, w, h, QColor("#12161E"))

        # Línea central
        painter.setPen(QPen(QColor("#262D3D"), 1))
        painter.drawLine(0, int(mid_y), w, int(mid_y))

        # Selección de tramo (futura ventana Repaint de ACE-Step 1.5)
        sel = self.get_selection()
        if sel is not None:
            sx = int(sel[0] * w)
            ex = int(sel[1] * w)
            painter.fillRect(sx, 0, max(1, ex - sx), h, QColor(91, 155, 255, 55))
            painter.setPen(QPen(QColor("#5B9BFF"), 1))
            painter.drawLine(sx, 0, sx, h)
            painter.drawLine(ex, 0, ex, h)

        # Barras de forma de onda
        if self._peaks.size > 0:
            pen = QPen(QColor("#4C8DFF"), 1)
            painter.setPen(pen)
            n = self._peaks.size
            max_amp = max(float(np.max(self._peaks)), 1e-4)
            usable_h = (h * 0.44)
            for x in range(w):
                idx = min(int((x / max(w, 1)) * n), n - 1)
                amp = (float(self._peaks[idx]) / max_amp) * usable_h
                painter.drawLine(x, int(mid_y - amp), x, int(mid_y + amp))
        else:
            painter.setPen(QColor("#6E788E"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Arrastrá un archivo de audio para ver la forma de onda",
            )

        # Playhead
        px = int(self._playhead * w)
        painter.setPen(QPen(QColor("#2ED573"), 2))
        painter.drawLine(px, 0, px, h)

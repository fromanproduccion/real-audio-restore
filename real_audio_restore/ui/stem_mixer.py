"""Panel mixer de stems con deslizador maestro Real ↔ ACE-Step 1.5."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSlider,
    QVBoxLayout,
    QWidget,
)


STEM_LABELS = [
    ("vocals", "Voz real"),
    ("drums", "Batería / Percusión"),
    ("bass", "Bajo"),
    ("other", "Armonía / Otros"),
    ("ambience", "Ambiente / Público"),
    ("acestep_blend", "Capa ACE-Step 1.5 (Fase 3)"),
]


class StemMixer(QFrame):
    """Sliders de balance por stem y perilla global Real ↔ ACE-Step."""

    mixChanged = Signal(dict)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self._sliders: dict[str, QSlider] = {}
        self._value_labels: dict[str, QLabel] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        header = QLabel("Mixer de Stems · Manteniendo lo real")
        header.setStyleSheet("font-weight: 700; font-size: 13px; color: #F0F3F9;")
        layout.addWidget(header)

        for key, label in STEM_LABELS:
            row = QHBoxLayout()
            name_lbl = QLabel(label)
            name_lbl.setMinimumWidth(195)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            default_val = 15 if key == "ambience" else (0 if key == "acestep_blend" else 100)
            slider.setValue(default_val)
            if key == "acestep_blend":
                slider.setEnabled(False)
                name_lbl.setStyleSheet("color: #7D89A3;")

            val_lbl = QLabel(f"{default_val}%")
            val_lbl.setMinimumWidth(40)
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            slider.valueChanged.connect(lambda _v, k=key: self._on_slider_changed(k))
            row.addWidget(name_lbl)
            row.addWidget(slider, 1)
            row.addWidget(val_lbl)
            layout.addLayout(row)

            self._sliders[key] = slider
            self._value_labels[key] = val_lbl

    def _on_slider_changed(self, key: str) -> None:
        val = self._sliders[key].value()
        self._value_labels[key].setText(f"{val}%")
        self.mixChanged.emit(self.get_mix_settings())

    def get_mix_settings(self) -> dict[str, float]:
        return {k: round(s.value() / 100.0, 2) for k, s in self._sliders.items()}

    def set_mix_settings(self, settings: dict[str, float]) -> None:
        for key, value in settings.items():
            if key in self._sliders:
                pct = int(round(max(0.0, min(1.0, float(value))) * 100))
                self._sliders[key].blockSignals(True)
                self._sliders[key].setValue(pct)
                self._sliders[key].blockSignals(False)
                self._value_labels[key].setText(f"{pct}%")

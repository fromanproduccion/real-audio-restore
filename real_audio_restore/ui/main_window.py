"""Ventana principal de Real Audio Restore (Fase 1)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from real_audio_restore import APP_NAME, VERSION
from real_audio_restore.core.audio_analysis import AudioDiagnostics, analyze_audio
from real_audio_restore.core.audio_io import compute_waveform_peaks, read_audio, write_wav_pcm16
from real_audio_restore.core.device import DeviceProfile, detect_device_profile
from real_audio_restore.core.model_manager import ModelManager
from real_audio_restore.core.pipeline import PipelineOrchestrator, WorkerResult
from real_audio_restore.core.project import AudioProject
from real_audio_restore.ui.ab_player import ABPlayer
from real_audio_restore.ui.stem_mixer import StemMixer
from real_audio_restore.ui.waveform_view import WaveformView


class _SeparateJobThread(QThread):
    progress = Signal(float, str)
    finished_result = Signal(object)  # WorkerResult

    def __init__(self, orchestrator: PipelineOrchestrator, cmd: list[str]) -> None:
        super().__init__()
        self._orchestrator = orchestrator
        self._cmd = cmd

    def run(self) -> None:
        res = self._orchestrator.run_worker(
            self._cmd,
            on_progress=lambda pct, msg: self.progress.emit(pct, msg),
        )
        self.finished_result.emit(res)


class _DropZone(QFrame):
    fileDropped = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setProperty("dragActive", False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        self.label = QLabel("Arrastrá acá tu canción grabada de aire (WAV, MP3, M4A, MP4)...")
        self.label.setStyleSheet("color: #B4BED2; font-size: 13px;")
        self.btn_open = QPushButton("Elegir archivo")
        layout.addWidget(self.label, 1)
        layout.addWidget(self.btn_open)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("dragActive", True)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragLeaveEvent(self, _event) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)
        urls = event.mimeData().urls()
        if urls:
            local = urls[0].toLocalFile()
            if local:
                self.fileDropped.emit(local)


class MainWindow(QMainWindow):
    """Shell de escritorio Fase 1: Perfil GPU/MPS + Diagnóstico + Separación + A/B."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{VERSION} — Restauración Generativa de Audio")
        self.resize(1080, 760)

        self.device_profile: DeviceProfile = detect_device_profile()
        self.model_manager = ModelManager()
        self.orchestrator = PipelineOrchestrator()
        self.project: AudioProject | None = None
        self.diagnostics: AudioDiagnostics | None = None
        self._worker_thread: _SeparateJobThread | None = None
        self._selection_range: tuple[float, float] | None = None

        self.player = ABPlayer(self)
        self.player.positionChanged.connect(self._on_player_pos)

        self._build_ui()
        self._populate_models_table()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(12)

        # Cabecera
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        subtitle = QLabel(
            "Restauración generativa de grabaciones en vivo · "
            "BS-RoFormer + SonicMaster (F2) + ACE-Step 1.5 manteniendo lo real (F3)"
        )
        subtitle.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        badge = QLabel(self.device_profile.summary_es)
        badge.setObjectName("badge")
        badge.setWordWrap(False)
        header.addWidget(badge)
        root.addLayout(header)

        # Tabs principales
        tabs = QTabWidget()
        tabs.addTab(self._build_studio_tab(), "Estudio de Restauración")
        tabs.addTab(self._build_models_tab(), "Modelos IA (Fases 1–3)")
        root.addWidget(tabs, 1)

        # Barra de progreso inferior
        footer = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.status_lbl = QLabel("Listo. Cargá un audio para analizar.")
        self.status_lbl.setStyleSheet("color: #96A1B8; font-size: 12px;")
        footer.addWidget(self.progress_bar, 2)
        footer.addWidget(self.status_lbl, 3)
        root.addLayout(footer)

    def _build_studio_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        # Drop zone
        self.drop_zone = _DropZone()
        self.drop_zone.btn_open.clicked.connect(self._choose_file)
        self.drop_zone.fileDropped.connect(self.load_audio_file)
        layout.addWidget(self.drop_zone)

        # Waveform + A/B player controls
        wave_card = QFrame()
        wave_card.setObjectName("card")
        wave_layout = QVBoxLayout(wave_card)
        wave_layout.setContentsMargins(12, 10, 12, 10)
        self.waveform = WaveformView()
        self.waveform.seekRequested.connect(self.player.seek_ratio)
        self.waveform.selectionChanged.connect(self._on_selection_changed)
        wave_layout.addWidget(self.waveform)

        controls = QHBoxLayout()
        self.btn_play = QPushButton("▶ Reproducir / Pausar")
        self.btn_play.clicked.connect(self.player.toggle_play_pause)
        self.btn_stop = QPushButton("■ Detener")
        self.btn_stop.clicked.connect(self.player.stop)

        self.btn_mode_a = QPushButton("A · Original")
        self.btn_mode_a.setObjectName("abActive")
        self.btn_mode_a.clicked.connect(lambda: self._switch_ab("A"))
        self.btn_mode_b = QPushButton("B · Stem / Voz Dereverb")
        self.btn_mode_b.setEnabled(False)
        self.btn_mode_b.clicked.connect(lambda: self._switch_ab("B"))

        self.sel_info = QLabel("Tip: arrastrá sobre la onda para marcar un tramo de Repaint (F3)")
        self.sel_info.setStyleSheet("color: #7D89A3; font-size: 11px;")

        controls.addWidget(self.btn_play)
        controls.addWidget(self.btn_stop)
        controls.addSpacing(12)
        controls.addWidget(self.btn_mode_a)
        controls.addWidget(self.btn_mode_b)
        controls.addStretch(1)
        controls.addWidget(self.sel_info)
        wave_layout.addLayout(controls)
        layout.addWidget(wave_card)

        # Fila inferior: Diagnóstico + Acciones | Mixer de Stems
        middle = QHBoxLayout()

        left_card = QFrame()
        left_card.setObjectName("card")
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(14, 12, 14, 12)
        left_layout.setSpacing(8)

        diag_title = QLabel("Diagnóstico automático y prompt (SonicMaster)")
        diag_title.setStyleSheet("font-weight: 700; color: #F0F3F9;")
        self.diag_text = QPlainTextEdit()
        self.diag_text.setReadOnly(True)
        self.diag_text.setMaximumHeight(110)
        self.diag_text.setPlaceholderText("Acá aparecerán clipping, ancho de banda y reverberación.")

        prompt_lbl = QLabel("Prompt editable de restauración:")
        prompt_lbl.setStyleSheet("color: #96A1B8; font-size: 12px;")
        self.prompt_edit = QPlainTextEdit()
        self.prompt_edit.setMaximumHeight(58)
        self.prompt_edit.setPlaceholderText("Ej: reduce hollow room reverb, restore missing highs...")

        self.chk_dereverb = QCheckBox("Activar BS-RoFormer Dereverb (quitar eco de sala en vivo)")
        self.chk_dereverb.setChecked(True)

        btn_row = QHBoxLayout()
        self.btn_separate = QPushButton("Desarmar Stems (Fase 1)")
        self.btn_separate.setObjectName("primary")
        self.btn_separate.setEnabled(False)
        self.btn_separate.clicked.connect(self._run_separation)

        self.btn_restore_f2 = QPushButton("Restaurar SonicMaster (Fase 2)")
        self.btn_restore_f2.setEnabled(False)
        self.btn_acestep_f3 = QPushButton("ACE-Step 1.5 (Fase 3)")
        self.btn_acestep_f3.setEnabled(False)

        btn_row.addWidget(self.btn_separate)
        btn_row.addWidget(self.btn_restore_f2)
        btn_row.addWidget(self.btn_acestep_f3)

        left_layout.addWidget(diag_title)
        left_layout.addWidget(self.diag_text)
        left_layout.addWidget(prompt_lbl)
        left_layout.addWidget(self.prompt_edit)
        left_layout.addWidget(self.chk_dereverb)
        left_layout.addLayout(btn_row)

        self.stem_mixer = StemMixer()
        self.stem_mixer.mixChanged.connect(self._on_mix_changed)

        middle.addWidget(left_card, 3)
        middle.addWidget(self.stem_mixer, 2)
        layout.addLayout(middle, 1)
        return tab

    def _build_models_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)

        info = QLabel(
            f"Carpeta local de modelos: {self.model_manager.models_dir} "
            "(descarga bajo demanda; el instalador se mantiene liviano)."
        )
        info.setStyleSheet("color: #96A1B8; font-size: 12px;")
        layout.addWidget(info)

        self.models_table = QTableWidget(0, 6)
        self.models_table.setHorizontalHeaderLabels(
            ["Fase", "Modelo", "Función", "VRAM mín.", "Tamaño aprox.", "Estado"]
        )
        self.models_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.models_table, 1)
        return tab

    def _populate_models_table(self) -> None:
        rows = self.model_manager.status_summary()
        self.models_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            self.models_table.setItem(i, 0, QTableWidgetItem(f"Fase {row['phase']}"))
            self.models_table.setItem(i, 1, QTableWidgetItem(str(row["name"])))
            self.models_table.setItem(i, 2, QTableWidgetItem(str(row["role_es"])))
            self.models_table.setItem(i, 3, QTableWidgetItem(f"{row['min_vram_gb']:.0f} GB"))
            self.models_table.setItem(i, 4, QTableWidgetItem(f"~{row['approx_size_mb']} MB"))
            status = "Instalado" if row["installed"] else "No descargado"
            self.models_table.setItem(i, 5, QTableWidgetItem(status))
        self.models_table.resizeColumnsToContents()

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar audio grabado de aire",
            "",
            "Audio / Video (*.wav *.mp3 *.m4a *.flac *.ogg *.mp4 *.mov);;Todos (*)",
        )
        if path:
            self.load_audio_file(path)

    def load_audio_file(self, path: str) -> None:
        try:
            self.status_lbl.setText("Analizando audio y preparando caché de proyecto...")
            audio, sr = read_audio(path)
            project = AudioProject.create_for_file(path)

            norm_wav = project.stage_dir("00_input") / "source.wav"
            write_wav_pcm16(norm_wav, audio, sr)

            diag = analyze_audio(audio, sr)
            project.manifest.input_wav = str(norm_wav)
            project.manifest.diagnostics = diag.to_dict()
            if not project.manifest.restoration_prompt:
                project.manifest.restoration_prompt = diag.suggested_prompt
            project.save()

            self.project = project
            self.diagnostics = diag
            self.drop_zone.label.setText(f"Proyecto activo: {Path(path).name}  ({diag.duration_seconds:.1f} s)")
            self.waveform.set_peaks(compute_waveform_peaks(audio, num_bins=1200))
            self.player.set_source("A", norm_wav)
            self._switch_ab("A")

            lines = [
                f"Duración: {diag.duration_seconds:.1f} s  |  {diag.sample_rate} Hz  |  {diag.channels} ch",
                f"Pico: {diag.peak_dbfs:.1f} dBFS  |  RMS: {diag.rms_dbfs:.1f} dBFS  |  Crest: {diag.crest_factor_db:.1f} dB",
                f"Clipping: {diag.clipping_ratio * 100:.2f}%  |  Corte de banda: ~{diag.bandwidth_cutoff_hz / 1000:.1f} kHz  |  Reverb proxy: {diag.reverb_proxy:.2f}",
                "",
                "Recomendaciones:",
            ]
            lines.extend(f"• {msg}" for msg in diag.issues_es)
            self.diag_text.setPlainText("\n".join(lines))
            self.prompt_edit.setPlainText(project.manifest.restoration_prompt)
            self.stem_mixer.set_mix_settings(project.manifest.mix_settings)

            self.btn_separate.setEnabled(True)
            self.progress_bar.setValue(0)
            self.status_lbl.setText(f"Listo para desarmar stems ({project.root_dir.name}).")
        except Exception as exc:
            QMessageBox.critical(self, "Error al cargar audio", str(exc))
            self.status_lbl.setText("Error al cargar audio.")

    def _run_separation(self) -> None:
        if self.project is None or not self.project.manifest.input_wav:
            return
        self.btn_separate.setEnabled(False)
        self.progress_bar.setValue(5)
        self.status_lbl.setText("Iniciando worker de separación...")

        cmd = self.orchestrator.build_separate_command(
            input_wav=self.project.manifest.input_wav,
            output_dir=self.project.stage_dir("01_stems"),
            device=self.device_profile.backend,
            dereverb=self.chk_dereverb.isChecked(),
            mode="auto",
        )
        self._worker_thread = _SeparateJobThread(self.orchestrator, cmd)
        self._worker_thread.progress.connect(self._on_worker_progress)
        self._worker_thread.finished_result.connect(self._on_separation_done)
        self._worker_thread.start()

    def _on_worker_progress(self, pct: float, message: str) -> None:
        self.progress_bar.setValue(int(round(pct)))
        self.status_lbl.setText(message)

    def _on_separation_done(self, result: WorkerResult) -> None:
        self.btn_separate.setEnabled(True)
        if not result.ok:
            QMessageBox.warning(self, "Error en separación", result.error)
            self.status_lbl.setText(f"Falló la separación: {result.error}")
            return

        stems = dict(result.payload.get("stems", {}))
        mode_used = str(result.payload.get("mode_used", "unknown"))
        if self.project is not None:
            self.project.manifest.stems = stems
            self.project.manifest.separation_mode = mode_used
            self.project.manifest.restoration_prompt = self.prompt_edit.toPlainText().strip()
            self.project.save()

        preview_b = stems.get("vocals_dereverb") or stems.get("vocals")
        if preview_b:
            self.player.set_source("B", preview_b)
            self.btn_mode_b.setEnabled(True)

        self.progress_bar.setValue(100)
        self.status_lbl.setText(
            f"Stems listos ({mode_used}): {', '.join(sorted(stems.keys()))}"
        )

    def _switch_ab(self, key: str) -> None:
        self.player.switch_source(key)
        self.btn_mode_a.setObjectName("abActive" if key == "A" else "")
        self.btn_mode_b.setObjectName("abActive" if key == "B" else "")
        for btn in (self.btn_mode_a, self.btn_mode_b):
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _on_player_pos(self, ratio: float) -> None:
        self.waveform.set_playhead(ratio)

    def _on_selection_changed(self, lo: float, hi: float) -> None:
        self._selection_range = (lo, hi)
        if self.diagnostics is not None:
            s = lo * self.diagnostics.duration_seconds
            e = hi * self.diagnostics.duration_seconds
            self.sel_info.setText(f"Tramo seleccionado: {s:.1f} s – {e:.1f} s (listo para Repaint F3)")

    def _on_mix_changed(self, settings: dict[str, float]) -> None:
        if self.project is not None:
            self.project.manifest.mix_settings = settings
            self.project.save()

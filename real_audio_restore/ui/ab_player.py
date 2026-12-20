"""Reproductor A / B / Híbrido sincronizado usando QtMultimedia."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal


class ABPlayer(QObject):
    """Gestiona reproducción sincronizada entre Original (A), Restaurado (B) y Híbrido."""

    positionChanged = Signal(float)  # ratio [0..1]
    stateChanged = Signal(str)  # "playing" | "paused" | "stopped"
    sourceSwitched = Signal(str)  # "A" | "B" | "H"

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._sources: dict[str, Path] = {}
        self._active_key = "A"
        self._duration_ms = 0
        self._player = None
        self._audio_output = None
        self._available = False

        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

            self._player = QMediaPlayer(self)
            self._audio_output = QAudioOutput(self)
            self._audio_output.setVolume(0.9)
            self._player.setAudioOutput(self._audio_output)
            self._player.positionChanged.connect(self._on_pos)
            self._player.durationChanged.connect(self._on_dur)
            self._available = True
        except Exception:
            self._available = False

    @property
    def available(self) -> bool:
        return self._available

    @property
    def active_key(self) -> str:
        return self._active_key

    def set_source(self, key: str, path: str | Path) -> None:
        self._sources[key] = Path(path)
        if key == self._active_key and self._available and self._player is not None:
            self._player.setSource(QUrl.fromLocalFile(str(Path(path).resolve())))

    def has_source(self, key: str) -> bool:
        return key in self._sources and self._sources[key].exists()

    def switch_source(self, key: str) -> None:
        if not self.has_source(key):
            return
        self._active_key = key
        self.sourceSwitched.emit(key)
        if not self._available or self._player is None:
            return

        pos = self._player.position()
        was_playing = self._player.playbackState() == self._player.PlaybackState.PlayingState
        self._player.setSource(QUrl.fromLocalFile(str(self._sources[key].resolve())))
        self._player.setPosition(pos)
        if was_playing:
            self._player.play()

    def toggle_play_pause(self) -> None:
        if not self._available or self._player is None or not self.has_source(self._active_key):
            return
        if self._player.playbackState() == self._player.PlaybackState.PlayingState:
            self._player.pause()
            self.stateChanged.emit("paused")
        else:
            if self._player.source().isEmpty():
                self._player.setSource(
                    QUrl.fromLocalFile(str(self._sources[self._active_key].resolve()))
                )
            self._player.play()
            self.stateChanged.emit("playing")

    def stop(self) -> None:
        if self._available and self._player is not None:
            self._player.stop()
            self.stateChanged.emit("stopped")

    def seek_ratio(self, ratio: float) -> None:
        if not self._available or self._player is None or self._duration_ms <= 0:
            return
        target = int(max(0.0, min(1.0, ratio)) * self._duration_ms)
        self._player.setPosition(target)

    def _on_dur(self, duration_ms: int) -> None:
        self._duration_ms = max(0, int(duration_ms))

    def _on_pos(self, pos_ms: int) -> None:
        if self._duration_ms > 0:
            self.positionChanged.emit(min(1.0, max(0.0, pos_ms / self._duration_ms)))

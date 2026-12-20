"""Lectura/escritura de audio WAV con NumPy + soporte opcional para ffmpeg/PyAV."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile
import wave

import numpy as np

INTERNAL_SAMPLE_RATE = 48_000


def read_audio(path: str | Path) -> tuple[np.ndarray, int]:
    """Lee un archivo de audio y devuelve (array float32 [frames, channels], sample_rate).

    Soporta WAV PCM (16, 24, 32-bit) sin dependencias externas.
    Para MP3/M4A/FLAC/MP4 utiliza PyAV o ffmpeg si están instalados.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"No se encontró el archivo de audio: {file_path}")

    if file_path.suffix.lower() == ".wav":
        return _read_wav_pcm(file_path)

    # Fallback para formatos comprimidos mediante soundfile
    try:
        import soundfile as sf  # type: ignore

        data, sr = sf.read(str(file_path), dtype="float32", always_2d=True)
        return np.asarray(data, dtype=np.float32), int(sr)
    except Exception:
        pass

    # Fallback mediante ffmpeg
    if shutil.which("ffmpeg") is not None:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(file_path),
                    "-vn",
                    "-acodec",
                    "pcm_s16le",
                    "-ar",
                    str(INTERNAL_SAMPLE_RATE),
                    "-ac",
                    "2",
                    str(tmp_path),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return _read_wav_pcm(tmp_path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink()

    raise RuntimeError(
        f"Formato no soportado sin ffmpeg/soundfile: '{file_path.suffix}'. "
        "Convertilo a .wav o instalá el extra 'real-audio-restore[media]'."
    )


def _read_wav_pcm(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        sample_width = wf.getsampwidth()
        sample_rate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sample_width == 2:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sample_width == 3:
        raw_u8 = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        signed = (
            raw_u8[:, 0].astype(np.int32)
            | (raw_u8[:, 1].astype(np.int32) << 8)
            | (raw_u8[:, 2].astype(np.int32) << 16)
        )
        signed = np.where(signed >= 0x800000, signed - 0x1000000, signed)
        data = signed.astype(np.float32) / 8388608.0
    elif sample_width == 4:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sample_width == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"Profundidad de bits WAV no soportada: {sample_width * 8}-bit")

    if channels > 1:
        data = data.reshape(-1, channels)
    else:
        data = data.reshape(-1, 1)
    return data, int(sample_rate)


def write_wav_pcm16(path: str | Path, audio: np.ndarray, sample_rate: int) -> Path:
    """Guarda un array float32 [frames, channels] o [frames] en WAV PCM 16-bit."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(-1, 1)
    arr = np.clip(arr, -1.0, 1.0)
    pcm = (arr * 32767.0).astype(np.int16)

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(int(pcm.shape[1]))
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(pcm.tobytes())
    return out_path


def resample_linear(audio: np.ndarray, src_sr: int, dst_sr: int) -> np.ndarray:
    """Re-muestreo lineal liviano y determinista para normalización interna."""
    if src_sr == dst_sr or audio.shape[0] == 0:
        return np.asarray(audio, dtype=np.float32)

    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(-1, 1)

    n_src = arr.shape[0]
    n_dst = max(1, int(round(n_src * (dst_sr / src_sr))))
    x_old = np.linspace(0.0, 1.0, n_src, endpoint=False)
    x_new = np.linspace(0.0, 1.0, n_dst, endpoint=False)
    out = np.empty((n_dst, arr.shape[1]), dtype=np.float32)
    for ch in range(arr.shape[1]):
        out[:, ch] = np.interp(x_new, x_old, arr[:, ch])
    return out


def compute_waveform_peaks(audio: np.ndarray, num_bins: int = 1200) -> np.ndarray:
    """Reduce la forma de onda a `num_bins` picos [0..1] para dibujo rápido en UI."""
    arr = np.asarray(audio, dtype=np.float32)
    if arr.size == 0:
        return np.zeros(0, dtype=np.float32)
    mono = arr.mean(axis=1) if arr.ndim == 2 else arr
    n = mono.shape[0]
    bins = min(max(1, num_bins), n)
    edges = np.linspace(0, n, bins + 1, dtype=int)
    peaks = np.zeros(bins, dtype=np.float32)
    for i in range(bins):
        seg = mono[edges[i] : edges[i + 1]]
        if seg.size:
            peaks[i] = float(np.max(np.abs(seg)))
    return peaks

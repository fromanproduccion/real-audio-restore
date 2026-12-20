"""Diagnóstico técnico de una grabación de aire y prompt sugerido para SonicMaster."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np


@dataclass(frozen=True)
class AudioDiagnostics:
    duration_seconds: float
    sample_rate: int
    channels: int
    peak_dbfs: float
    rms_dbfs: float
    crest_factor_db: float
    clipping_ratio: float
    bandwidth_cutoff_hz: int
    reverb_proxy: float
    suggested_prompt: str
    issues_es: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _to_dbfs(value: float) -> float:
    return float(20.0 * np.log10(max(value, 1e-6)))


def _estimate_bandwidth_cutoff_hz(mono: np.ndarray, sample_rate: int) -> int:
    """Estima la frecuencia donde se concentra el 98% de la energía espectral."""
    if mono.size < 2048:
        return sample_rate // 2

    # Tomar hasta 12 ventanas distribuidas para no gastar memoria en temas largos
    win_size = 4096
    max_windows = 12
    step = max(win_size, mono.size // max_windows)
    window = np.hanning(win_size).astype(np.float32)

    acc_power = np.zeros(win_size // 2 + 1, dtype=np.float64)
    count = 0
    for start in range(0, mono.size - win_size + 1, step):
        seg = mono[start : start + win_size] * window
        spec = np.fft.rfft(seg)
        acc_power += (spec.real**2 + spec.imag**2)
        count += 1
        if count >= max_windows:
            break

    if count == 0 or float(acc_power.sum()) <= 1e-12:
        return sample_rate // 2

    cumulative = np.cumsum(acc_power)
    total = cumulative[-1]
    idx = int(np.searchsorted(cumulative, total * 0.98))
    freqs = np.fft.rfftfreq(win_size, d=1.0 / sample_rate)
    return int(round(float(freqs[min(idx, len(freqs) - 1)])))


def _estimate_reverb_proxy(mono: np.ndarray, sample_rate: int) -> float:
    """Proxy rápido [0..1] de cola de reverberación a partir de la energía RMS entre transitorios."""
    hop = max(256, sample_rate // 20)  # 50 ms
    n_frames = mono.size // hop
    if n_frames < 8:
        return 0.0
    frames = mono[: n_frames * hop].reshape(n_frames, hop)
    rms = np.sqrt(np.mean(frames**2, axis=1) + 1e-12)
    p90 = float(np.percentile(rms, 90))
    p25 = float(np.percentile(rms, 25))
    if p90 <= 1e-5:
        return 0.0
    # Si el piso inter-frases se mantiene alto respecto a los picos, suele haber cola de sala / ambiente
    ratio = p25 / p90
    return float(np.clip(ratio, 0.0, 1.0))


def analyze_audio(audio: np.ndarray, sample_rate: int) -> AudioDiagnostics:
    """Analiza un audio float32 [frames, channels] y devuelve métricas y recomendaciones."""
    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(-1, 1)

    frames, channels = arr.shape
    duration = float(frames / max(sample_rate, 1))
    mono = arr.mean(axis=1) if channels > 1 else arr[:, 0]

    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    rms = float(np.sqrt(np.mean(arr**2))) if arr.size else 0.0
    peak_dbfs = _to_dbfs(peak)
    rms_dbfs = _to_dbfs(rms)
    crest_db = max(0.0, peak_dbfs - rms_dbfs)

    clipping_ratio = float(np.mean(np.abs(arr) >= 0.995)) if arr.size else 0.0
    cutoff_hz = _estimate_bandwidth_cutoff_hz(mono, sample_rate)
    reverb_proxy = _estimate_reverb_proxy(mono, sample_rate)

    issues: list[str] = []
    prompt_parts: list[str] = []

    if clipping_ratio >= 0.005:
        issues.append(f"Clipping/saturación detectada ({clipping_ratio * 100:.2f}% de muestras).")
        prompt_parts.append("repair harsh clipping and distortion")

    if cutoff_hz < 10_000:
        issues.append(
            f"Ancho de banda muy recortado (~{cutoff_hz / 1000:.1f} kHz). Ideal aplicar UniverSR/AudioSR."
        )
        prompt_parts.append("restore missing high frequencies and air")
    elif cutoff_hz < 15_000:
        issues.append(f"Agudos atenuados (~{cutoff_hz / 1000:.1f} kHz).")
        prompt_parts.append("brighten muffled highs naturally")

    if reverb_proxy >= 0.45:
        issues.append(
            "Alta energía de sala/ambiente detectada. Recomendado activar BS-RoFormer Dereverb."
        )
        prompt_parts.append("reduce hollow room reverb and crowd ambience")

    if crest_db < 6.0 and rms > 1e-4:
        issues.append("Rango dinámico muy comprimido (posible limitación de celular o PA).")
        prompt_parts.append("recover natural punch and dynamics")

    if not prompt_parts:
        prompt_parts.append("apply subtle balanced studio mastering and clarity")

    suggested_prompt = ", ".join(prompt_parts)
    if not issues:
        issues.append("Sin degradaciones severas detectadas; listo para separación y realce sutil.")

    return AudioDiagnostics(
        duration_seconds=round(duration, 2),
        sample_rate=int(sample_rate),
        channels=int(channels),
        peak_dbfs=round(peak_dbfs, 2),
        rms_dbfs=round(rms_dbfs, 2),
        crest_factor_db=round(crest_db, 2),
        clipping_ratio=round(clipping_ratio, 5),
        bandwidth_cutoff_hz=cutoff_hz,
        reverb_proxy=round(reverb_proxy, 3),
        suggested_prompt=suggested_prompt,
        issues_es=issues,
    )

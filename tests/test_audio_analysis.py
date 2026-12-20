import numpy as np

from real_audio_restore.core.audio_analysis import analyze_audio


def test_analyze_detects_clipping_and_low_bandwidth() -> None:
    sr = 48_000
    t = np.linspace(0.0, 2.0, sr * 2, endpoint=False, dtype=np.float32)
    # Tono grave saturado (corte muy bajo + clipping)
    sig = np.clip(2.0 * np.sin(2.0 * np.pi * 440.0 * t), -1.0, 1.0)
    stereo = np.stack([sig, sig], axis=1)

    diag = analyze_audio(stereo, sr)
    assert diag.clipping_ratio > 0.05
    assert diag.bandwidth_cutoff_hz < 10_000
    assert "repair harsh clipping" in diag.suggested_prompt
    assert "high frequencies" in diag.suggested_prompt


def test_analyze_clean_wideband_signal() -> None:
    sr = 48_000
    t = np.linspace(0.0, 1.0, sr, endpoint=False, dtype=np.float32)
    sig = 0.25 * np.sin(2.0 * np.pi * 440.0 * t) + 0.15 * np.sin(2.0 * np.pi * 16_000.0 * t)
    stereo = np.stack([sig, sig], axis=1)

    diag = analyze_audio(stereo, sr)
    assert diag.clipping_ratio == 0.0
    assert diag.bandwidth_cutoff_hz >= 15_000
    assert diag.duration_seconds == 1.0

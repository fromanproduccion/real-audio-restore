from pathlib import Path

import numpy as np

from real_audio_restore.core.audio_io import read_audio, write_wav_pcm16
from real_audio_restore.web_app import (
    build_models_rows,
    mix_stems_to_wav,
    run_analyze,
    run_remix,
    run_separate,
)


def test_web_pipeline_analyze_separate_remix(tmp_path: Path) -> None:
    sr = 48_000
    t = np.linspace(0.0, 1.0, sr, endpoint=False, dtype=np.float32)
    left = 0.25 * np.sin(2.0 * np.pi * 220.0 * t)
    right = 0.25 * np.sin(2.0 * np.pi * 440.0 * t)
    audio = np.stack([left, right], axis=1)

    src = tmp_path / "demo_aire.wav"
    write_wav_pcm16(src, audio, sr)

    diag_md, suggested_prompt, state = run_analyze(str(src))
    assert "Diagnóstico" in diag_md
    assert len(suggested_prompt) > 5
    assert state.get("input_wav")

    status_md, mix_wav, vocal_wav, _drums, _bass, _other, _amb, new_state = run_separate(
        str(src),
        mode="dsp-preview",
        dereverb=True,
        prompt_text=suggested_prompt,
        state=state,
    )
    assert "Separación completa" in status_md
    assert mix_wav is not None and Path(mix_wav).exists()
    assert vocal_wav is not None and Path(vocal_wav).exists()
    assert "vocals" in new_state["stems"]

    remix_status, custom_mix = run_remix(1.0, 0.5, 0.8, 0.7, 0.1, new_state)
    assert "Mezcla actualizada" in remix_status
    assert custom_mix is not None and Path(custom_mix).exists()
    mixed_audio, mixed_sr = read_audio(custom_mix)
    assert mixed_sr == sr
    assert mixed_audio.shape[1] == 2


def test_mix_stems_and_models_rows(tmp_path: Path) -> None:
    sr = 16_000
    sig = np.full((sr // 4, 2), 0.7, dtype=np.float32)
    s1 = write_wav_pcm16(tmp_path / "vocals.wav", sig, sr)
    s2 = write_wav_pcm16(tmp_path / "other.wav", sig, sr)

    out = mix_stems_to_wav(
        {"vocals": str(s1), "other": str(s2)},
        {"vocals": 1.0, "other": 1.0},
        tmp_path / "out.wav",
    )
    mixed, _ = read_audio(out)
    # Anti-clipping normalization should keep output <= 0.99
    assert float(np.max(np.abs(mixed))) <= 0.99

    rows = build_models_rows()
    assert len(rows) >= 6
    assert any("ACE-Step" in str(r[1]) for r in rows)

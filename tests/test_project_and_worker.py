from pathlib import Path

import numpy as np

from real_audio_restore.core.audio_io import compute_waveform_peaks, read_audio, write_wav_pcm16
from real_audio_restore.core.model_manager import ModelManager
from real_audio_restore.core.pipeline import PipelineOrchestrator
from real_audio_restore.core.project import AudioProject


def test_project_cache_and_separation_worker_dsp_preview(tmp_path: Path) -> None:
    sr = 48_000
    t = np.linspace(0.0, 1.0, sr, endpoint=False, dtype=np.float32)
    left = 0.3 * np.sin(2.0 * np.pi * 110.0 * t) + 0.25 * np.sin(2.0 * np.pi * 880.0 * t)
    right = 0.3 * np.sin(2.0 * np.pi * 110.0 * t) + 0.1 * np.sin(2.0 * np.pi * 7000.0 * t)
    audio = np.stack([left, right], axis=1)

    src_wav = tmp_path / "en_vivo.wav"
    write_wav_pcm16(src_wav, audio, sr)

    loaded, loaded_sr = read_audio(src_wav)
    assert loaded_sr == sr
    assert loaded.shape == audio.shape
    assert compute_waveform_peaks(loaded, num_bins=100).shape == (100,)

    project = AudioProject.create_for_file(src_wav, base_dir=tmp_path / "projects")
    assert project.manifest_path.exists()

    orchestrator = PipelineOrchestrator()
    cmd = orchestrator.build_separate_command(
        input_wav=src_wav,
        output_dir=project.stage_dir("01_stems"),
        device="cpu",
        dereverb=True,
        mode="dsp-preview",
    )
    events: list[tuple[float, str]] = []
    res = orchestrator.run_worker(cmd, on_progress=lambda p, m: events.append((p, m)))
    assert res.ok, res.error
    assert res.payload["mode_used"] == "dsp-preview"
    assert len(events) >= 3

    stems = res.payload["stems"]
    for key in ("vocals", "vocals_dereverb", "drums", "bass", "other", "ambience"):
        assert key in stems
        assert Path(stems[key]).exists()

    project.manifest.stems = stems
    project.save()
    reloaded = AudioProject.load(project.root_dir)
    assert set(reloaded.manifest.stems.keys()) == set(stems.keys())


def test_model_manager_lists_all_phases(tmp_path: Path) -> None:
    mgr = ModelManager(models_dir=tmp_path / "models")
    all_models = mgr.list_models()
    assert len(all_models) >= 6
    assert any(m.model_id == "bs-roformer-vocals" and m.phase == 1 for m in all_models)
    assert any(m.model_id == "sonicmaster" and m.phase == 2 for m in all_models)
    assert any(m.model_id == "ace-step-1.5" and m.phase == 3 for m in all_models)
    assert mgr.is_installed("ace-step-1.5") is False


def test_frozen_pipeline_uses_run_worker_flag(monkeypatch) -> None:
    import sys

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    orchestrator = PipelineOrchestrator()
    cmd = orchestrator.build_separate_command(
        input_wav="in.wav",
        output_dir="out",
        device="cuda",
        dereverb=True,
        mode="auto",
    )
    assert cmd[1:3] == ["--run-worker", "separate_worker"]
    assert "-m" not in cmd


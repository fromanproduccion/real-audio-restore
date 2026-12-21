"""Interfaz web (Gradio) para correr Real Audio Restore en Google Colab o navegador local."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import numpy as np

from real_audio_restore import APP_NAME, VERSION
from real_audio_restore.core.audio_analysis import AudioDiagnostics, analyze_audio
from real_audio_restore.core.audio_io import read_audio, write_wav_pcm16
from real_audio_restore.core.device import detect_device_profile
from real_audio_restore.core.model_manager import ModelManager
from real_audio_restore.core.pipeline import PipelineOrchestrator
from real_audio_restore.core.project import AudioProject


def format_diagnostics_markdown(diag: AudioDiagnostics, filename: str) -> str:
    """Formatea el diagnóstico técnico en Markdown legible para la UI web."""
    lines = [
        f"### Diagnóstico: `{filename}`",
        (
            f"- **Duración:** {diag.duration_seconds:.1f} s · "
            f"**Frecuencia:** {diag.sample_rate} Hz · **Canales:** {diag.channels}"
        ),
        (
            f"- **Pico:** {diag.peak_dbfs:.1f} dBFS · **RMS:** {diag.rms_dbfs:.1f} dBFS · "
            f"**Crest:** {diag.crest_factor_db:.1f} dB"
        ),
        (
            f"- **Clipping:** {diag.clipping_ratio * 100:.2f}% · "
            f"**Corte de banda:** ~{diag.bandwidth_cutoff_hz / 1000:.1f} kHz · "
            f"**Reverb proxy:** {diag.reverb_proxy:.2f}"
        ),
        "",
        "**Recomendaciones:**",
    ]
    lines.extend(f"- {issue}" for issue in diag.issues_es)
    return "\n".join(lines)


def mix_stems_to_wav(
    stems: dict[str, str],
    gains: dict[str, float],
    output_path: str | Path,
) -> Path:
    """Mezcla los stems cacheados usando las ganancias del mixer y evita clipping."""
    vocal_path = stems.get("vocals_dereverb") or stems.get("vocals")
    active_map: list[tuple[str, float]] = []
    if vocal_path:
        active_map.append((vocal_path, float(gains.get("vocals", 1.0))))
    for key in ("drums", "bass", "other", "ambience"):
        p = stems.get(key)
        if p:
            active_map.append((p, float(gains.get(key, 1.0))))

    if not active_map:
        raise ValueError("No hay stems disponibles para mezclar.")

    target_sr: int | None = None
    max_len = 0
    loaded: list[tuple[np.ndarray, float]] = []

    for path, gain in active_map:
        if gain <= 0.0 or not Path(path).exists():
            continue
        arr, sr = read_audio(path)
        if target_sr is None:
            target_sr = sr
        if arr.shape[1] == 1:
            arr = np.repeat(arr, 2, axis=1)
        else:
            arr = arr[:, :2]
        max_len = max(max_len, arr.shape[0])
        loaded.append((arr, gain))

    if target_sr is None or max_len == 0:
        raise ValueError("Todas las pistas están silenciadas o no existen.")

    mix = np.zeros((max_len, 2), dtype=np.float32)
    for arr, gain in loaded:
        mix[: arr.shape[0], :] += arr * gain

    peak = float(np.max(np.abs(mix)))
    if peak > 0.99:
        mix = mix * (0.98 / peak)

    return write_wav_pcm16(output_path, mix, target_sr)


def build_models_rows() -> list[list[Any]]:
    mgr = ModelManager()
    rows: list[list[Any]] = []
    for item in mgr.status_summary():
        rows.append(
            [
                f"Fase {item['phase']}",
                item["name"],
                item["role_es"],
                f"{item['min_vram_gb']:.0f} GB",
                f"~{item['approx_size_mb']} MB",
                item["license"],
            ]
        )
    return rows


def run_analyze(audio_path: str | None) -> tuple[str, str, dict[str, Any]]:
    if not audio_path:
        return "Subí un archivo de audio primero.", "", {}

    audio, sr = read_audio(audio_path)
    project = AudioProject.create_for_file(audio_path)
    norm_wav = project.stage_dir("00_input") / "source.wav"
    write_wav_pcm16(norm_wav, audio, sr)

    diag = analyze_audio(audio, sr)
    project.manifest.input_wav = str(norm_wav)
    project.manifest.diagnostics = diag.to_dict()
    if not project.manifest.restoration_prompt:
        project.manifest.restoration_prompt = diag.suggested_prompt
    project.save()

    state = {
        "project_dir": str(project.root_dir),
        "input_wav": str(norm_wav),
        "stems": dict(project.manifest.stems),
    }
    return format_diagnostics_markdown(diag, Path(audio_path).name), diag.suggested_prompt, state


def run_separate(
    audio_path: str | None,
    mode: str,
    dereverb: bool,
    prompt_text: str,
    state: dict[str, Any] | None,
) -> tuple[
    str,
    str | None,
    str | None,
    str | None,
    str | None,
    str | None,
    str | None,
    dict[str, Any],
]:
    if not audio_path:
        return "Subí un archivo de audio antes de separar stems.", None, None, None, None, None, None, state or {}

    if not state or not state.get("input_wav"):
        _md, _suggested, state = run_analyze(audio_path)

    project = AudioProject.load(state["project_dir"])
    profile = detect_device_profile()
    orchestrator = PipelineOrchestrator()

    cmd = orchestrator.build_separate_command(
        input_wav=state["input_wav"],
        output_dir=project.stage_dir("01_stems"),
        device=profile.backend,
        dereverb=dereverb,
        mode=mode,
    )
    res = orchestrator.run_worker(cmd)
    if not res.ok:
        return f"❌ Error en separación: {res.error}", None, None, None, None, None, None, state

    stems = dict(res.payload.get("stems", {}))
    mode_used = str(res.payload.get("mode_used", "unknown"))
    project.manifest.stems = stems
    project.manifest.separation_mode = mode_used
    project.manifest.restoration_prompt = prompt_text.strip()
    project.save()

    new_state = {**state, "stems": stems}
    mix_path = mix_stems_to_wav(
        stems,
        {"vocals": 1.0, "drums": 1.0, "bass": 1.0, "other": 1.0, "ambience": 0.15},
        project.stage_dir("04_exports") / "preview_mix.wav",
    )

    vocal_out = stems.get("vocals_dereverb") or stems.get("vocals")
    status = (
        f"✅ Separación completa con **`{mode_used}`** en **`{profile.backend.upper()}`** · "
        f"Stems generados: {', '.join(sorted(stems.keys()))}"
    )
    return (
        status,
        str(mix_path),
        vocal_out,
        stems.get("drums"),
        stems.get("bass"),
        stems.get("other"),
        stems.get("ambience"),
        new_state,
    )


def run_remix(
    vocals_gain: float,
    drums_gain: float,
    bass_gain: float,
    other_gain: float,
    ambience_gain: float,
    state: dict[str, Any] | None,
) -> tuple[str, str | None]:
    if not state or not state.get("stems"):
        return "Primero ejecutá la separación de stems.", None
    project = AudioProject.load(state["project_dir"])
    gains = {
        "vocals": float(vocals_gain),
        "drums": float(drums_gain),
        "bass": float(bass_gain),
        "other": float(other_gain),
        "ambience": float(ambience_gain),
    }
    project.manifest.mix_settings.update(gains)
    project.save()
    out_wav = mix_stems_to_wav(
        state["stems"],
        gains,
        project.stage_dir("04_exports") / "custom_mix.wav",
    )
    return "✅ Mezcla actualizada.", str(out_wav)


def create_demo():
    """Construye la aplicación Gradio reutilizando el núcleo de Real Audio Restore."""
    import gradio as gr  # type: ignore

    profile = detect_device_profile()

    with gr.Blocks(title=f"{APP_NAME} v{VERSION}", theme=gr.themes.Soft()) as demo:
        state = gr.State({})

        gr.Markdown(
            f"# 🎧 {APP_NAME} `v{VERSION}` (Online / Google Colab)\n"
            f"**Hardware detectado:** {profile.summary_es}"
        )

        with gr.Tab("Estudio de Restauración"):
            audio_in = gr.Audio(
                label="1. Subí tu canción grabada de aire (WAV, MP3, M4A, FLAC)",
                type="filepath",
            )
            with gr.Row():
                btn_analyze = gr.Button("Analizar audio", variant="secondary")
                mode_select = gr.Dropdown(
                    choices=["auto", "roformer", "dsp-preview"],
                    value="auto",
                    label="Motor de separación",
                )
                chk_dereverb = gr.Checkbox(
                    value=True,
                    label="Activar Dereverb (quitar eco de sala)",
                )
                btn_separate = gr.Button("Desarmar Stems (Fase 1)", variant="primary")

            diag_md = gr.Markdown("Subí un audio y presioná **Analizar audio**.")
            prompt_box = gr.Textbox(
                label="Prompt editable para SonicMaster (Fase 2)",
                placeholder="Ej: reduce hollow room reverb, restore missing highs...",
                lines=2,
            )
            status_md = gr.Markdown("")

            gr.Markdown("### 2. Comparación A/B y Stems")
            mix_audio = gr.Audio(label="B · Mezcla reconstruida de stems", type="filepath")
            with gr.Row():
                stem_vocals = gr.Audio(label="Voz real (dereverb si aplica)", type="filepath")
                stem_drums = gr.Audio(label="Batería / Percusión", type="filepath")
            with gr.Row():
                stem_bass = gr.Audio(label="Bajo", type="filepath")
                stem_other = gr.Audio(label="Armonía / Otros", type="filepath")
                stem_ambience = gr.Audio(label="Ambiente / Público", type="filepath")

            gr.Markdown("### 3. Mixer rápido (Manteniendo lo real)")
            with gr.Row():
                sl_vocals = gr.Slider(0.0, 1.5, value=1.0, step=0.05, label="Voz real")
                sl_drums = gr.Slider(0.0, 1.5, value=1.0, step=0.05, label="Batería")
                sl_bass = gr.Slider(0.0, 1.5, value=1.0, step=0.05, label="Bajo")
                sl_other = gr.Slider(0.0, 1.5, value=1.0, step=0.05, label="Otros")
                sl_amb = gr.Slider(0.0, 1.5, value=0.15, step=0.05, label="Ambiente")
            btn_remix = gr.Button("Actualizar mezcla con estos niveles")

            btn_analyze.click(
                fn=run_analyze,
                inputs=[audio_in],
                outputs=[diag_md, prompt_box, state],
            )
            btn_separate.click(
                fn=run_separate,
                inputs=[audio_in, mode_select, chk_dereverb, prompt_box, state],
                outputs=[
                    status_md,
                    mix_audio,
                    stem_vocals,
                    stem_drums,
                    stem_bass,
                    stem_other,
                    stem_ambience,
                    state,
                ],
            )
            btn_remix.click(
                fn=run_remix,
                inputs=[sl_vocals, sl_drums, sl_bass, sl_other, sl_amb, state],
                outputs=[status_md, mix_audio],
            )

        with gr.Tab("Catálogo de Modelos (Fases 1–3)"):
            gr.Markdown(
                "Roadmap de modelos abiertos integrados progresivamente en el mismo pipeline:"
            )
            gr.Dataframe(
                headers=["Fase", "Modelo", "Función", "VRAM mín.", "Tamaño aprox.", "Licencia"],
                value=build_models_rows(),
                interactive=False,
            )

    return demo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Real Audio Restore — Interfaz Web Gradio")
    parser.add_argument("--share", action="store_true", help="Crear enlace público temporal (Colab)")
    parser.add_argument("--port", type=int, default=7860, help="Puerto HTTP local")
    args = parser.parse_args(argv)

    demo = create_demo()
    demo.launch(server_name="0.0.0.0", server_port=args.port, share=args.share)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

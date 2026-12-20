"""Worker de separación de stems y limpieza de reverberación (BS-RoFormer + Dereverb).

Si `audio-separator` está instalado, ejecuta el pipeline real con BS-RoFormer.
En caso contrario (y si mode es `auto` o `dsp-preview`), genera una separación
espectral DSP de vista previa para probar la UI, la caché y el mixer A/B de Fase 1.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import numpy as np

from real_audio_restore.core.audio_io import read_audio, write_wav_pcm16
from real_audio_restore.workers.protocol import emit_error, emit_progress, emit_result


def _has_audio_separator() -> bool:
    try:
        import audio_separator  # noqa: F401  # type: ignore

        return True
    except Exception:
        return False


def _run_roformer(input_wav: Path, output_dir: Path, dereverb: bool) -> dict[str, str]:
    from audio_separator.separator import Separator  # type: ignore

    emit_progress(15, "Cargando BS-RoFormer (vocals / instrumental)...")
    sep = Separator(output_dir=str(output_dir), output_format="WAV")
    sep.load_model("model_bs_roformer_ep_317_sdr_12.9755.ckpt")
    out_files = sep.separate(str(input_wav))

    stems: dict[str, str] = {}
    for raw_name in out_files:
        path = Path(raw_name)
        if not path.is_absolute():
            path = output_dir / path
        lower = path.name.lower()
        if "vocal" in lower:
            stems["vocals"] = str(path)
        elif "instrument" in lower:
            stems["other"] = str(path)

    if dereverb and "vocals" in stems:
        emit_progress(65, "Aplicando BS-RoFormer Dereverb a la voz...")
        derev = Separator(output_dir=str(output_dir), output_format="WAV")
        derev.load_model("dereverb_mel_band_roformer_anvuew_sdr_19.1729.ckpt")
        d_files = derev.separate(stems["vocals"])
        for raw_name in d_files:
            path = Path(raw_name)
            if not path.is_absolute():
                path = output_dir / path
            lower = path.name.lower()
            if "noreverb" in lower or "dry" in lower:
                stems["vocals_dereverb"] = str(path)
            elif "reverb" in lower:
                stems["ambience"] = str(path)

    emit_progress(95, "Stems BS-RoFormer guardados en caché.")
    return stems


def _bandpass_fft(audio: np.ndarray, sr: int, low_hz: float, high_hz: float) -> np.ndarray:
    n = audio.shape[0]
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    mask = ((freqs >= low_hz) & (freqs <= high_hz)).astype(np.float32)
    out = np.empty_like(audio, dtype=np.float32)
    for ch in range(audio.shape[1]):
        spec = np.fft.rfft(audio[:, ch])
        out[:, ch] = np.fft.irfft(spec * mask, n=n).astype(np.float32)
    return out


def _run_dsp_preview(input_wav: Path, output_dir: Path, dereverb: bool) -> dict[str, str]:
    """Separación M/S + bandas de frecuencia para probar el flujo Fase 1 sin pesos GPU."""
    emit_progress(15, "Cargando audio para separación DSP de vista previa...")
    audio, sr = read_audio(input_wav)
    if audio.shape[1] == 1:
        stereo = np.repeat(audio, 2, axis=1)
    else:
        stereo = audio[:, :2]

    mid = 0.5 * (stereo[:, 0] + stereo[:, 1])
    side = 0.5 * (stereo[:, 0] - stereo[:, 1])
    mid_2d = np.stack([mid, mid], axis=1)
    side_2d = np.stack([side, -side], axis=1)

    emit_progress(35, "Extrayendo stem de bajo (preview)...")
    bass = _bandpass_fft(mid_2d, sr, 20.0, 180.0)

    emit_progress(50, "Extrayendo stem vocal central (preview)...")
    vocals = _bandpass_fft(mid_2d, sr, 180.0, 5200.0)

    emit_progress(65, "Extrayendo stem de batería/percusión (preview)...")
    drums = _bandpass_fft(stereo, sr, 5200.0, min(sr / 2.0, 16000.0)) + 0.35 * _bandpass_fft(
        stereo, sr, 40.0, 120.0
    )

    emit_progress(80, "Extrayendo armonía y ambiente estéreo (preview)...")
    other = np.clip(stereo - 0.65 * vocals - 0.55 * bass, -1.0, 1.0)
    ambience = side_2d

    stems: dict[str, str] = {}
    mapping = {
        "vocals": vocals,
        "drums": drums,
        "bass": bass,
        "other": other,
        "ambience": ambience,
    }
    if dereverb:
        # Atenúa suavemente graves/retumbo fuera de rango vocal en modo preview
        mapping["vocals_dereverb"] = _bandpass_fft(vocals, sr, 220.0, 4800.0)

    for stem_name, data in mapping.items():
        out_path = write_wav_pcm16(output_dir / f"{stem_name}.wav", data, sr)
        stems[stem_name] = str(out_path)

    emit_progress(95, "Stems de vista previa (DSP) listos en caché.")
    return stems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Real Audio Restore — Worker de separación")
    parser.add_argument("--input", required=True, help="Ruta al archivo WAV de entrada")
    parser.add_argument("--output-dir", required=True, help="Carpeta destino de stems")
    parser.add_argument("--device", default="cpu", help="Backend: cuda | mps | cpu")
    parser.add_argument("--dereverb", action="store_true", help="Ejecutar limpieza de sala")
    parser.add_argument(
        "--mode",
        choices=("auto", "roformer", "dsp-preview"),
        default="auto",
        help="Motor de separación",
    )
    args = parser.parse_args(argv)

    input_wav = Path(args.input)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not input_wav.exists():
        emit_error(f"Archivo de entrada inexistente: {input_wav}")
        return 1

    try:
        use_roformer = args.mode == "roformer" or (args.mode == "auto" and _has_audio_separator())
        if use_roformer:
            if not _has_audio_separator():
                emit_error(
                    "audio-separator no está instalado. Instalá el extra "
                    "'pip install .[separation]' o usá modo dsp-preview."
                )
                return 2
            stems = _run_roformer(input_wav, output_dir, dereverb=args.dereverb)
            mode_used = "bs-roformer"
        else:
            stems = _run_dsp_preview(input_wav, output_dir, dereverb=args.dereverb)
            mode_used = "dsp-preview"

        emit_progress(100, "Separación finalizada.")
        emit_result({"mode_used": mode_used, "device": args.device, "stems": stems})
        return 0
    except Exception as exc:
        emit_error(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

"""Catálogo y gestor de modelos descargables bajo demanda (Fases 1–3)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    name: str
    phase: int
    role_es: str
    source_repo: str
    filename: str
    approx_size_mb: int
    min_vram_gb: float
    license: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


MODEL_CATALOG: tuple[ModelSpec, ...] = (
    ModelSpec(
        model_id="bs-roformer-vocals",
        name="BS-RoFormer (Voces / Instrumental)",
        phase=1,
        role_es="Separación SOTA de voz principal e instrumental.",
        source_repo="https://github.com/lucidrains/BS-RoFormer",
        filename="model_bs_roformer_ep_317_sdr_12.9755.ckpt",
        approx_size_mb=640,
        min_vram_gb=4.0,
        license="MIT",
    ),
    ModelSpec(
        model_id="bs-roformer-dereverb",
        name="BS-RoFormer Dereverb",
        phase=1,
        role_es="Eliminación de reverberación de sala en grabaciones en vivo.",
        source_repo="https://github.com/Anjok07/ultimatevocalremovergui",
        filename="dereverb_mel_band_roformer_anvuew_sdr_19.1729.ckpt",
        approx_size_mb=460,
        min_vram_gb=4.0,
        license="MIT",
    ),
    ModelSpec(
        model_id="htdemucs-4s",
        name="HTDemucs v4 (4 stems)",
        phase=1,
        role_es="Separación en batería, bajo, voz y otros.",
        source_repo="https://github.com/facebookresearch/demucs",
        filename="htdemucs_ft.yaml",
        approx_size_mb=320,
        min_vram_gb=3.0,
        license="MIT",
    ),
    ModelSpec(
        model_id="sonicmaster",
        name="SonicMaster (Flow Matching)",
        phase=2,
        role_es="Restauración unificada de 19 degradaciones guiada por texto.",
        source_repo="https://github.com/AMAAI-Lab/SonicMaster",
        filename="sonicmaster_fp16.safetensors",
        approx_size_mb=2400,
        min_vram_gb=8.0,
        license="Research / Check repo",
    ),
    ModelSpec(
        model_id="apollo",
        name="Apollo (Repair Lossy)",
        phase=2,
        role_es="Reparación de bandas colapsadas por MP3 / celular.",
        source_repo="https://github.com/JusperLee/Apollo",
        filename="apollo_model.bin",
        approx_size_mb=180,
        min_vram_gb=2.0,
        license="MIT",
    ),
    ModelSpec(
        model_id="universr",
        name="UniverSR (48 kHz STFT Flow)",
        phase=2,
        role_es="Super-resolución sin vocoder separado para devolver agudos.",
        source_repo="https://github.com/woongzip1/UniverSR",
        filename="universr_music.safetensors",
        approx_size_mb=950,
        min_vram_gb=6.0,
        license="MIT",
    ),
    ModelSpec(
        model_id="ace-step-1.5",
        name="ACE-Step 1.5 (Cover & Repaint)",
        phase=3,
        role_es="Repaint quirúrgico y capa de estudio sincronizada manteniendo lo real.",
        source_repo="https://github.com/ACE-Music/ACE-Step-1.5",
        filename="ace_step_1_5_base",
        approx_size_mb=5500,
        min_vram_gb=6.0,
        license="MIT",
    ),
)


class ModelManager:
    """Administra rutas locales y estado de instalación del catálogo de modelos."""

    def __init__(self, models_dir: str | Path | None = None) -> None:
        self.models_dir = (
            Path(models_dir)
            if models_dir is not None
            else Path.home() / ".real-audio-restore" / "models"
        )
        self.models_dir.mkdir(parents=True, exist_ok=True)

    def list_models(self, phase: int | None = None) -> list[ModelSpec]:
        if phase is None:
            return list(MODEL_CATALOG)
        return [m for m in MODEL_CATALOG if m.phase == phase]

    def get_model_path(self, model_id: str) -> Path:
        for spec in MODEL_CATALOG:
            if spec.model_id == model_id:
                return self.models_dir / spec.model_id / spec.filename
        raise KeyError(f"Modelo desconocido en catálogo: {model_id}")

    def is_installed(self, model_id: str) -> bool:
        return self.get_model_path(model_id).exists()

    def status_summary(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for spec in MODEL_CATALOG:
            data = spec.to_dict()
            data["installed"] = self.is_installed(spec.model_id)
            data["local_path"] = str(self.get_model_path(spec.model_id))
            rows.append(data)
        return rows

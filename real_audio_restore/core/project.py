"""Gestión de proyectos locales con caché por etapas (manifest.json)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any


def _slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", text.strip().lower()).strip("-")
    return clean[:40] or "audio"


@dataclass
class ProjectManifest:
    project_id: str
    name: str
    source_path: str
    created_at: str
    updated_at: str
    input_wav: str | None = None
    diagnostics: dict[str, Any] | None = None
    restoration_prompt: str = ""
    separation_mode: str = ""
    stems: dict[str, str] = field(default_factory=dict)
    restored_outputs: dict[str, str] = field(default_factory=dict)
    acestep_outputs: dict[str, str] = field(default_factory=dict)
    mix_settings: dict[str, float] = field(
        default_factory=lambda: {
            "vocals": 1.0,
            "drums": 1.0,
            "bass": 1.0,
            "other": 1.0,
            "ambience": 0.15,
            "acestep_blend": 0.0,
        }
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AudioProject:
    """Representa una carpeta de trabajo persistente para un tema cargado."""

    STAGES = ("00_input", "01_stems", "02_restored", "03_acestep", "04_exports")

    def __init__(self, root_dir: Path, manifest: ProjectManifest) -> None:
        self.root_dir = root_dir
        self.manifest = manifest
        for stage in self.STAGES:
            (self.root_dir / stage).mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.root_dir / "manifest.json"
        if not self.manifest_path.exists():
            self.save()

    @classmethod
    def create_for_file(
        cls,
        source_path: str | Path,
        base_dir: str | Path | None = None,
    ) -> "AudioProject":
        src = Path(source_path).resolve()
        projects_base = (
            Path(base_dir)
            if base_dir is not None
            else Path.home() / ".real-audio-restore" / "projects"
        )
        projects_base.mkdir(parents=True, exist_ok=True)

        digest = hashlib.sha1(str(src).encode("utf-8")).hexdigest()[:8]
        project_id = f"{_slugify(src.stem)}-{digest}"
        root_dir = projects_base / project_id
        manifest_path = root_dir / "manifest.json"
        if manifest_path.exists():
            return cls.load(root_dir)

        now = datetime.now(timezone.utc).isoformat()
        manifest = ProjectManifest(
            project_id=project_id,
            name=src.stem,
            source_path=str(src),
            created_at=now,
            updated_at=now,
        )
        return cls(root_dir=root_dir, manifest=manifest)

    @classmethod
    def load(cls, root_dir: str | Path) -> "AudioProject":
        folder = Path(root_dir)
        data = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        manifest = ProjectManifest(**data)
        return cls(root_dir=folder, manifest=manifest)

    def stage_dir(self, stage: str) -> Path:
        if stage not in self.STAGES:
            raise ValueError(f"Etapa inválida: {stage}")
        path = self.root_dir / stage
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save(self) -> Path:
        self.manifest.updated_at = datetime.now(timezone.utc).isoformat()
        self.manifest_path.write_text(
            json.dumps(self.manifest.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return self.manifest_path

"""Detección automática de hardware y perfil de ejecución (CUDA / MPS / CPU)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import os
import platform
import shutil
import subprocess
from typing import Any


@dataclass(frozen=True)
class DeviceProfile:
    """Describe el hardware detectado y la estrategia segura de inferencia."""

    backend: str  # "cuda" | "mps" | "cpu"
    device_name: str
    os_name: str
    arch: str
    system_ram_gb: float
    vram_gb: float
    precision: str  # "bf16" | "fp16" | "fp32"
    chunk_seconds: int
    use_cpu_offload: bool
    acestep_tier: str  # "xl" | "base" | "short_only" | "disabled"
    summary_es: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_device_profile(
    *,
    backend: str,
    device_name: str,
    os_name: str,
    arch: str,
    system_ram_gb: float,
    vram_gb: float = 0.0,
) -> DeviceProfile:
    """Calcula la estrategia recomendada a partir de las capacidades detectadas."""
    if backend == "cuda":
        if vram_gb >= 22.0:
            return DeviceProfile(
                backend="cuda",
                device_name=device_name,
                os_name=os_name,
                arch=arch,
                system_ram_gb=round(system_ram_gb, 1),
                vram_gb=round(vram_gb, 1),
                precision="bf16",
                chunk_seconds=30,
                use_cpu_offload=False,
                acestep_tier="xl",
                summary_es=(
                    f"NVIDIA CUDA ({device_name}, {vram_gb:.1f} GB VRAM) · "
                    "Máxima velocidad · ACE-Step 1.5 XL disponible"
                ),
            )
        if vram_gb >= 11.5:
            return DeviceProfile(
                backend="cuda",
                device_name=device_name,
                os_name=os_name,
                arch=arch,
                system_ram_gb=round(system_ram_gb, 1),
                vram_gb=round(vram_gb, 1),
                precision="fp16",
                chunk_seconds=30,
                use_cpu_offload=False,
                acestep_tier="base",
                summary_es=(
                    f"NVIDIA CUDA ({device_name}, {vram_gb:.1f} GB VRAM) · "
                    "Restauración completa · ACE-Step 1.5 base"
                ),
            )
        if vram_gb >= 7.5:
            return DeviceProfile(
                backend="cuda",
                device_name=device_name,
                os_name=os_name,
                arch=arch,
                system_ram_gb=round(system_ram_gb, 1),
                vram_gb=round(vram_gb, 1),
                precision="fp16",
                chunk_seconds=20,
                use_cpu_offload=True,
                acestep_tier="base",
                summary_es=(
                    f"NVIDIA CUDA ({device_name}, {vram_gb:.1f} GB VRAM) · "
                    "Modo offload · ACE-Step 1.5 base por bloques"
                ),
            )
        return DeviceProfile(
            backend="cuda",
            device_name=device_name,
            os_name=os_name,
            arch=arch,
            system_ram_gb=round(system_ram_gb, 1),
            vram_gb=round(vram_gb, 1),
            precision="fp16",
            chunk_seconds=12,
            use_cpu_offload=True,
            acestep_tier="short_only",
            summary_es=(
                f"NVIDIA CUDA ({device_name}, {vram_gb:.1f} GB VRAM) · "
                "VRAM ajustada · ACE-Step 1.5 solo para Repaint corto"
            ),
        )

    if backend == "mps":
        if system_ram_gb >= 22.0:
            return DeviceProfile(
                backend="mps",
                device_name=device_name,
                os_name=os_name,
                arch=arch,
                system_ram_gb=round(system_ram_gb, 1),
                vram_gb=round(system_ram_gb * 0.7, 1),
                precision="fp16",
                chunk_seconds=20,
                use_cpu_offload=False,
                acestep_tier="base",
                summary_es=(
                    f"Apple Silicon MPS ({device_name}, {system_ram_gb:.0f} GB RAM unificada) · "
                    "RoFormer + SonicMaster + ACE-Step 1.5 base"
                ),
            )
        return DeviceProfile(
            backend="mps",
            device_name=device_name,
            os_name=os_name,
            arch=arch,
            system_ram_gb=round(system_ram_gb, 1),
            vram_gb=round(system_ram_gb * 0.6, 1),
            precision="fp16",
            chunk_seconds=15,
            use_cpu_offload=True,
            acestep_tier="short_only",
            summary_es=(
                f"Apple Silicon MPS ({device_name}, {system_ram_gb:.0f} GB RAM unificada) · "
                "Un modelo por vez · ACE-Step 1.5 por tramos"
            ),
        )

    return DeviceProfile(
        backend="cpu",
        device_name=device_name or platform.processor() or "CPU",
        os_name=os_name,
        arch=arch,
        system_ram_gb=round(system_ram_gb, 1),
        vram_gb=0.0,
        precision="fp32",
        chunk_seconds=10,
        use_cpu_offload=False,
        acestep_tier="disabled",
        summary_es=(
            f"Modo CPU ({system_ram_gb:.0f} GB RAM) · Ideal para análisis, caché y mixer A/B; "
            "se recomienda Mac Apple Silicon o GPU NVIDIA para modelos generativos."
        ),
    )


def _detect_system_ram_gb() -> float:
    try:
        import psutil  # type: ignore

        return float(psutil.virtual_memory().total) / (1024**3)
    except Exception:
        pass

    system = platform.system()
    if system == "Linux" and os.path.exists("/proc/meminfo"):
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("MemTotal:"):
                        kb = float(line.split()[1])
                        return kb / (1024**2)
        except Exception:
            pass
    elif system == "Darwin":
        try:
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=2)
            return float(out.strip()) / (1024**3)
        except Exception:
            pass
    return 8.0


def _detect_nvidia_via_smi() -> tuple[str, float] | None:
    if shutil.which("nvidia-smi") is None:
        return None
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            text=True,
            timeout=3,
        ).strip()
        if not out:
            return None
        first_line = out.splitlines()[0]
        name, mem_mb = [part.strip() for part in first_line.split(",", 1)]
        return name, float(mem_mb) / 1024.0
    except Exception:
        return None


def detect_device_profile() -> DeviceProfile:
    """Detecta automáticamente CUDA, Apple Silicon MPS o CPU."""
    os_name = platform.system()
    arch = platform.machine()
    ram_gb = _detect_system_ram_gb()

    # 1. Intentar PyTorch si está instalado
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            vram_gb = float(props.total_memory) / (1024**3)
            return build_device_profile(
                backend="cuda",
                device_name=props.name,
                os_name=os_name,
                arch=arch,
                system_ram_gb=ram_gb,
                vram_gb=vram_gb,
            )
        mps_backend = getattr(torch.backends, "mps", None)
        if mps_backend is not None and mps_backend.is_available():
            return build_device_profile(
                backend="mps",
                device_name="Apple Silicon GPU",
                os_name=os_name,
                arch=arch,
                system_ram_gb=ram_gb,
            )
    except Exception:
        pass

    # 2. Fallback sin PyTorch instalado: consultar nvidia-smi o arquitectura macOS arm64
    nvidia = _detect_nvidia_via_smi()
    if nvidia is not None:
        name, vram_gb = nvidia
        return build_device_profile(
            backend="cuda",
            device_name=name,
            os_name=os_name,
            arch=arch,
            system_ram_gb=ram_gb,
            vram_gb=vram_gb,
        )

    if os_name == "Darwin" and arch in ("arm64", "aarch64"):
        return build_device_profile(
            backend="mps",
            device_name="Apple Silicon",
            os_name=os_name,
            arch=arch,
            system_ram_gb=ram_gb,
        )

    return build_device_profile(
        backend="cpu",
        device_name=platform.processor() or arch or "CPU",
        os_name=os_name,
        arch=arch,
        system_ram_gb=ram_gb,
    )

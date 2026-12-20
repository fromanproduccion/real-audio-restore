"""Orquestador de workers en subprocesos con reporte de progreso en JSON lines."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable


ProgressCallback = Callable[[float, str], None]


@dataclass(frozen=True)
class WorkerResult:
    ok: bool
    payload: dict[str, Any]
    error: str = ""


class PipelineOrchestrator:
    """Ejecuta workers pesados aislados del proceso principal de la interfaz."""

    def build_separate_command(
        self,
        *,
        input_wav: str | Path,
        output_dir: str | Path,
        device: str = "cpu",
        dereverb: bool = True,
        mode: str = "auto",
    ) -> list[str]:
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--run-worker", "separate_worker"]
        else:
            cmd = [sys.executable, "-m", "real_audio_restore.workers.separate_worker"]

        cmd.extend(
            [
                "--input",
                str(input_wav),
                "--output-dir",
                str(output_dir),
                "--device",
                device,
                "--mode",
                mode,
            ]
        )
        if dereverb:
            cmd.append("--dereverb")
        return cmd

    def run_worker(
        self,
        cmd: list[str],
        on_progress: ProgressCallback | None = None,
    ) -> WorkerResult:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        result_payload: dict[str, Any] = {}
        error_msg = ""

        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            kind = event.get("type")
            if kind == "progress" and on_progress is not None:
                on_progress(float(event.get("percent", 0.0)), str(event.get("message", "")))
            elif kind == "result":
                result_payload = dict(event.get("data", {}))
            elif kind == "error":
                error_msg = str(event.get("message", "Error desconocido en worker"))

        stderr_text = proc.stderr.read().strip() if proc.stderr is not None else ""
        return_code = proc.wait()

        if return_code != 0 or error_msg:
            return WorkerResult(
                ok=False,
                payload=result_payload,
                error=error_msg or stderr_text or f"Worker terminó con código {return_code}",
            )
        return WorkerResult(ok=True, payload=result_payload)

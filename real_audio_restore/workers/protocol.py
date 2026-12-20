"""Protocolo simple de eventos JSON-lines para comunicación worker -> UI."""

from __future__ import annotations

import json
import sys
from typing import Any


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def emit_progress(percent: float, message: str) -> None:
    _emit({"type": "progress", "percent": round(float(percent), 1), "message": message})


def emit_result(data: dict[str, Any]) -> None:
    _emit({"type": "result", "data": data})


def emit_error(message: str) -> None:
    _emit({"type": "error", "message": message})

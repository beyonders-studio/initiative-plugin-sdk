"""Shared test helpers: the conformance vectors."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CONFORMANCE = Path(__file__).resolve().parents[2] / "conformance"


def vectors(name: str) -> dict[str, Any]:
    return json.loads((CONFORMANCE / name).read_text("utf-8"))

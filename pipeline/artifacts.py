from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_OUTPUT_DIR = Path("outputs")


def save_json(data: dict[str, Any], filename: str, output_dir: Path = DEFAULT_OUTPUT_DIR) -> Path:
    output_dir.mkdir(exist_ok=True)
    path = output_dir / filename
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def to_json(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False)


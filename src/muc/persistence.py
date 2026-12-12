# Copyright (c) 2025. All rights reserved.
"""Atomic persistence helpers for JSON state files."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def atomic_write_json(path: Path, data: Any, *, indent: int = 2) -> None:
    """Write JSON data to ``path`` atomically via a same-directory temporary file.

    Args:
        path: Destination JSON file path.
        data: JSON-serializable payload.
        indent: JSON indentation level.

    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent,
            delete=False,
            mode="w",
            encoding="utf-8",
            suffix=".tmp",
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            json.dump(data, tmp_file, indent=indent, ensure_ascii=False)
            tmp_file.flush()
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

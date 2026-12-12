# Copyright (c) 2025. All rights reserved.
"""Persistent metadata scan cache for audio file validation."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from muc.logging_config import get_logger
from muc.persistence import atomic_write_json
from muc.validators import AudioFileInfo

logger = get_logger(__name__)


class ScanCache:
    """Caches audio file validation results keyed by file path, mtime_ns, and size."""

    def __init__(self, cache_file: Path | None = None) -> None:
        """Initialize the scan cache and load any existing cache entries.

        Args:
            cache_file: Path to the scan cache JSON file. Defaults to ``~/.muc/scan_cache.json``.

        """
        self.cache_file = cache_file or (Path.home() / ".muc" / "scan_cache.json")
        self._entries: dict[str, dict[str, Any]] = {}
        self._dirty = False
        self._load()

    def _load(self) -> None:
        """Load cached scan entries from disk, tolerating missing or corrupt files."""
        if not self.cache_file.exists():
            return
        try:
            with self.cache_file.open(encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._entries = {str(k): v for k, v in data.items() if isinstance(v, dict)}
        except (OSError, json.JSONDecodeError) as e:
            logger.warning(f"Failed to load scan cache ({self.cache_file}): {e}")
            self._entries = {}

    def get_or_validate(
        self,
        path: Path,
        validator: Callable[[Path], AudioFileInfo],
    ) -> AudioFileInfo:
        """Return cached ``AudioFileInfo`` when file metadata matches, else validate and cache.

        Args:
            path: Audio file path.
            validator: Callable returning ``AudioFileInfo`` on cache miss.

        Returns:
            Validated ``AudioFileInfo`` instance.

        """
        key = str(path.resolve())
        try:
            stat = path.stat()
            mtime_ns = stat.st_mtime_ns
            size = stat.st_size
        except OSError:
            return validator(path)

        cached = self._entries.get(key)
        if cached is not None and cached.get("mtime_ns") == mtime_ns and cached.get("size") == size:
            try:
                return AudioFileInfo(
                    path=path,
                    duration=float(cached["duration"]),
                    sample_rate=int(cached["sample_rate"]),
                    channels=int(cached["channels"]),
                    format=str(cached["format"]),
                    is_valid=bool(cached["is_valid"]),
                    error=cached.get("error"),
                )
            except (KeyError, TypeError, ValueError):
                pass

        info = validator(path)
        self._entries[key] = {
            "mtime_ns": mtime_ns,
            "size": size,
            "duration": info.duration,
            "sample_rate": info.sample_rate,
            "channels": info.channels,
            "format": info.format,
            "is_valid": info.is_valid,
            "error": info.error,
        }
        self._dirty = True
        return info

    def invalidate(self, path: Path) -> None:
        """Remove a cached entry if present."""
        key = str(path.resolve())
        if key in self._entries:
            del self._entries[key]
            self._dirty = True

    def clear(self) -> None:
        """Clear all entries from memory and persist an empty cache."""
        self._entries.clear()
        self._dirty = True
        self.save()

    def save(self) -> None:
        """Persist scan cache atomically if modified."""
        if not self._dirty:
            return
        try:
            atomic_write_json(self.cache_file, self._entries)
            self._dirty = False
        except OSError as e:
            logger.warning(f"Failed to save scan cache ({self.cache_file}): {e}")

# Copyright (c) 2025. All rights reserved.
"""Unit tests for ScanCache persistent audio validation cache."""

import json
import os
from pathlib import Path
from unittest.mock import MagicMock

from muc.scan_cache import ScanCache
from muc.validators import AudioFileInfo


def _make_info(path: Path, *, duration: float = 1.5, is_valid: bool = True, error: str | None = None) -> AudioFileInfo:
    """Create a sample AudioFileInfo instance for testing."""
    return AudioFileInfo(
        path=path,
        duration=duration,
        sample_rate=44100,
        channels=2,
        format="WAV",
        is_valid=is_valid,
        error=error,
    )


class TestScanCache:
    """Tests for ScanCache behavior and persistence."""

    def test_cache_miss_calls_validator_and_marks_dirty(self, tmp_path: Path) -> None:
        """Cache miss should invoke validator, store entry, and mark cache dirty."""
        audio = tmp_path / "airhorn.wav"
        audio.write_bytes(b"RIFF1234")
        cache = ScanCache(cache_file=tmp_path / "scan_cache.json")
        validator = MagicMock(return_value=_make_info(audio, duration=2.5))

        info = cache.get_or_validate(audio, validator)

        validator.assert_called_once_with(audio)
        assert info.duration == 2.5
        assert info.is_valid is True
        assert cache._dirty is True

    def test_cache_hit_skips_validator(self, tmp_path: Path) -> None:
        """Subsequent lookup with unchanged mtime and size should return cached info without validating."""
        audio = tmp_path / "airhorn.wav"
        audio.write_bytes(b"RIFF1234")
        cache = ScanCache(cache_file=tmp_path / "scan_cache.json")
        validator = MagicMock(return_value=_make_info(audio, duration=3.0))

        first = cache.get_or_validate(audio, validator)
        second = cache.get_or_validate(audio, validator)

        validator.assert_called_once_with(audio)
        assert first == second
        assert second.duration == 3.0

    def test_invalidation_on_mtime_change(self, tmp_path: Path) -> None:
        """Changing file mtime should invalidate cached entry and re-run validator."""
        audio = tmp_path / "airhorn.wav"
        audio.write_bytes(b"RIFF1234")
        cache = ScanCache(cache_file=tmp_path / "scan_cache.json")
        validator = MagicMock(
            side_effect=[
                _make_info(audio, duration=1.0),
                _make_info(audio, duration=2.0),
            ],
        )

        first = cache.get_or_validate(audio, validator)
        stat = audio.stat()
        os.utime(audio, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))

        second = cache.get_or_validate(audio, validator)

        assert validator.call_count == 2
        assert first.duration == 1.0
        assert second.duration == 2.0

    def test_invalidation_on_size_change(self, tmp_path: Path) -> None:
        """Changing file size should invalidate cached entry even if mtime is preserved."""
        audio = tmp_path / "airhorn.wav"
        audio.write_bytes(b"RIFF1234")
        orig_stat = audio.stat()

        cache = ScanCache(cache_file=tmp_path / "scan_cache.json")
        validator = MagicMock(
            side_effect=[
                _make_info(audio, duration=1.0),
                _make_info(audio, duration=4.0),
            ],
        )

        first = cache.get_or_validate(audio, validator)
        audio.write_bytes(b"RIFF1234567890")
        os.utime(audio, ns=(orig_stat.st_atime_ns, orig_stat.st_mtime_ns))

        second = cache.get_or_validate(audio, validator)

        assert validator.call_count == 2
        assert first.duration == 1.0
        assert second.duration == 4.0

    def test_save_and_reload_from_disk(self, tmp_path: Path) -> None:
        """Saved cache entries should persist to disk and avoid re-validation after reload."""
        audio = tmp_path / "boom.wav"
        audio.write_bytes(b"DATA")
        cache_file = tmp_path / "scan_cache.json"

        cache1 = ScanCache(cache_file=cache_file)
        validator1 = MagicMock(return_value=_make_info(audio, duration=5.5))
        cache1.get_or_validate(audio, validator1)
        cache1.save()

        assert cache_file.exists()
        assert cache1._dirty is False

        cache2 = ScanCache(cache_file=cache_file)
        validator2 = MagicMock(return_value=_make_info(audio, duration=9.9))
        loaded = cache2.get_or_validate(audio, validator2)

        validator2.assert_not_called()
        assert loaded.duration == 5.5
        assert loaded.sample_rate == 44100
        assert loaded.channels == 2
        assert loaded.format == "WAV"
        assert loaded.is_valid is True

    def test_save_noop_when_not_dirty(self, tmp_path: Path) -> None:
        """Calling save() on an unmodified cache should not create a cache file."""
        cache_file = tmp_path / "scan_cache.json"
        cache = ScanCache(cache_file=cache_file)

        cache.save()

        assert not cache_file.exists()

    def test_invalidate_removes_entry(self, tmp_path: Path) -> None:
        """invalidate() should remove a cached entry so next lookup re-validates."""
        audio = tmp_path / "clip.wav"
        audio.write_bytes(b"DATA")
        cache = ScanCache(cache_file=tmp_path / "scan_cache.json")
        validator = MagicMock(
            side_effect=[
                _make_info(audio, duration=1.0),
                _make_info(audio, duration=2.0),
            ],
        )

        cache.get_or_validate(audio, validator)
        cache._dirty = False
        cache.invalidate(audio)

        assert cache._dirty is True
        info = cache.get_or_validate(audio, validator)
        assert validator.call_count == 2
        assert info.duration == 2.0

        # Invalidating an uncached path should be a safe no-op
        cache._dirty = False
        cache.invalidate(tmp_path / "missing.wav")
        assert cache._dirty is False

    def test_clear_empties_memory_and_disk(self, tmp_path: Path) -> None:
        """clear() should clear in-memory entries and persist an empty cache file."""
        audio = tmp_path / "clip.wav"
        audio.write_bytes(b"DATA")
        cache_file = tmp_path / "scan_cache.json"

        cache = ScanCache(cache_file=cache_file)
        validator = MagicMock(return_value=_make_info(audio))
        cache.get_or_validate(audio, validator)
        cache.save()

        cache.clear()
        assert cache._entries == {}
        assert cache._dirty is False

        reloaded = ScanCache(cache_file=cache_file)
        reloaded.get_or_validate(audio, validator)
        assert validator.call_count == 2

    def test_recovers_from_corrupted_json(self, tmp_path: Path) -> None:
        """Corrupted scan_cache.json should not raise and should fall back to empty cache."""
        audio = tmp_path / "clip.wav"
        audio.write_bytes(b"DATA")
        cache_file = tmp_path / "scan_cache.json"
        cache_file.write_text("{not valid json", encoding="utf-8")

        cache = ScanCache(cache_file=cache_file)
        assert cache._entries == {}

        validator = MagicMock(return_value=_make_info(audio, duration=1.2))
        info = cache.get_or_validate(audio, validator)
        validator.assert_called_once_with(audio)
        assert info.duration == 1.2

    def test_recovers_from_malformed_entry_fields(self, tmp_path: Path) -> None:
        """Malformed cached entry fields should fall back to re-validating the file."""
        audio = tmp_path / "clip.wav"
        audio.write_bytes(b"DATA")
        stat = audio.stat()
        cache_file = tmp_path / "scan_cache.json"
        cache_file.write_text(
            json.dumps({str(audio.resolve()): {"mtime_ns": stat.st_mtime_ns, "size": stat.st_size}}),
            encoding="utf-8",
        )

        cache = ScanCache(cache_file=cache_file)
        validator = MagicMock(return_value=_make_info(audio, duration=2.2))
        info = cache.get_or_validate(audio, validator)

        validator.assert_called_once_with(audio)
        assert info.duration == 2.2

    def test_missing_file_falls_back_to_validator(self, tmp_path: Path) -> None:
        """Missing file should delegate directly to validator without caching."""
        missing = tmp_path / "missing.wav"
        cache = ScanCache(cache_file=tmp_path / "scan_cache.json")
        expected = _make_info(missing, duration=0.0, is_valid=False, error="not found")
        validator = MagicMock(return_value=expected)

        info = cache.get_or_validate(missing, validator)

        validator.assert_called_once_with(missing)
        assert info.is_valid is False
        assert cache._entries == {}

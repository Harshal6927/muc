# Copyright (c) 2025. All rights reserved.
"""Unit tests for ScanCache persistent audio validation cache."""

import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from muc.scan_cache import ScanCache
from tests.helpers import make_audio_file_info, write_json


@pytest.fixture
def cache_file(tmp_path: Path) -> Path:
    """Provide a temporary scan cache file path."""
    return tmp_path / "scan_cache.json"


@pytest.fixture
def scan_cache(cache_file: Path) -> ScanCache:
    """Create a ScanCache instance backed by ``cache_file``."""
    return ScanCache(cache_file=cache_file)


def _make_audio_file(tmp_path: Path, name: str = "airhorn.wav", content: bytes = b"RIFF1234") -> Path:
    """Create a temporary file with sample bytes."""
    audio = tmp_path / name
    audio.write_bytes(content)
    return audio


class TestScanCache:
    """Tests for ScanCache behavior and persistence."""

    def test_cache_miss_calls_validator_and_marks_dirty(self, tmp_path: Path, scan_cache: ScanCache) -> None:
        """Cache miss should invoke validator, store entry, and mark cache dirty."""
        audio = _make_audio_file(tmp_path)
        validator = MagicMock(return_value=make_audio_file_info(audio, duration=2.5))

        info = scan_cache.get_or_validate(audio, validator)

        validator.assert_called_once_with(audio)
        assert info.duration == 2.5
        assert info.is_valid is True
        assert scan_cache._dirty is True

    def test_cache_hit_skips_validator(self, tmp_path: Path, scan_cache: ScanCache) -> None:
        """Subsequent lookup with unchanged mtime and size should return cached info without validating."""
        audio = _make_audio_file(tmp_path)
        validator = MagicMock(return_value=make_audio_file_info(audio, duration=3.0))

        first = scan_cache.get_or_validate(audio, validator)
        second = scan_cache.get_or_validate(audio, validator)

        validator.assert_called_once_with(audio)
        assert first == second
        assert second.duration == 3.0

    def test_invalidation_on_mtime_change(self, tmp_path: Path, scan_cache: ScanCache) -> None:
        """Changing file mtime should invalidate cached entry and re-run validator."""
        audio = _make_audio_file(tmp_path)
        validator = MagicMock(
            side_effect=[
                make_audio_file_info(audio, duration=1.0),
                make_audio_file_info(audio, duration=2.0),
            ],
        )

        first = scan_cache.get_or_validate(audio, validator)
        stat = audio.stat()
        os.utime(audio, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))

        second = scan_cache.get_or_validate(audio, validator)

        assert validator.call_count == 2
        assert first.duration == 1.0
        assert second.duration == 2.0

    def test_invalidation_on_size_change(self, tmp_path: Path, scan_cache: ScanCache) -> None:
        """Changing file size should invalidate cached entry even if mtime is preserved."""
        audio = _make_audio_file(tmp_path)
        orig_stat = audio.stat()

        validator = MagicMock(
            side_effect=[
                make_audio_file_info(audio, duration=1.0),
                make_audio_file_info(audio, duration=4.0),
            ],
        )

        first = scan_cache.get_or_validate(audio, validator)
        audio.write_bytes(b"RIFF1234567890")
        os.utime(audio, ns=(orig_stat.st_atime_ns, orig_stat.st_mtime_ns))

        second = scan_cache.get_or_validate(audio, validator)

        assert validator.call_count == 2
        assert first.duration == 1.0
        assert second.duration == 4.0

    def test_save_and_reload_from_disk(self, tmp_path: Path, cache_file: Path, scan_cache: ScanCache) -> None:
        """Saved cache entries should persist to disk and avoid re-validation after reload."""
        audio = _make_audio_file(tmp_path, name="boom.wav", content=b"DATA")

        validator1 = MagicMock(return_value=make_audio_file_info(audio, duration=5.5))
        scan_cache.get_or_validate(audio, validator1)
        scan_cache.save()

        assert cache_file.exists()
        assert scan_cache._dirty is False

        cache2 = ScanCache(cache_file=cache_file)
        validator2 = MagicMock(return_value=make_audio_file_info(audio, duration=9.9))
        loaded = cache2.get_or_validate(audio, validator2)

        validator2.assert_not_called()
        assert loaded.duration == 5.5
        assert loaded.sample_rate == 44100
        assert loaded.channels == 2
        assert loaded.format == "WAV"
        assert loaded.is_valid is True

    def test_save_noop_when_not_dirty(self, cache_file: Path, scan_cache: ScanCache) -> None:
        """Calling save() on an unmodified cache should not create a cache file."""
        scan_cache.save()
        assert not cache_file.exists()

    def test_invalidate_removes_entry(self, tmp_path: Path, scan_cache: ScanCache) -> None:
        """invalidate() should remove a cached entry so next lookup re-validates."""
        audio = _make_audio_file(tmp_path, name="clip.wav", content=b"DATA")
        validator = MagicMock(
            side_effect=[
                make_audio_file_info(audio, duration=1.0),
                make_audio_file_info(audio, duration=2.0),
            ],
        )

        scan_cache.get_or_validate(audio, validator)
        scan_cache._dirty = False
        scan_cache.invalidate(audio)

        assert scan_cache._dirty is True
        info = scan_cache.get_or_validate(audio, validator)
        assert validator.call_count == 2
        assert info.duration == 2.0

        # Invalidating an uncached path should be a safe no-op
        scan_cache._dirty = False
        scan_cache.invalidate(tmp_path / "missing.wav")
        assert scan_cache._dirty is False

    def test_clear_empties_memory_and_disk(self, tmp_path: Path, cache_file: Path, scan_cache: ScanCache) -> None:
        """clear() should clear in-memory entries and persist an empty cache file."""
        audio = _make_audio_file(tmp_path, name="clip.wav", content=b"DATA")
        validator = MagicMock(return_value=make_audio_file_info(audio))
        scan_cache.get_or_validate(audio, validator)
        scan_cache.save()

        scan_cache.clear()
        assert scan_cache._entries == {}
        assert scan_cache._dirty is False

        reloaded = ScanCache(cache_file=cache_file)
        reloaded.get_or_validate(audio, validator)
        assert validator.call_count == 2

    def test_recovers_from_corrupted_json(self, tmp_path: Path, cache_file: Path) -> None:
        """Corrupted scan_cache.json should not raise and should fall back to empty cache."""
        audio = _make_audio_file(tmp_path, name="clip.wav", content=b"DATA")
        cache_file.write_text("{not valid json", encoding="utf-8")

        cache = ScanCache(cache_file=cache_file)
        assert cache._entries == {}

        validator = MagicMock(return_value=make_audio_file_info(audio, duration=1.2))
        info = cache.get_or_validate(audio, validator)
        validator.assert_called_once_with(audio)
        assert info.duration == 1.2

    def test_recovers_from_malformed_entry_fields(self, tmp_path: Path, cache_file: Path) -> None:
        """Malformed cached entry fields should fall back to re-validating the file."""
        audio = _make_audio_file(tmp_path, name="clip.wav", content=b"DATA")
        stat = audio.stat()
        write_json(cache_file, {str(audio.resolve()): {"mtime_ns": stat.st_mtime_ns, "size": stat.st_size}})

        cache = ScanCache(cache_file=cache_file)
        validator = MagicMock(return_value=make_audio_file_info(audio, duration=2.2))
        info = cache.get_or_validate(audio, validator)

        validator.assert_called_once_with(audio)
        assert info.duration == 2.2

    def test_missing_file_falls_back_to_validator(self, tmp_path: Path, scan_cache: ScanCache) -> None:
        """Missing file should delegate directly to validator without caching."""
        missing = tmp_path / "missing.wav"
        expected = make_audio_file_info(missing, duration=0.0, is_valid=False, error="not found")
        validator = MagicMock(return_value=expected)

        info = scan_cache.get_or_validate(missing, validator)

        validator.assert_called_once_with(missing)
        assert info.is_valid is False
        assert scan_cache._entries == {}

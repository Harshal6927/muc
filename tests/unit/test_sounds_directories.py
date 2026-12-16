"""Tests for sounds directories manager module."""

from pathlib import Path

import pytest
from rich.console import Console

from muc.sounds_directories import SoundsDirectoryManager
from tests.helpers import make_sound_dir


class TestSoundsDirectoryManager:
    """Test the SoundsDirectoryManager class."""

    def test_initialization(self, temp_dir: Path) -> None:
        """Test initialization with no directories and with existing directories."""
        empty_manager = SoundsDirectoryManager()
        assert empty_manager.directories == []

        dir1 = make_sound_dir(temp_dir, "sounds1")
        dir2 = make_sound_dir(temp_dir, "sounds2")
        manager = SoundsDirectoryManager([dir1, dir2])
        assert len(manager.directories) == 2
        assert dir1.resolve() in manager.directories
        assert dir2.resolve() in manager.directories

    def test_add_directory(self, temp_dir: Path) -> None:
        """Test adding a directory."""
        manager = SoundsDirectoryManager()
        sounds_dir = make_sound_dir(temp_dir, "sounds")

        assert manager.add_directory(sounds_dir)
        assert sounds_dir.resolve() in manager.directories

    def test_add_directory_creates_if_not_exists(self, temp_dir: Path) -> None:
        """Test that add_directory creates the directory if it doesn't exist."""
        manager = SoundsDirectoryManager()
        sounds_dir = temp_dir / "new_sounds"

        assert not sounds_dir.exists()
        assert manager.add_directory(sounds_dir)
        assert sounds_dir.exists()

    def test_add_directory_duplicate_returns_false(self, temp_dir: Path) -> None:
        """Test that adding a duplicate directory returns False."""
        manager = SoundsDirectoryManager()
        sounds_dir = make_sound_dir(temp_dir, "sounds")

        assert manager.add_directory(sounds_dir)
        assert not manager.add_directory(sounds_dir)

    @pytest.mark.parametrize("exists", [True, False])
    def test_remove_directory(self, temp_dir: Path, exists: bool) -> None:
        """Test removing an existing or missing directory."""
        sounds_dir = make_sound_dir(temp_dir, "sounds") if exists else temp_dir / "sounds"
        manager = SoundsDirectoryManager([sounds_dir] if exists else [])

        assert manager.remove_directory(sounds_dir) is exists
        assert sounds_dir.resolve() not in manager.directories

    def test_scan_all_multiple_directories_and_subdirs(self, temp_dir: Path) -> None:
        """Test scanning across multiple directories, subdirectories, and ignoring non-audio."""
        dir1 = make_sound_dir(temp_dir, "sounds1", ["sound1.wav", "subdir/sound2.mp3", "readme.txt"])
        dir2 = make_sound_dir(temp_dir, "sounds2", ["sound3.ogg"])

        manager = SoundsDirectoryManager([dir1, dir2])
        sounds = manager.scan_all()

        assert "sound1" in sounds
        assert "sound2" in sounds
        assert "sound3" in sounds
        assert "readme" not in sounds
        assert len(sounds) == 3

    def test_scan_all_later_directory_overrides(self, temp_dir: Path) -> None:
        """Test that later directories override earlier ones for same name."""
        dir1 = make_sound_dir(temp_dir, "sounds1", ["sound.wav"])
        dir2 = make_sound_dir(temp_dir, "sounds2", ["sound.mp3"])

        manager = SoundsDirectoryManager([dir1, dir2])
        sounds = manager.scan_all()

        assert "sound" in sounds
        source_dir, file_path = sounds["sound"]
        assert source_dir == dir2.resolve()
        assert file_path == dir2 / "sound.mp3"

    def test_scan_all_ignores_missing_directories(self, temp_dir: Path) -> None:
        """Test that scan_all ignores directories that don't exist."""
        existing = make_sound_dir(temp_dir, "existing", ["sound.wav"])
        missing = temp_dir / "missing"

        manager = SoundsDirectoryManager([existing, missing])
        sounds = manager.scan_all()

        assert "sound" in sounds
        assert len(sounds) == 1

    def test_scan_directory(self, temp_dir: Path) -> None:
        """Test scanning a single directory without adding to manager."""
        sounds_dir = make_sound_dir(temp_dir, "sounds", ["sound.wav"])

        manager = SoundsDirectoryManager()
        sounds = manager.scan_directory(sounds_dir)

        assert "sound" in sounds
        assert len(manager.directories) == 0  # Not added to manager

    def test_get_sound_counts(self, temp_dir: Path) -> None:
        """Test getting sound counts per directory."""
        dir1 = make_sound_dir(temp_dir, "sounds1", ["a.wav", "b.wav"])
        dir2 = make_sound_dir(temp_dir, "sounds2", ["c.wav"])

        manager = SoundsDirectoryManager([dir1, dir2])
        counts = manager.get_sound_counts()

        assert counts[dir1.resolve()] == 2
        assert counts[dir2.resolve()] == 1

    def test_string_round_trip(self, temp_dir: Path) -> None:
        """Test creating manager from string list and exporting directories as strings."""
        dir1 = make_sound_dir(temp_dir, "sounds1")
        dir2 = make_sound_dir(temp_dir, "sounds2")

        manager = SoundsDirectoryManager.from_strings([str(dir1), str(dir2)])
        assert len(manager.directories) == 2

        strings = manager.get_directories_as_strings()
        assert len(strings) == 2
        assert all(isinstance(s, str) for s in strings)

    @pytest.mark.parametrize(
        ("query", "found"),
        [
            ("target", True),
            ("nonexistent", False),
        ],
    )
    def test_find_sound(self, temp_dir: Path, query: str, found: bool) -> None:
        """Test finding an existing or nonexistent sound."""
        sounds_dir = make_sound_dir(temp_dir, "sounds", ["target.wav"])
        manager = SoundsDirectoryManager([sounds_dir])
        result = manager.find_sound(query)

        if found:
            assert result is not None
            _source_dir, file_path = result
            assert file_path == sounds_dir / "target.wav"
        else:
            assert result is None

    def test_find_sound_returns_last_match(self, temp_dir: Path) -> None:
        """Test that find_sound returns the last match (override behavior)."""
        dir1 = make_sound_dir(temp_dir, "sounds1", ["sound.wav"])
        dir2 = make_sound_dir(temp_dir, "sounds2", ["sound.mp3"])

        manager = SoundsDirectoryManager([dir1, dir2])
        result = manager.find_sound("sound")

        assert result is not None
        source_dir, _file_path = result
        assert source_dir == dir2.resolve()

    @pytest.mark.parametrize("has_conflicts", [True, False])
    def test_get_conflicts(self, temp_dir: Path, has_conflicts: bool) -> None:
        """Test getting sounds with name conflicts and when none exist."""
        dir1 = make_sound_dir(temp_dir, "sounds1", ["conflict.wav", "unique.wav"] if has_conflicts else ["sound1.wav"])
        dir2 = make_sound_dir(temp_dir, "sounds2", ["conflict.mp3"] if has_conflicts else ["sound2.wav"])

        manager = SoundsDirectoryManager([dir1, dir2])
        conflicts = manager.get_conflicts()

        if has_conflicts:
            assert "conflict" in conflicts
            assert "unique" not in conflicts
            assert len(conflicts["conflict"]) == 2
        else:
            assert len(conflicts) == 0

    @pytest.mark.parametrize("configured", [True, False])
    def test_list_directories(self, temp_dir: Path, console: Console, configured: bool) -> None:
        """Test list_directories outputs table when configured or message when empty."""
        dirs = [make_sound_dir(temp_dir, "sounds", ["sound.wav"])] if configured else []
        manager = SoundsDirectoryManager(dirs)
        manager.list_directories(console)

        expected = "Sounds Directories" if configured else "No sounds directories configured"
        assert expected in console.export_text()

    @pytest.mark.parametrize("has_conflicts", [True, False])
    def test_show_conflicts(self, temp_dir: Path, console: Console, has_conflicts: bool) -> None:
        """Test show_conflicts outputs conflict details or no-conflicts message."""
        if has_conflicts:
            dir1 = make_sound_dir(temp_dir, "sounds1", ["conflict.wav"])
            dir2 = make_sound_dir(temp_dir, "sounds2", ["conflict.mp3"])
            manager = SoundsDirectoryManager([dir1, dir2])
            manager.show_conflicts(console)
            assert "conflict" in console.export_text().lower()
        else:
            sounds_dir = make_sound_dir(temp_dir, "sounds", ["unique.wav"])
            manager = SoundsDirectoryManager([sounds_dir])
            manager.show_conflicts(console)
            assert "No sound name conflicts found" in console.export_text()

    def test_supported_formats(self, temp_dir: Path) -> None:
        """Test that all supported formats are detected."""
        sounds_dir = make_sound_dir(temp_dir, "sounds", ["a.wav", "b.mp3", "c.ogg", "d.flac", "e.m4a"])

        manager = SoundsDirectoryManager([sounds_dir])
        sounds = manager.scan_all()

        assert len(sounds) == 4
        for valid_name in ("a", "b", "c", "d"):
            assert valid_name in sounds
        assert "e" not in sounds

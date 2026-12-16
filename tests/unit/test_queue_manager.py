# ruff: noqa: DOC201, DOC402
"""Unit tests for the queue manager module."""

import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from muc.queue_manager import QueueManager


@pytest.fixture
def temp_playlists_file() -> Iterator[Path]:
    """Create a temporary playlists file path."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir) / ".muc" / "playlists.json"


@pytest.fixture
def queue_manager(temp_playlists_file: Path) -> QueueManager:
    """Create a QueueManager with a temporary file."""
    return QueueManager(playlists_file=temp_playlists_file)


class TestQueueOperations:
    """Tests for queue operations."""

    def test_add_sounds(self, queue_manager: QueueManager) -> None:
        """Test adding sounds to the queue."""
        count = queue_manager.add("airhorn", "rickroll", "explosion")
        assert count == 3
        assert queue_manager.size() == 3

    def test_next_returns_and_removes(self, queue_manager: QueueManager) -> None:
        """Test next() returns first item, removes it, and returns None when empty."""
        assert queue_manager.next() is None

        queue_manager.add("airhorn", "rickroll")

        first = queue_manager.next()
        assert first == "airhorn"
        assert queue_manager.size() == 1

        second = queue_manager.next()
        assert second == "rickroll"
        assert queue_manager.size() == 0
        assert queue_manager.next() is None

    def test_peek_returns_copy(self, queue_manager: QueueManager) -> None:
        """Test peek() returns copy without modifying queue."""
        queue_manager.add("airhorn", "rickroll")

        items = queue_manager.peek()
        assert items == ["airhorn", "rickroll"]
        assert queue_manager.size() == 2  # Queue unchanged

    def test_clear_removes_all(self, queue_manager: QueueManager) -> None:
        """Test clear() removes all items."""
        queue_manager.add("airhorn", "rickroll", "explosion")
        count = queue_manager.clear()
        assert count == 3
        assert queue_manager.is_empty()

    def test_shuffle(self, queue_manager: QueueManager) -> None:
        """Test shuffle() randomizes order."""
        # Add many items to reduce chance of same order
        sounds = [f"sound{i}" for i in range(20)]
        queue_manager.add(*sounds)

        original = queue_manager.peek()
        queue_manager.shuffle()
        shuffled = queue_manager.peek()

        # Same items, potentially different order
        assert sorted(shuffled) == sorted(original)
        assert queue_manager.size() == 20

    @pytest.mark.parametrize(
        ("target", "expected_removed", "expected_remaining"),
        [
            ("airhorn", 2, ["rickroll", "explosion"]),
            ("nonexistent", 0, ["airhorn", "rickroll", "airhorn", "explosion"]),
        ],
    )
    def test_remove_sound(
        self,
        queue_manager: QueueManager,
        target: str,
        expected_removed: int,
        expected_remaining: list[str],
    ) -> None:
        """Test removing existing or nonexistent sound from queue."""
        queue_manager.add("airhorn", "rickroll", "airhorn", "explosion")

        removed = queue_manager.remove(target)
        assert removed == expected_removed
        assert queue_manager.peek() == expected_remaining


class TestPlaylistOperations:
    """Tests for playlist save/load operations."""

    def test_save_playlist(self, queue_manager: QueueManager) -> None:
        """Test saving queue as playlist."""
        queue_manager.add("airhorn", "rickroll")

        result = queue_manager.save_playlist("gaming")
        assert result is True
        assert "gaming" in queue_manager.playlists
        assert queue_manager.playlists["gaming"] == ["airhorn", "rickroll"]

    def test_save_empty_queue_fails(self, queue_manager: QueueManager) -> None:
        """Test saving empty queue fails."""
        result = queue_manager.save_playlist("empty")
        assert result is False

    @pytest.mark.parametrize(
        ("playlist_name", "append", "expected_result", "expected_queue"),
        [
            ("gaming", False, True, ["airhorn", "rickroll"]),
            ("gaming", True, True, ["explosion", "airhorn", "rickroll"]),
            ("nonexistent", False, False, ["explosion"]),
        ],
    )
    def test_load_playlist(
        self,
        queue_manager: QueueManager,
        playlist_name: str,
        append: bool,
        expected_result: bool,
        expected_queue: list[str],
    ) -> None:
        """Test loading existing (replace/append) and nonexistent playlists."""
        queue_manager.add("airhorn", "rickroll")
        queue_manager.save_playlist("gaming")
        queue_manager.clear()

        queue_manager.add("explosion")

        result = queue_manager.load_playlist(playlist_name, append=append)
        assert result is expected_result
        assert queue_manager.peek() == expected_queue

    @pytest.mark.parametrize(
        ("target", "expected"),
        [
            ("gaming", True),
            ("nonexistent", False),
        ],
    )
    def test_delete_playlist(self, queue_manager: QueueManager, target: str, expected: bool) -> None:
        """Test deleting an existing or nonexistent playlist."""
        queue_manager.add("airhorn")
        queue_manager.save_playlist("gaming")

        result = queue_manager.delete_playlist(target)
        assert result is expected
        assert target not in queue_manager.playlists

    def test_list_playlists(self, queue_manager: QueueManager) -> None:
        """Test listing playlists with sizes."""
        queue_manager.add("airhorn", "rickroll")
        queue_manager.save_playlist("gaming")

        queue_manager.clear()
        queue_manager.add("explosion")
        queue_manager.save_playlist("effects")

        playlists = queue_manager.list_playlists()
        assert playlists == {"gaming": 2, "effects": 1}

    @pytest.mark.parametrize(
        ("target", "expected"),
        [
            ("gaming", ["airhorn", "rickroll"]),
            ("nonexistent", None),
        ],
    )
    def test_get_playlist(self, queue_manager: QueueManager, target: str, expected: list[str] | None) -> None:
        """Test getting existing or nonexistent playlist contents."""
        queue_manager.add("airhorn", "rickroll")
        queue_manager.save_playlist("gaming")

        assert queue_manager.get_playlist(target) == expected

    @pytest.mark.parametrize(
        ("old_name", "new_name", "expected"),
        [
            ("old_name", "new_name", True),
            ("nonexistent", "new_name", False),
            ("old_name", "existing", False),
        ],
    )
    def test_rename_playlist(
        self,
        queue_manager: QueueManager,
        old_name: str,
        new_name: str,
        expected: bool,
    ) -> None:
        """Test renaming playlists for valid, nonexistent, and colliding targets."""
        queue_manager.add("airhorn")
        queue_manager.save_playlist("old_name")
        queue_manager.clear()
        queue_manager.add("rickroll")
        queue_manager.save_playlist("existing")

        result = queue_manager.rename_playlist(old_name, new_name)
        assert result is expected
        if expected:
            assert old_name not in queue_manager.playlists
            assert new_name in queue_manager.playlists


class TestPlaylistPersistence:
    """Tests for playlist persistence."""

    def test_save_and_load_playlists(self, temp_playlists_file: Path) -> None:
        """Test playlists persist across manager instances."""
        # Create and populate manager
        manager1 = QueueManager(playlists_file=temp_playlists_file)
        manager1.add("airhorn", "rickroll")
        manager1.save_playlist("gaming")

        # Create new manager to load from file
        manager2 = QueueManager(playlists_file=temp_playlists_file)

        assert "gaming" in manager2.playlists
        assert manager2.playlists["gaming"] == ["airhorn", "rickroll"]

    def test_load_corrupted_file(self, temp_playlists_file: Path) -> None:
        """Test loading corrupted playlists file."""
        temp_playlists_file.parent.mkdir(parents=True, exist_ok=True)
        temp_playlists_file.write_text("invalid json {{{", encoding="utf-8")

        # Should not raise, just start fresh
        manager = QueueManager(playlists_file=temp_playlists_file)
        assert manager.playlists == {}


class TestQueuePersistence:
    """Tests for cross-instance queue persistence and recovery."""

    def test_queue_persists_across_operations(self, temp_playlists_file: Path) -> None:
        """Test add, next, remove, shuffle, clear, and load_playlist persist across instances."""
        manager = QueueManager(playlists_file=temp_playlists_file)

        manager.add("airhorn", "rickroll", "explosion", "airhorn")
        assert QueueManager(playlists_file=temp_playlists_file).peek() == [
            "airhorn",
            "rickroll",
            "explosion",
            "airhorn",
        ]

        assert manager.next() == "airhorn"
        assert QueueManager(playlists_file=temp_playlists_file).peek() == [
            "rickroll",
            "explosion",
            "airhorn",
        ]

        assert manager.remove("airhorn") == 1
        assert QueueManager(playlists_file=temp_playlists_file).peek() == [
            "rickroll",
            "explosion",
        ]

        manager.save_playlist("combo")
        manager.clear()
        assert QueueManager(playlists_file=temp_playlists_file).is_empty() is True

        assert manager.load_playlist("combo") is True
        assert QueueManager(playlists_file=temp_playlists_file).peek() == [
            "rickroll",
            "explosion",
        ]

        manager.clear()
        sounds = [f"sound{i}" for i in range(20)]
        manager.add(*sounds)
        manager.shuffle()
        shuffled = manager.peek()
        assert QueueManager(playlists_file=temp_playlists_file).peek() == shuffled

    def test_explicit_queue_file_parameter(self, temp_playlists_file: Path) -> None:
        """Test explicit queue_file overrides default queue.json location."""
        custom_queue = temp_playlists_file.parent / "custom_queue.json"
        manager1 = QueueManager(playlists_file=temp_playlists_file, queue_file=custom_queue)
        manager1.add("airhorn", "clap")

        assert custom_queue.exists()
        manager2 = QueueManager(playlists_file=temp_playlists_file, queue_file=custom_queue)
        assert manager2.peek() == ["airhorn", "clap"]

    def test_load_corrupted_queue_file(self, temp_playlists_file: Path) -> None:
        """Test loading corrupted queue.json recovers gracefully."""
        queue_file = temp_playlists_file.parent / "queue.json"
        queue_file.parent.mkdir(parents=True, exist_ok=True)
        queue_file.write_text("invalid json {{{", encoding="utf-8")

        manager = QueueManager(playlists_file=temp_playlists_file)
        assert manager.is_empty() is True

    @pytest.mark.parametrize("payload", ['{"not": "a list"}', '"just a string"', "123", "null"])
    def test_load_non_list_queue_file(self, temp_playlists_file: Path, payload: str) -> None:
        """Test loading non-list queue.json recovers gracefully with empty deque."""
        queue_file = temp_playlists_file.parent / "queue.json"
        queue_file.parent.mkdir(parents=True, exist_ok=True)
        queue_file.write_text(payload, encoding="utf-8")

        manager = QueueManager(playlists_file=temp_playlists_file)
        assert manager.is_empty() is True

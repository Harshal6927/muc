# Copyright (c) 2025. All rights reserved.
# ruff: noqa: DOC201, DOC402
"""Unit tests for the metadata module."""

import tempfile
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from muc.metadata import MetadataManager, SoundMetadata
from muc.persistence import atomic_write_json


@pytest.fixture
def temp_metadata_file() -> Iterator[Path]:
    """Create a temporary metadata file path."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir) / ".muc" / "metadata.json"


@pytest.fixture
def metadata_manager(temp_metadata_file: Path) -> MetadataManager:
    """Create a MetadataManager with a temporary file."""
    return MetadataManager(metadata_file=temp_metadata_file)


class TestSoundMetadata:
    """Tests for SoundMetadata dataclass."""

    def test_default_values(self) -> None:
        """Test default values for SoundMetadata."""
        meta = SoundMetadata()
        assert meta.tags == []
        assert meta.volume == 1.0
        assert meta.favorite is False
        assert meta.play_count == 0
        assert meta.last_played is None

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        now = datetime.now(tz=UTC)
        meta = SoundMetadata(
            tags=["meme", "loud"],
            volume=0.8,
            favorite=True,
            play_count=42,
            last_played=now,
        )
        data = meta.to_dict()

        assert data["tags"] == ["meme", "loud"]
        assert data["volume"] == 0.8
        assert data["favorite"] is True
        assert data["play_count"] == 42
        assert data["last_played"] == now.isoformat()

    def test_to_dict_none_last_played(self) -> None:
        """Test to_dict with None last_played."""
        meta = SoundMetadata()
        data = meta.to_dict()
        assert data["last_played"] is None

    def test_from_dict(self) -> None:
        """Test from_dict deserialization."""
        data = {
            "tags": ["effect", "gaming"],
            "volume": 1.5,
            "favorite": True,
            "play_count": 100,
            "last_played": "2025-11-25T10:30:00+00:00",
        }
        meta = SoundMetadata.from_dict(data)

        assert meta.tags == ["effect", "gaming"]
        assert meta.volume == 1.5
        assert meta.favorite is True
        assert meta.play_count == 100
        assert meta.last_played is not None

    def test_from_dict_with_defaults(self) -> None:
        """Test from_dict with minimal data uses defaults."""
        meta = SoundMetadata.from_dict({})
        assert meta.tags == []
        assert meta.volume == 1.0
        assert meta.favorite is False
        assert meta.play_count == 0
        assert meta.last_played is None


class TestMetadataManager:
    """Tests for MetadataManager class."""

    def test_init_creates_empty_state(self, metadata_manager: MetadataManager) -> None:
        """Test initialization creates empty state when no file exists."""
        assert metadata_manager.sounds == {}
        assert metadata_manager.all_tags == set()

    def test_get_metadata_creates_default(self, metadata_manager: MetadataManager) -> None:
        """Test get_metadata creates default metadata for unknown sounds."""
        meta = metadata_manager.get_metadata("new_sound")
        assert meta.tags == []
        assert meta.volume == 1.0
        assert "new_sound" in metadata_manager.sounds

    def test_add_tag(self, metadata_manager: MetadataManager) -> None:
        """Test adding tags to a sound."""
        assert metadata_manager.add_tag("airhorn", "meme") is True
        assert metadata_manager.add_tag("airhorn", "loud") is True

        meta = metadata_manager.get_metadata("airhorn")
        assert "meme" in meta.tags
        assert "loud" in meta.tags
        assert "meme" in metadata_manager.all_tags
        assert "loud" in metadata_manager.all_tags

    def test_add_duplicate_tag_returns_false(self, metadata_manager: MetadataManager) -> None:
        """Test adding duplicate tag returns False."""
        metadata_manager.add_tag("airhorn", "meme")
        assert metadata_manager.add_tag("airhorn", "meme") is False

    def test_add_tag_normalizes_case(self, metadata_manager: MetadataManager) -> None:
        """Test tags are normalized to lowercase."""
        metadata_manager.add_tag("airhorn", "MEME")
        meta = metadata_manager.get_metadata("airhorn")
        assert "meme" in meta.tags

    def test_remove_tag(self, metadata_manager: MetadataManager) -> None:
        """Test removing tags from a sound."""
        metadata_manager.add_tag("airhorn", "meme")
        metadata_manager.add_tag("airhorn", "loud")

        assert metadata_manager.remove_tag("airhorn", "meme") is True

        meta = metadata_manager.get_metadata("airhorn")
        assert "meme" not in meta.tags
        assert "loud" in meta.tags

    def test_remove_nonexistent_tag_returns_false(self, metadata_manager: MetadataManager) -> None:
        """Test removing nonexistent tag returns False."""
        assert metadata_manager.remove_tag("airhorn", "nonexistent") is False

    def test_get_sounds_by_tag(self, metadata_manager: MetadataManager) -> None:
        """Test filtering sounds by tag."""
        metadata_manager.add_tag("airhorn", "meme")
        metadata_manager.add_tag("rickroll", "meme")
        metadata_manager.add_tag("explosion", "effect")

        meme_sounds = metadata_manager.get_sounds_by_tag("meme")
        assert "airhorn" in meme_sounds
        assert "rickroll" in meme_sounds
        assert "explosion" not in meme_sounds

    def test_get_sounds_by_tags_or_logic(self, metadata_manager: MetadataManager) -> None:
        """Test filtering sounds by multiple tags (OR logic)."""
        metadata_manager.add_tag("airhorn", "meme")
        metadata_manager.add_tag("explosion", "effect")
        metadata_manager.add_tag("music", "calm")

        sounds = metadata_manager.get_sounds_by_tags(["meme", "effect"])
        assert "airhorn" in sounds
        assert "explosion" in sounds
        assert "music" not in sounds

    def test_set_favorite(self, metadata_manager: MetadataManager) -> None:
        """Test setting favorite status."""
        metadata_manager.set_favorite("airhorn", is_favorite=True)
        assert metadata_manager.get_metadata("airhorn").favorite is True

        metadata_manager.set_favorite("airhorn", is_favorite=False)
        assert metadata_manager.get_metadata("airhorn").favorite is False

    def test_toggle_favorite(self, metadata_manager: MetadataManager) -> None:
        """Test toggling favorite status."""
        assert metadata_manager.toggle_favorite("airhorn") is True
        assert metadata_manager.toggle_favorite("airhorn") is False
        assert metadata_manager.toggle_favorite("airhorn") is True

    def test_get_favorites(self, metadata_manager: MetadataManager) -> None:
        """Test getting favorite sounds."""
        metadata_manager.set_favorite("airhorn", is_favorite=True)
        metadata_manager.set_favorite("rickroll", is_favorite=True)
        metadata_manager.set_favorite("explosion", is_favorite=False)

        favorites = metadata_manager.get_favorites()
        assert "airhorn" in favorites
        assert "rickroll" in favorites
        assert "explosion" not in favorites

    def test_set_volume(self, metadata_manager: MetadataManager) -> None:
        """Test setting per-sound volume."""
        metadata_manager.set_volume("airhorn", 0.5)
        assert metadata_manager.get_metadata("airhorn").volume == 0.5

    def test_set_volume_clamped(self, metadata_manager: MetadataManager) -> None:
        """Test volume is clamped to valid range."""
        metadata_manager.set_volume("airhorn", 3.0)
        assert metadata_manager.get_metadata("airhorn").volume == 2.0

        metadata_manager.set_volume("airhorn", -1.0)
        assert metadata_manager.get_metadata("airhorn").volume == 0.0

    def test_record_play(self, metadata_manager: MetadataManager) -> None:
        """Test recording play events."""
        metadata_manager.record_play("airhorn")
        metadata_manager.record_play("airhorn")

        meta = metadata_manager.get_metadata("airhorn")
        assert meta.play_count == 2
        assert meta.last_played is not None

    def test_record_play_deferred_and_flush(
        self,
        metadata_manager: MetadataManager,
        temp_metadata_file: Path,
    ) -> None:
        """Test record_play(save=False) marks dirty without writing, and flush() writes once."""
        with patch("muc.metadata.atomic_write_json", wraps=atomic_write_json) as mock_write:
            metadata_manager.record_play("airhorn", save=False)

            assert metadata_manager._dirty is True
            assert metadata_manager.get_metadata("airhorn").play_count == 1
            mock_write.assert_not_called()
            assert not temp_metadata_file.exists()

            flushed = metadata_manager.flush()
            assert flushed is True
            assert metadata_manager._dirty is False
            mock_write.assert_called_once()
            assert temp_metadata_file.exists()

            mock_write.reset_mock()
            flushed_again = metadata_manager.flush()
            assert flushed_again is False
            mock_write.assert_not_called()

        reloaded = MetadataManager(metadata_file=temp_metadata_file)
        assert reloaded.get_metadata("airhorn").play_count == 1

    def test_get_all_tags_with_counts(self, metadata_manager: MetadataManager) -> None:
        """Test getting all tags with their counts."""
        metadata_manager.add_tag("airhorn", "meme")
        metadata_manager.add_tag("rickroll", "meme")
        metadata_manager.add_tag("airhorn", "loud")

        counts = metadata_manager.get_all_tags_with_counts()
        assert counts["meme"] == 2
        assert counts["loud"] == 1

    def test_save_and_load(self, temp_metadata_file: Path) -> None:
        """Test saving and loading metadata."""
        # Create and populate manager
        manager1 = MetadataManager(metadata_file=temp_metadata_file)
        manager1.add_tag("airhorn", "meme")
        manager1.set_favorite("airhorn", is_favorite=True)
        manager1.set_volume("airhorn", 0.8)
        manager1.record_play("airhorn")

        # Create new manager to load from file
        manager2 = MetadataManager(metadata_file=temp_metadata_file)

        meta = manager2.get_metadata("airhorn")
        assert "meme" in meta.tags
        assert meta.favorite is True
        assert meta.volume == 0.8
        assert meta.play_count == 1

    def test_load_corrupted_file(self, temp_metadata_file: Path) -> None:
        """Test loading corrupted metadata file."""
        temp_metadata_file.parent.mkdir(parents=True, exist_ok=True)
        temp_metadata_file.write_text("invalid json {{{", encoding="utf-8")

        # Should not raise, just start fresh
        manager = MetadataManager(metadata_file=temp_metadata_file)
        assert manager.sounds == {}

    def test_cleanup_unused_tags(self, metadata_manager: MetadataManager) -> None:
        """Test cleanup of unused tags."""
        metadata_manager.add_tag("airhorn", "meme")
        metadata_manager.all_tags.add("unused_tag")

        removed = metadata_manager.cleanup_unused_tags()
        assert removed == 1
        assert "unused_tag" not in metadata_manager.all_tags
        assert "meme" in metadata_manager.all_tags

    def test_add_tags_writes_once(self, metadata_manager: MetadataManager, temp_metadata_file: Path) -> None:
        """Test add_tags normalizes, skips duplicates/empty, and writes once."""
        metadata_manager.add_tag("airhorn", "existing")

        with patch("muc.metadata.atomic_write_json", wraps=atomic_write_json) as mock_write:
            added = metadata_manager.add_tags("airhorn", [" MEME ", "meme", "", "  ", "existing", "Loud"])

        assert added == ["meme", "loud"]
        assert mock_write.call_count == 1
        meta = MetadataManager(metadata_file=temp_metadata_file).get_metadata("airhorn")
        assert meta.tags == ["existing", "meme", "loud"]

    def test_add_tags_noop_does_not_write(self, metadata_manager: MetadataManager) -> None:
        """Test add_tags does not save when no new tags are added."""
        metadata_manager.add_tag("airhorn", "meme")

        with patch("muc.metadata.atomic_write_json") as mock_write:
            added = metadata_manager.add_tags("airhorn", ["meme", "  ", ""])

        assert added == []
        mock_write.assert_not_called()

    def test_remove_tags_writes_once(self, metadata_manager: MetadataManager, temp_metadata_file: Path) -> None:
        """Test remove_tags removes matching tags and writes once."""
        metadata_manager.add_tags("airhorn", ["meme", "loud", "gaming"])

        with patch("muc.metadata.atomic_write_json", wraps=atomic_write_json) as mock_write:
            removed = metadata_manager.remove_tags("airhorn", [" MEME ", "meme", "", "missing", "Gaming"])

        assert removed == ["meme", "gaming"]
        assert mock_write.call_count == 1
        meta = MetadataManager(metadata_file=temp_metadata_file).get_metadata("airhorn")
        assert meta.tags == ["loud"]

    def test_remove_tags_noop_does_not_write(self, metadata_manager: MetadataManager) -> None:
        """Test remove_tags does not save when no tags are removed."""
        metadata_manager.add_tag("airhorn", "meme")

        with patch("muc.metadata.atomic_write_json") as mock_write:
            removed = metadata_manager.remove_tags("airhorn", ["nonexistent", ""])

        assert removed == []
        mock_write.assert_not_called()

    def test_concurrent_record_play_and_add_tag(self, temp_metadata_file: Path) -> None:
        """Test concurrent record_play and add_tag calls do not corrupt data."""
        manager = MetadataManager(metadata_file=temp_metadata_file)
        num_threads = 8
        plays_per_thread = 15
        errors: list[BaseException] = []

        def worker(thread_idx: int) -> None:
            try:
                for step in range(plays_per_thread):
                    manager.record_play("airhorn")
                    manager.add_tag("airhorn", f"tag_{thread_idx}_{step}")
            except BaseException as exc:  # pragma: no cover - test failure diagnostic
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(num_threads)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert errors == []

        reloaded = MetadataManager(metadata_file=temp_metadata_file)
        meta = reloaded.get_metadata("airhorn")
        assert meta.play_count == num_threads * plays_per_thread
        assert len(meta.tags) == num_threads * plays_per_thread

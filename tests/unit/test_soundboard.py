# Copyright (c) 2025. All rights reserved.
"""Unit tests for Soundboard class."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from rich.console import Console

from muc.metadata import MetadataManager
from muc.soundboard import Soundboard
from tests.helpers import make_sound_dir, touch_files


@pytest.fixture(autouse=True)
def use_mock_audio_validation(mock_audio_validation: MagicMock) -> MagicMock:
    """Use mock audio validation for all soundboard tests.

    Returns:
        The mock audio validation object.

    """
    return mock_audio_validation


@pytest.fixture
def soundboard(mock_audio_manager: MagicMock, temp_sounds_dir: Path, console: Console) -> Soundboard:
    """Create a Soundboard initialized against ``temp_sounds_dir``."""
    return Soundboard(mock_audio_manager, temp_sounds_dir, console)


class TestSoundboardScanning:
    """Tests for sound file scanning functionality."""

    def test_scans_supported_formats(self, soundboard: Soundboard) -> None:
        """Should find all supported audio formats."""
        assert "sound1" in soundboard.sounds  # .wav
        assert "sound2" in soundboard.sounds  # .mp3
        assert "sound3" in soundboard.sounds  # .ogg
        assert "sound4" in soundboard.sounds  # .flac in subdirectory

    def test_scans_recursively(self, soundboard: Soundboard, temp_sounds_dir: Path) -> None:
        """Should find sounds in subdirectories."""
        assert "sound4" in soundboard.sounds
        assert soundboard.sounds["sound4"] == temp_sounds_dir / "subdir" / "sound4.flac"

    def test_ignores_unsupported_formats(
        self,
        console: Console,
        temp_sounds_dir: Path,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Should ignore non-audio files."""
        touch_files(temp_sounds_dir, ["readme.txt", "image.png", "data.json"])

        sb = Soundboard(mock_audio_manager, temp_sounds_dir, console)

        assert "readme" not in sb.sounds
        assert "image" not in sb.sounds
        assert "data" not in sb.sounds

    def test_handles_missing_directory(self, console: Console, temp_dir: Path, mock_audio_manager: MagicMock) -> None:
        """Should handle non-existent sounds directory gracefully."""
        sb = Soundboard(mock_audio_manager, temp_dir / "nonexistent", console)
        assert len(sb.sounds) == 0

    def test_handles_empty_directory(self, console: Console, temp_dir: Path, mock_audio_manager: MagicMock) -> None:
        """Should handle empty sounds directory."""
        empty_dir = make_sound_dir(temp_dir, "empty_sounds")
        sb = Soundboard(mock_audio_manager, empty_dir, console)
        assert len(sb.sounds) == 0

    def test_uses_stem_as_sound_name(self, soundboard: Soundboard, temp_sounds_dir: Path) -> None:
        """Should use filename without extension as sound name."""
        assert "sound1" in soundboard.sounds
        assert soundboard.sounds["sound1"] == temp_sounds_dir / "sound1.wav"

    def test_ignores_m4a_format(self, console: Console, temp_sounds_dir: Path, mock_audio_manager: MagicMock) -> None:
        """Should ignore unsupported .m4a audio format."""
        (temp_sounds_dir / "music.m4a").touch()

        sb = Soundboard(mock_audio_manager, temp_sounds_dir, console)

        assert "music" not in sb.sounds


class TestSoundboardHotkeys:
    """Tests for hotkey functionality."""

    def test_setup_default_hotkeys(self, soundboard: Soundboard) -> None:
        """Should assign F1-F10 to first 10 sounds alphabetically."""
        soundboard.setup_default_hotkeys()

        assert "<f1>" in soundboard.hotkeys
        assert soundboard.hotkeys["<f1>"] == "sound1"
        assert soundboard.hotkeys["<f2>"] == "sound2"
        assert soundboard.hotkeys["<f3>"] == "sound3"
        assert soundboard.hotkeys["<f4>"] == "sound4"

    def test_setup_default_hotkeys_limits_to_10(
        self,
        console: Console,
        temp_dir: Path,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Should only assign hotkeys to first 10 sounds."""
        sounds_dir = make_sound_dir(temp_dir, "many_sounds", [f"sound{i:02d}.wav" for i in range(1, 16)])

        sb = Soundboard(mock_audio_manager, sounds_dir, console)
        sb.setup_default_hotkeys()

        assert len(sb.hotkeys) == 10
        assert "<f10>" in sb.hotkeys
        assert "<f11>" not in sb.hotkeys

    def test_set_hotkey_valid_sound(self, soundboard: Soundboard) -> None:
        """Should allow custom hotkey binding for valid sound."""
        result = soundboard.set_hotkey("<ctrl>+<alt>+a", "sound1")

        assert result is True
        assert soundboard.hotkeys["<ctrl>+<alt>+a"] == "sound1"

    def test_set_hotkey_invalid_sound(self, soundboard: Soundboard) -> None:
        """Should reject hotkey binding for non-existent sound."""
        result = soundboard.set_hotkey("<f1>", "nonexistent")

        assert result is False
        assert "<f1>" not in soundboard.hotkeys

    def test_set_hotkey_overwrites_existing(self, soundboard: Soundboard) -> None:
        """Should overwrite existing hotkey binding."""
        soundboard.set_hotkey("<f1>", "sound1")
        soundboard.set_hotkey("<f1>", "sound2")

        assert soundboard.hotkeys["<f1>"] == "sound2"


class TestSoundboardPlayback:
    """Tests for sound playback."""

    def test_play_sound_valid(self, soundboard: Soundboard, mock_audio_manager: MagicMock) -> None:
        """Should play valid sound through audio manager."""
        result = soundboard.play_sound("sound1")

        assert result is True
        mock_audio_manager.play_audio.assert_called_once()

    def test_play_sound_with_correct_path(
        self,
        soundboard: Soundboard,
        temp_sounds_dir: Path,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Should pass correct audio file path to audio manager."""
        soundboard.play_sound("sound1")

        expected_path = temp_sounds_dir / "sound1.wav"
        mock_audio_manager.play_audio.assert_called_with(
            expected_path,
            blocking=False,
            sound_volume=1.0,
        )

    def test_play_sound_invalid(self, soundboard: Soundboard, mock_audio_manager: MagicMock) -> None:
        """Should return False for non-existent sound."""
        result = soundboard.play_sound("nonexistent")

        assert result is False
        mock_audio_manager.play_audio.assert_not_called()

    def test_play_sound_blocking(
        self,
        soundboard: Soundboard,
        temp_sounds_dir: Path,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Should pass blocking parameter to audio manager."""
        soundboard.play_sound("sound1", blocking=True)

        expected_path = temp_sounds_dir / "sound1.wav"
        mock_audio_manager.play_audio.assert_called_with(
            expected_path,
            blocking=True,
            sound_volume=1.0,
        )

    def test_stop_sound(self, soundboard: Soundboard, mock_audio_manager: MagicMock) -> None:
        """Should stop audio through audio manager."""
        soundboard.stop_sound()
        mock_audio_manager.stop_audio.assert_called_once()


class TestSoundboardListing:
    """Tests for sound listing functionality."""

    def test_list_sounds_shows_all(self, soundboard: Soundboard, console: Console) -> None:
        """Should display all sounds in table."""
        soundboard.list_sounds()

        output = console.export_text()
        assert "sound1" in output
        assert "sound2" in output
        assert "sound3" in output

    def test_list_sounds_empty(self, console: Console, temp_dir: Path, mock_audio_manager: MagicMock) -> None:
        """Should show message when no sounds available."""
        empty_dir = make_sound_dir(temp_dir, "empty")

        sb = Soundboard(mock_audio_manager, empty_dir, console)
        sb.list_sounds()

        assert "No sounds available" in console.export_text()

    def test_list_hotkeys_shows_bindings(self, soundboard: Soundboard, console: Console) -> None:
        """Should display all hotkey bindings."""
        soundboard.setup_default_hotkeys()
        soundboard.list_hotkeys()

        output = console.export_text()
        assert "<F1>" in output.upper()
        assert "sound1" in output

    def test_list_hotkeys_empty(self, soundboard: Soundboard, console: Console) -> None:
        """Should show message when no hotkeys configured."""
        soundboard.list_hotkeys()
        assert "No hotkeys configured" in console.export_text()


class TestSoundboardListener:
    """Tests for hotkey listener functionality."""

    def test_start_listening_without_hotkeys(self, soundboard: Soundboard, console: Console) -> None:
        """Should warn when starting listener without hotkeys."""
        soundboard.start_listening()
        assert "No hotkeys configured" in console.export_text()

    def test_start_listening_creates_listener(self, soundboard: Soundboard, mock_pynput: MagicMock) -> None:
        """Should create GlobalHotKeys listener when starting."""
        soundboard.setup_default_hotkeys()
        soundboard.start_listening()
        mock_pynput.GlobalHotKeys.assert_called_once()

    def test_stop_listening_stops_listener(self, soundboard: Soundboard, mock_pynput: MagicMock) -> None:
        """Should stop listener when stop_listening is called."""
        soundboard.setup_default_hotkeys()
        soundboard.start_listening()
        soundboard.stop_listening()

        mock_pynput.GlobalHotKeys.return_value.stop.assert_called_once()
        assert soundboard.listener is None

    def test_hotkey_handler_invokes_on_hotkey_play_only_on_success(
        self,
        console: Console,
        temp_sounds_dir: Path,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Should invoke on_hotkey_play with sound and hotkey only when play_audio succeeds."""
        callback = MagicMock()
        sb = Soundboard(
            mock_audio_manager,
            temp_sounds_dir,
            console,
            on_hotkey_play=callback,
        )
        handler = sb._create_hotkey_handler("sound1", "<f1>")

        mock_audio_manager.play_audio.return_value = True
        handler()
        callback.assert_called_once_with("sound1", "<f1>")

        callback.reset_mock()
        mock_audio_manager.play_audio.return_value = False
        handler()
        callback.assert_not_called()

    def test_hotkey_handler_defers_metadata_writes_when_enabled(
        self,
        console: Console,
        temp_sounds_dir: Path,
        temp_dir: Path,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Should call metadata.record_play(..., save=False) without writing to disk when deferred."""
        metadata_file = temp_dir / ".muc" / "metadata.json"
        metadata_manager = MetadataManager(metadata_file=metadata_file)
        sb = Soundboard(
            mock_audio_manager,
            temp_sounds_dir,
            console,
            metadata_manager=metadata_manager,
            defer_metadata_writes=True,
        )
        handler = sb._create_hotkey_handler("sound1", "<f1>")

        with (
            patch.object(metadata_manager, "record_play", wraps=metadata_manager.record_play) as mock_record,
            patch("muc.metadata.atomic_write_json") as mock_write,
        ):
            handler()

        mock_record.assert_called_once_with("sound1", save=False)
        mock_write.assert_not_called()
        assert not metadata_file.exists()
        assert metadata_manager.get_metadata("sound1").play_count == 1

    def test_start_listening_merges_extra_hotkeys_with_bound_hotkeys(
        self,
        soundboard: Soundboard,
        mock_pynput: MagicMock,
    ) -> None:
        """Should merge extra_hotkeys with soundboard hotkeys in GlobalHotKeys."""
        soundboard.setup_default_hotkeys()
        quit_cb = MagicMock()

        soundboard.start_listening(extra_hotkeys={"<ctrl>+<shift>+q": quit_cb})

        mock_pynput.GlobalHotKeys.assert_called_once()
        handlers = mock_pynput.GlobalHotKeys.call_args.args[0]
        assert "<f1>" in handlers
        assert handlers["<ctrl>+<shift>+q"] is quit_cb
        mock_pynput.GlobalHotKeys.return_value.start.assert_called_once()

    def test_start_listening_with_only_extra_hotkeys(
        self,
        soundboard: Soundboard,
        mock_pynput: MagicMock,
    ) -> None:
        """Should start listener when only extra_hotkeys are provided."""
        quit_cb = MagicMock()

        soundboard.start_listening(extra_hotkeys={"<ctrl>+<shift>+q": quit_cb})

        mock_pynput.GlobalHotKeys.assert_called_once()
        handlers = mock_pynput.GlobalHotKeys.call_args.args[0]
        assert list(handlers.keys()) == ["<ctrl>+<shift>+q"]
        assert handlers["<ctrl>+<shift>+q"] is quit_cb
        mock_pynput.GlobalHotKeys.return_value.start.assert_called_once()

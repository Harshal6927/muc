# Copyright (c) 2025. All rights reserved.
"""Integration tests for CLI commands."""

import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from click.testing import CliRunner
from rich.console import Console

from muc import __version__
from muc.cli import cli
from muc.context import AppContext
from muc.exceptions import DeviceNotFoundError, ErrorCode
from muc.metadata import MetadataManager
from muc.profile_manager import Profile
from muc.validators import AudioFileInfo


@pytest.fixture
def cli_runner() -> CliRunner:
    """Create a Click CLI test runner.

    Returns:
        CliRunner: A Click testing utility for invoking CLI commands.

    """
    return CliRunner()


@pytest.fixture
def mock_profile_manager(temp_sounds_dir: Path) -> MagicMock:
    """Create a mock ProfileManager object.

    Returns:
        MagicMock: A mock ProfileManager object.

    """
    mock = MagicMock()
    profile = Profile(
        name="default",
        settings={
            "output_device_id": None,
            "volume": 1.0,
            "sounds_dir": str(temp_sounds_dir),
            "sounds_dirs": [str(temp_sounds_dir)],
            "hotkeys": {},
            "hotkey_mode": "merged",
        },
    )
    mock.get_active_profile.return_value = profile
    mock.active_profile_name = "default"
    return mock


@pytest.fixture(autouse=True)
def use_mock_audio_validation(mock_audio_validation: MagicMock) -> MagicMock:
    """Use mock audio validation for all CLI tests.

    Returns:
        MagicMock: The mock audio validation object.

    """
    return mock_audio_validation


class TestCLIDevices:
    """Tests for 'muc devices' command."""

    def test_devices_command_output(self, cli_runner: CliRunner, mock_sounddevice: MagicMock) -> None:
        """Should display device table."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            result = cli_runner.invoke(cli, ["devices"])

        assert result.exit_code == 0
        assert "Speakers" in result.output
        assert "CABLE Input" in result.output

    def test_devices_shows_ids(self, cli_runner: CliRunner, mock_sounddevice: MagicMock) -> None:
        """Should show device IDs in output."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            result = cli_runner.invoke(cli, ["devices"])

        assert result.exit_code == 0
        # Device IDs should be present
        assert "0" in result.output


class TestCLIVolume:
    """Tests for 'muc volume' command."""

    def test_volume_display(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should display current volume."""
        # Update profile to have specific volume
        mock_profile_manager.get_active_profile.return_value.volume = 0.75

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            result = cli_runner.invoke(cli, ["volume"])

        assert result.exit_code == 0
        assert "75%" in result.output

    def test_volume_set(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should set volume level."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            result = cli_runner.invoke(cli, ["volume", "0.5"])

        assert result.exit_code == 0
        mock_profile_manager.save_profile.assert_called_once()

    def test_volume_invalid_range(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should reject volume outside valid range."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            result = cli_runner.invoke(cli, ["volume", "1.5"])

        # Click should reject values outside FloatRange(0.0, 1.0)
        assert result.exit_code != 0


class TestCLISounds:
    """Tests for 'muc sounds' command."""

    def test_sounds_lists_files(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should list available sounds."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            result = cli_runner.invoke(cli, ["sounds"])

        assert result.exit_code == 0
        assert "sound1" in result.output

    def test_sounds_empty_directory(
        self,
        cli_runner: CliRunner,
        temp_dir: Path,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should show error for empty sounds directory."""
        empty_dir = temp_dir / "empty_sounds"
        empty_dir.mkdir()

        mock_pm = MagicMock()
        profile = Profile(
            name="default",
            settings={
                "output_device_id": None,
                "volume": 1.0,
                "sounds_dir": str(empty_dir),
                "sounds_dirs": [str(empty_dir)],
            },
        )
        mock_pm.get_active_profile.return_value = profile

        with (
            patch("muc.context.ProfileManager", return_value=mock_pm),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            result = cli_runner.invoke(cli, ["sounds"])

        assert result.exit_code == 1
        assert "No sounds found" in result.output


class TestCLIHotkeys:
    """Tests for 'muc hotkeys' command."""

    def test_hotkeys_displays_bindings(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should display hotkey bindings."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            result = cli_runner.invoke(cli, ["hotkeys"])

        assert result.exit_code == 0
        # Should show F1-F4 for the 4 sounds
        assert "F1" in result.output.upper()


class TestCLIPlay:
    """Tests for 'muc play' command."""

    def test_play_with_sound_name(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
    ) -> None:
        """Should play specified sound."""
        mock_profile_manager.get_active_profile.return_value.output_device_id = 0

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.audio_manager.sf", mock_soundfile),
        ):
            result = cli_runner.invoke(cli, ["play", "sound1"])

        assert result.exit_code == 0

    def test_play_without_output_device(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should warn when no output device is set."""
        mock_profile_manager.get_active_profile.return_value.output_device_id = None

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            result = cli_runner.invoke(cli, ["play", "sound1"])

        # Should show error about no output device
        assert "No output device" in result.output or result.exit_code == 1

    def test_play_nonexistent_sound(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should handle non-existent sound gracefully."""
        mock_profile_manager.get_active_profile.return_value.output_device_id = 0

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            result = cli_runner.invoke(cli, ["play", "nonexistent"])

        assert "not found" in result.output.lower()


class TestCLIStop:
    """Tests for 'muc stop' command."""

    def test_stop_command(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should stop currently playing sound."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            result = cli_runner.invoke(cli, ["stop"])

        assert result.exit_code == 0
        assert "Stopped" in result.output


class TestCLISetup:
    """Tests for 'muc setup' command."""

    def test_setup_finds_virtual_cable(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should find and suggest virtual cable during setup."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            # Answer 'yes' to use detected device
            result = cli_runner.invoke(cli, ["setup"], input="y\n")

        assert result.exit_code == 0
        assert "virtual audio device" in result.output.lower() or "CABLE" in result.output


class TestCLIAuto:
    """Tests for 'muc auto' command."""

    def test_auto_no_sounds(self, cli_runner: CliRunner, temp_dir: Path, mock_sounddevice: MagicMock) -> None:
        """Should show error when no sounds available."""
        empty_dir = temp_dir / "empty"
        empty_dir.mkdir()

        mock_pm = MagicMock()
        profile = Profile(
            name="default",
            settings={
                "output_device_id": 0,
                "volume": 1.0,
                "sounds_dir": str(empty_dir),
                "sounds_dirs": [str(empty_dir)],
            },
        )
        mock_pm.get_active_profile.return_value = profile

        with (
            patch("muc.context.ProfileManager", return_value=mock_pm),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            result = cli_runner.invoke(cli, ["auto"])

        assert result.exit_code == 1
        assert "No sounds found" in result.output


class TestCLIMainCommand:
    """Tests for main 'muc' command."""

    def test_cli_without_command(self, cli_runner: CliRunner) -> None:
        """Should show welcome panel when run without command."""
        result = cli_runner.invoke(cli)

        assert result.exit_code == 0
        assert "MUC Soundboard" in result.output

    def test_cli_help(self, cli_runner: CliRunner) -> None:
        """Should show help information."""
        result = cli_runner.invoke(cli, ["--help"])

        assert result.exit_code == 0
        assert "setup" in result.output
        assert "devices" in result.output
        assert "sounds" in result.output

    def test_cli_version(self, cli_runner: CliRunner) -> None:
        """Should show version information."""
        result = cli_runner.invoke(cli, ["--version"])

        assert result.exit_code == 0
        assert __version__ in result.output


class TestCLIProfiles:
    """Tests for 'muc profile' commands."""

    def test_profile_lifecycle(self, cli_runner: CliRunner) -> None:
        """Should list, create, switch, show, and delete profiles."""
        list_result = cli_runner.invoke(cli, ["profile", "list"])
        assert list_result.exit_code == 0
        assert "default" in list_result.output

        create_result = cli_runner.invoke(cli, ["profile", "create", "gaming", "--display", "Gaming"], input="n\n")
        assert create_result.exit_code == 0
        assert "Gaming" in create_result.output

        switch_result = cli_runner.invoke(cli, ["profile", "switch", "gaming"])
        assert switch_result.exit_code == 0

        show_result = cli_runner.invoke(cli, ["profile", "show"])
        assert show_result.exit_code == 0
        assert "gaming" in show_result.output

        delete_result = cli_runner.invoke(cli, ["profile", "delete", "gaming", "--force"])
        assert delete_result.exit_code == 0

    def test_profile_set_default_and_missing_errors(self, cli_runner: CliRunner) -> None:
        """Should set default profile and fail cleanly on missing profile."""
        cli_runner.invoke(cli, ["profile", "create", "stream"], input="n\n")
        set_default = cli_runner.invoke(cli, ["profile", "set-default", "stream"])
        assert set_default.exit_code == 0
        assert "stream" in set_default.output

        missing_switch = cli_runner.invoke(cli, ["profile", "switch", "nonexistent"])
        assert missing_switch.exit_code == 1
        assert "not found" in missing_switch.output.lower()


class TestCLIConfig:
    """Tests for 'muc config' export and import commands."""

    def test_config_export_and_import_json(self, cli_runner: CliRunner, tmp_path: Path) -> None:
        """Should export a profile to JSON and import it under a new name."""
        export_file = tmp_path / "exported.json"

        export_res = cli_runner.invoke(cli, ["config", "export", str(export_file)])
        assert export_res.exit_code == 0
        assert export_file.exists()

        import_res = cli_runner.invoke(cli, ["config", "import", str(export_file), "--name", "imported"])
        assert import_res.exit_code == 0
        assert "imported" in import_res.output.lower()

        show_res = cli_runner.invoke(cli, ["profile", "show", "imported"])
        assert show_res.exit_code == 0

    def test_config_export_and_import_zip_all(self, cli_runner: CliRunner, tmp_path: Path) -> None:
        """Should export all profiles to ZIP and re-import with --overwrite."""
        archive = tmp_path / "backup.zip"

        export_res = cli_runner.invoke(cli, ["config", "export", str(archive), "--all"])
        assert export_res.exit_code == 0
        assert archive.exists()

        import_res = cli_runner.invoke(cli, ["config", "import", str(archive), "--overwrite"])
        assert import_res.exit_code == 0
        assert "Imported" in import_res.output


class TestCLIDirs:
    """Tests for 'muc dirs' commands."""

    def test_dirs_add_list_conflicts_and_remove(
        self,
        cli_runner: CliRunner,
        tmp_path: Path,
    ) -> None:
        """Should add/list/remove sound directories and detect name conflicts."""
        dir_a = tmp_path / "dir_a"
        dir_b = tmp_path / "dir_b"
        dir_a.mkdir()
        dir_b.mkdir()
        (dir_a / "clash.wav").touch()
        (dir_b / "clash.wav").touch()

        assert cli_runner.invoke(cli, ["dirs", "add", str(dir_a)]).exit_code == 0
        assert cli_runner.invoke(cli, ["dirs", "add", str(dir_b)]).exit_code == 0

        list_res = cli_runner.invoke(cli, ["dirs", "list"], obj=AppContext(console=Console(width=240)))
        assert list_res.exit_code == 0
        assert "dir_a" in list_res.output
        assert "dir_b" in list_res.output

        conflicts_res = cli_runner.invoke(cli, ["dirs", "conflicts"])
        assert conflicts_res.exit_code == 0
        assert "clash" in conflicts_res.output

        remove_res = cli_runner.invoke(cli, ["dirs", "remove", str(dir_a)])
        assert remove_res.exit_code == 0
        assert "Removed" in remove_res.output


class TestCLIQueueAndPlaylist:
    """Tests for 'muc queue' and 'muc playlist' commands."""

    def test_queue_and_playlist_workflow(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should manage queue operations and saved playlists end-to-end."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            add_res = cli_runner.invoke(cli, ["queue", "add", "sound1", "sound2", "sound3", "missing"])
            assert add_res.exit_code == 0
            assert "Added 3 sound(s)" in add_res.output
            assert "not found" in add_res.output

            show_res = cli_runner.invoke(cli, ["queue", "show"])
            assert show_res.exit_code == 0
            assert "sound1" in show_res.output

            save_res = cli_runner.invoke(cli, ["playlist", "save", "gaming"])
            assert save_res.exit_code == 0
            assert "Saved playlist 'gaming'" in save_res.output

            plist_res = cli_runner.invoke(cli, ["playlist", "list"])
            assert plist_res.exit_code == 0
            assert "gaming" in plist_res.output

            pshow_res = cli_runner.invoke(cli, ["playlist", "show", "gaming"])
            assert pshow_res.exit_code == 0
            assert "sound1" in pshow_res.output

            rename_res = cli_runner.invoke(cli, ["playlist", "rename", "gaming", "chill"])
            assert rename_res.exit_code == 0
            assert "Renamed playlist 'gaming' to 'chill'" in rename_res.output

            shuffle_res = cli_runner.invoke(cli, ["queue", "shuffle"])
            assert shuffle_res.exit_code == 0
            assert "shuffled" in shuffle_res.output.lower()

            skip_res = cli_runner.invoke(cli, ["queue", "skip"])
            assert skip_res.exit_code == 0
            assert "Skipped:" in skip_res.output

            remove_res = cli_runner.invoke(cli, ["queue", "remove", "sound2"])
            assert remove_res.exit_code == 0

            clear_res = cli_runner.invoke(cli, ["queue", "clear"])
            assert clear_res.exit_code == 0
            assert "Cleared" in clear_res.output

            load_res = cli_runner.invoke(cli, ["playlist", "load", "chill"])
            assert load_res.exit_code == 0
            assert "Loaded playlist 'chill'" in load_res.output

            del_res = cli_runner.invoke(cli, ["playlist", "delete", "chill"])
            assert del_res.exit_code == 0
            assert "Deleted playlist 'chill'" in del_res.output


class TestCLIMetadataAndLibrary:
    """Tests for tag, favorite, sound-volume, search, info, and validate commands."""

    def test_tag_untag_and_tags_cleanup(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should tag/untag sounds, list tag counts, and clean up unused tags."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            tag_res = cli_runner.invoke(cli, ["tag", "sound1", "meme", "loud"])
            assert tag_res.exit_code == 0
            assert "meme" in tag_res.output

            tags_res = cli_runner.invoke(cli, ["tags"])
            assert tags_res.exit_code == 0
            assert "meme" in tags_res.output

            untag_res = cli_runner.invoke(cli, ["untag", "sound1", "loud"])
            assert untag_res.exit_code == 0
            assert "Removed tags" in untag_res.output

            cleanup_res = cli_runner.invoke(cli, ["tags", "--cleanup"])
            assert cleanup_res.exit_code == 0
            assert "Removed 1 unused tag(s)" in cleanup_res.output

    def test_favorite_favorites_and_sound_volume(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should toggle favorites, list favorites, and set/get per-sound volume."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            fav_res = cli_runner.invoke(cli, ["favorite", "sound1", "--on"])
            assert fav_res.exit_code == 0
            assert "Favorite" in fav_res.output

            favs_res = cli_runner.invoke(cli, ["favorites"])
            assert favs_res.exit_code == 0
            assert "sound1" in favs_res.output

            set_vol = cli_runner.invoke(cli, ["sound-volume", "sound1", "0.5"])
            assert set_vol.exit_code == 0
            assert "50%" in set_vol.output

            get_vol = cli_runner.invoke(cli, ["sound-volume", "sound1"])
            assert get_vol.exit_code == 0
            assert "50%" in get_vol.output

    def test_search_command(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        mock_device_validation: MagicMock,
    ) -> None:
        """Should search sounds and optionally play matched result."""
        mock_profile_manager.get_active_profile.return_value.output_device_id = 0

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.audio_manager.sf", mock_soundfile),
        ):
            res = cli_runner.invoke(cli, ["search", "sound1"], input="y\n1\n")

        assert res.exit_code == 0
        assert "sound1" in res.output
        mock_sounddevice.play.assert_called_once()

    def test_info_preview_passes_max_duration(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should display sound info and preview with max_duration=3.0."""
        mock_profile_manager.get_active_profile.return_value.output_device_id = 0
        info_obj = AudioFileInfo(
            path=temp_sounds_dir / "sound1.wav",
            duration=5.0,
            sample_rate=44100,
            channels=2,
            format="WAV",
            is_valid=True,
        )

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.audio_manager.sf", mock_soundfile),
            patch("muc.validators.validate_audio_file", return_value=info_obj),
            patch("muc.soundboard.Soundboard.play_sound", return_value=True) as mock_play_sound,
        ):
            res = cli_runner.invoke(cli, ["info", "sound1", "--preview"])

        assert res.exit_code == 0
        assert "sound1" in res.output
        assert "WAV" in res.output
        mock_play_sound.assert_called_once_with("sound1", blocking=True, max_duration=3.0)

    def test_validate_clean_library_exits_zero(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should exit 0 when all sounds in library are valid."""

        def valid_info(file_path: Path) -> AudioFileInfo:
            return AudioFileInfo(
                path=file_path,
                duration=2.0,
                sample_rate=44100,
                channels=2,
                format="WAV",
                is_valid=True,
            )

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.validators.validate_audio_file_safe", side_effect=valid_info),
        ):
            res = cli_runner.invoke(cli, ["validate"])

        assert res.exit_code == 0
        assert "No invalid audio files found" in res.output

    def test_validate_invalid_file_exits_one(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should exit 1 and report invalid files when validation fails."""

        def validate_with_error(file_path: Path) -> AudioFileInfo:
            if file_path.stem == "sound2":
                return AudioFileInfo(
                    path=file_path,
                    duration=0.0,
                    sample_rate=0,
                    channels=0,
                    format="unknown",
                    is_valid=False,
                    error="Corrupted header",
                )
            return AudioFileInfo(
                path=file_path,
                duration=1.0,
                sample_rate=44100,
                channels=2,
                format="WAV",
                is_valid=True,
            )

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.soundboard.validate_audio_file_safe", side_effect=validate_with_error),
            patch("muc.validators.validate_audio_file_safe", side_effect=validate_with_error),
        ):
            res = cli_runner.invoke(cli, ["validate"])

        assert res.exit_code == 1
        assert "Invalid Audio Files" in res.output
        assert "Corrupted header" in res.output


class TestCLITools:
    """Tests for trim, normalize, and download commands."""

    def test_trim_command(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should trim a sound file using AudioTrimmer."""
        mock_trimmer = MagicMock()
        mock_trimmer.parse_time_to_seconds.side_effect = [0.0, 2.0]
        mock_trimmer.get_duration.return_value = 5.0
        mock_trimmer.format_seconds.side_effect = lambda s: f"0:{int(s):02d}"
        mock_trimmer.trim.return_value = temp_sounds_dir / "clip.wav"

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.audio_tools.AudioTrimmer", return_value=mock_trimmer),
        ):
            res = cli_runner.invoke(
                cli,
                ["trim", "sound1", "--start", "0:00", "--end", "0:02", "--output", "clip"],
                input="y\nn\n",
            )

        assert res.exit_code == 0
        assert "clip.wav" in res.output
        mock_trimmer.trim.assert_called_once()

    def test_normalize_analyze_and_process(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should analyze and normalize sounds using AudioNormalizer."""
        mock_normalizer = MagicMock()
        mock_normalizer.analyze.return_value = {"peak_db": -2.5, "rms_db": -14.0, "duration": 1.5}
        mock_normalizer.normalize_batch.return_value = [temp_sounds_dir / "sound1_normalized.wav"]

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.audio_tools.AudioNormalizer", return_value=mock_normalizer),
        ):
            analyze_res = cli_runner.invoke(cli, ["normalize", "sound1", "--analyze"])
            norm_res = cli_runner.invoke(cli, ["normalize", "sound1", "--target", "-3.0"])

        assert analyze_res.exit_code == 0
        assert "Audio Level Analysis" in analyze_res.output
        assert norm_res.exit_code == 0
        assert "Normalized 1 file(s)" in norm_res.output

    def test_download_command(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should download audio using YouTubeDownloader."""
        mock_dl = MagicMock()
        mock_dl.validate_url.return_value = "dQw4w9WgXcQ"
        mock_dl.get_video_info.return_value = {"title": "Test Track", "duration": 12, "uploader": "Tester"}
        mock_dl.download.return_value = temp_sounds_dir / "downloaded.wav"

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.downloader.check_yt_dlp_available", return_value=True),
            patch("muc.downloader.check_ffmpeg_available", return_value=True),
            patch("muc.downloader.YouTubeDownloader", return_value=mock_dl),
        ):
            res = cli_runner.invoke(
                cli,
                ["download", "https://youtu.be/dQw4w9WgXcQ", "--name", "downloaded"],
                input="n\n",
            )

        assert res.exit_code == 0
        assert "downloaded.wav" in res.output
        mock_dl.download.assert_called_once()


class TestCLICache:
    """Tests for 'muc cache' commands."""

    def test_cache_lightweight_commands_skip_soundboard_scan(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """cache stats/enable/disable/size/clear should not instantiate Soundboard."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.soundboard.Soundboard", side_effect=AssertionError("Soundboard should not be scanned")),
        ):
            stats_res = cli_runner.invoke(cli, ["cache", "stats"])
            enable_res = cli_runner.invoke(cli, ["cache", "enable"])
            disable_res = cli_runner.invoke(cli, ["cache", "disable"])
            size_res = cli_runner.invoke(cli, ["cache", "size", "200"])
            clear_res = cli_runner.invoke(cli, ["cache", "clear"])

        assert stats_res.exit_code == 0
        assert "Audio Cache Statistics" in stats_res.output
        assert enable_res.exit_code == 0
        assert "enabled" in enable_res.output.lower()
        assert disable_res.exit_code == 0
        assert "disabled" in disable_res.output.lower()
        assert size_res.exit_code == 0
        assert "200 MB" in size_res.output
        assert clear_res.exit_code == 0

    def test_cache_preload_all(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should preload all sounds into cache."""
        mock_profile_manager.get_active_profile.return_value.cache_enabled = True
        audio_data = np.zeros((1000, 2), dtype=np.float32)

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.cache.sf.read", return_value=(audio_data, 44100)),
        ):
            res = cli_runner.invoke(cli, ["cache", "preload", "--all"])

        assert res.exit_code == 0
        assert "Preloaded 4 sounds" in res.output


class TestCLIErrorHandlingAndStartup:
    """Tests for MUCRichGroup MUCError handling and lazy startup imports."""

    def test_muc_error_rendered_with_code_and_exit_one(
        self,
        cli_runner: CliRunner,
        mock_sounddevice: MagicMock,
    ) -> None:
        """MUCRichGroup should catch MUCError, print formatted details + error code, and exit 1."""
        err = DeviceNotFoundError(
            "Device 99 not found",
            suggestion="Run 'muc devices' to inspect IDs",
        )
        with (
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.audio_manager.AudioManager.print_devices", side_effect=err),
        ):
            res = cli_runner.invoke(cli, ["devices"])

        assert res.exit_code == 1
        assert "Device 99 not found" in res.output
        assert "Run 'muc devices' to inspect IDs" in res.output
        assert f"E{ErrorCode.DEVICE_NOT_FOUND}" in res.output

    def test_cli_lazy_import_avoids_heavy_modules(self) -> None:
        """Importing muc.cli should not eagerly load sounddevice, pynput, or numpy."""
        script = (
            "import sys, muc.cli; "
            "loaded = [m for m in ('sounddevice', 'pynput', 'numpy') if m in sys.modules]; "
            "assert not loaded, loaded"
        )
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Unexpected eager imports: {proc.stderr}"


class TestCLIListen:
    """Tests for 'muc listen' command."""

    def test_listen_preloads_hotkeys_and_exits_on_default_quit_key(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should preload hotkey sounds, avoid second Listener, and exit cleanly on quit key."""
        mock_profile_manager.get_active_profile.return_value.cache_enabled = True
        audio_data = np.zeros((1000, 2), dtype=np.float32)
        captured_handlers: dict[str, Any] = {}
        mock_listener = MagicMock()

        def global_hotkeys_factory(handlers: dict[str, Any]) -> MagicMock:
            captured_handlers.update(handlers)
            return mock_listener

        mock_listener.start.side_effect = lambda: captured_handlers["<ctrl>+<shift>+q"]()
        mock_kb = MagicMock()
        mock_kb.GlobalHotKeys.side_effect = global_hotkeys_factory
        orig_flush = MetadataManager.flush

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.cache.sf.read", return_value=(audio_data, 44100)),
            patch("muc.soundboard.keyboard", mock_kb),
            patch("muc.status_display.StatusDisplay") as mock_status_cls,
            patch.object(MetadataManager, "flush", autospec=True, side_effect=orig_flush) as mock_flush,
        ):
            res = cli_runner.invoke(cli, ["listen"])

        assert res.exit_code == 0
        assert "<ctrl>+<shift>+q" in captured_handlers
        mock_kb.Listener.assert_not_called()
        mock_listener.start.assert_called_once()
        mock_listener.stop.assert_called_once()
        mock_status_cls.return_value.start.assert_called_once()
        mock_status_cls.return_value.stop.assert_called_once()
        mock_flush.assert_called()
        assert "Preloaded 4 hotkey sound(s) into cache." in res.output
        assert "Stopped listening." in res.output

    def test_listen_custom_quit_key_registers_and_exits_cleanly(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should normalize and register custom --quit-key and exit cleanly when triggered."""
        mock_profile_manager.get_active_profile.return_value.cache_enabled = False
        captured_handlers: dict[str, Any] = {}
        mock_listener = MagicMock()

        def global_hotkeys_factory(handlers: dict[str, Any]) -> MagicMock:
            captured_handlers.update(handlers)
            return mock_listener

        mock_listener.start.side_effect = lambda: captured_handlers["<f12>"]()
        mock_kb = MagicMock()
        mock_kb.GlobalHotKeys.side_effect = global_hotkeys_factory
        orig_flush = MetadataManager.flush

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.soundboard.keyboard", mock_kb),
            patch("muc.status_display.StatusDisplay") as mock_status_cls,
            patch.object(MetadataManager, "flush", autospec=True, side_effect=orig_flush) as mock_flush,
        ):
            res = cli_runner.invoke(cli, ["listen", "--quit-key", "f12"])

        assert res.exit_code == 0
        assert "<f12>" in captured_handlers
        assert "<ctrl>+<shift>+q" not in captured_handlers
        mock_kb.Listener.assert_not_called()
        mock_listener.stop.assert_called_once()
        mock_status_cls.return_value.stop.assert_called_once()
        mock_status_cls.assert_called_once()
        assert mock_status_cls.call_args.kwargs["quit_hint"] == "f12 or Ctrl+C"
        mock_flush.assert_called()

    def test_listen_invalid_quit_key_exits_nonzero(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should exit non-zero with a clear error message for an invalid --quit-key."""
        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
        ):
            res = cli_runner.invoke(cli, ["listen", "--quit-key", "badkey"])

        assert res.exit_code == 1
        assert "Invalid quit hotkey format" in res.output

    def test_listen_keyboard_interrupt_exits_cleanly_and_flushes(
        self,
        cli_runner: CliRunner,
        mock_profile_manager: MagicMock,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should stop listener/display and flush metadata on KeyboardInterrupt."""
        mock_profile_manager.get_active_profile.return_value.cache_enabled = False
        mock_listener = MagicMock()
        mock_kb = MagicMock()
        mock_kb.GlobalHotKeys.return_value = mock_listener
        orig_flush = MetadataManager.flush

        mock_stop_event = MagicMock()
        mock_stop_event.wait.side_effect = KeyboardInterrupt
        mock_threading = MagicMock()
        mock_threading.Event.return_value = mock_stop_event

        with (
            patch("muc.context.ProfileManager", return_value=mock_profile_manager),
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.soundboard.keyboard", mock_kb),
            patch("muc.status_display.StatusDisplay") as mock_status_cls,
            patch("muc.commands.playback.threading", mock_threading),
            patch.object(MetadataManager, "flush", autospec=True, side_effect=orig_flush) as mock_flush,
        ):
            res = cli_runner.invoke(cli, ["listen"])

        assert res.exit_code == 0, res.output
        mock_kb.Listener.assert_not_called()
        mock_listener.stop.assert_called_once()
        mock_status_cls.return_value.stop.assert_called_once()
        mock_flush.assert_called()
        assert "Stopped listening." in res.output

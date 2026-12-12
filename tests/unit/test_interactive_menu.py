# Copyright (c) 2025. All rights reserved.
"""Tests for the interactive_menu module."""

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from muc.interactive_menu import InteractiveMenu
from muc.search import SearchResult


class TestInteractiveMenu:
    """Tests for InteractiveMenu class."""

    @pytest.fixture
    def mock_console(self) -> MagicMock:
        """Create a mock console.

        Returns:
            Mocked Console instance.

        """
        return MagicMock(spec=Console)

    @pytest.fixture
    def mock_soundboard(self) -> MagicMock:
        """Create a mock soundboard.

        Returns:
            Mocked Soundboard instance.

        """
        soundboard = MagicMock()
        soundboard.sounds = {
            "airhorn": Path("/path/to/airhorn.mp3"),
            "rickroll": Path("/path/to/rickroll.mp3"),
        }
        soundboard.hotkeys = {"<f1>": "airhorn", "<f2>": "rickroll"}
        return soundboard

    @pytest.fixture
    def mock_audio_manager(self) -> MagicMock:
        """Create a mock audio manager.

        Returns:
            Mocked AudioManager instance.

        """
        manager = MagicMock()
        manager.volume = 0.75
        manager.output_device_id = 1
        manager.is_playing.return_value = False
        return manager

    @pytest.fixture
    def menu(
        self,
        mock_console: MagicMock,
        mock_soundboard: MagicMock,
        mock_audio_manager: MagicMock,
    ) -> InteractiveMenu:
        """Create an InteractiveMenu instance for testing.

        Args:
            mock_console: Mocked console.
            mock_soundboard: Mocked soundboard.
            mock_audio_manager: Mocked audio manager.

        Returns:
            InteractiveMenu instance.

        """
        return InteractiveMenu(mock_console, mock_soundboard, mock_audio_manager)

    def test_initialization(
        self,
        menu: InteractiveMenu,
        mock_console: MagicMock,
    ) -> None:
        """Test InteractiveMenu initializes correctly."""
        assert menu.console is mock_console
        assert menu.last_played is None
        assert menu.last_played_time is None

    def test_build_header_returns_panel(self, menu: InteractiveMenu) -> None:
        """Test that _build_header returns a Panel."""
        mock_sd = MagicMock()
        mock_sd.PortAudioError = OSError
        mock_sd.query_devices.return_value = {"name": "CABLE Input (VB-Audio Virtual Cable)"}
        with patch("muc.interactive_menu.sd", mock_sd):
            panel = menu._build_header()
            assert isinstance(panel, Panel)
            mock_sd.query_devices.assert_called_once_with(1)

    def test_build_header_without_device(
        self,
        menu: InteractiveMenu,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Test _build_header when no output device is configured."""
        mock_audio_manager.output_device_id = None
        panel = menu._build_header()
        assert isinstance(panel, Panel)

    def test_build_header_lazy_imports_sd_and_handles_error(self, menu: InteractiveMenu) -> None:
        """Test _build_header lazy-imports sounddevice and handles query errors."""
        mock_sd = MagicMock()
        mock_sd.PortAudioError = OSError
        mock_sd.query_devices.side_effect = OSError("Device unavailable")
        with (
            patch("muc.interactive_menu.sd", None),
            patch.dict("sys.modules", {"sounddevice": mock_sd}),
        ):
            panel = menu._build_header()
            assert isinstance(panel, Panel)
            mock_sd.query_devices.assert_called_once_with(1)

    def test_build_menu_returns_table(self, menu: InteractiveMenu) -> None:
        """Test that _build_menu returns a Table."""
        table = menu._build_menu()
        assert isinstance(table, Table)

    def test_build_footer_no_last_played(self, menu: InteractiveMenu) -> None:
        """Test footer when no sound has been played."""
        footer = menu._build_footer()
        assert "Status: Ready" in footer

    def test_build_footer_with_last_played(self, menu: InteractiveMenu) -> None:
        """Test footer when a sound has been played."""
        menu.last_played = "airhorn"
        menu.last_played_time = datetime.now(tz=UTC)
        footer = menu._build_footer()
        assert "airhorn" in footer

    def test_build_footer_when_playing(
        self,
        menu: InteractiveMenu,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Test footer when audio is playing."""
        mock_audio_manager.is_playing.return_value = True
        footer = menu._build_footer()
        assert "Playing" in footer

    def test_display_clears_and_returns_normalized_choice(
        self,
        menu: InteractiveMenu,
        mock_console: MagicMock,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Test display clears console, renders UI, and returns stripped lowercase choice."""
        mock_audio_manager.output_device_id = None
        with patch("muc.interactive_menu.click.prompt", return_value="  S  "):
            choice = menu.display()

        assert choice == "s"
        mock_console.clear.assert_called_once()
        assert mock_console.print.call_count >= 4

    def test_run_handles_actions_invalid_and_exit(
        self,
        menu: InteractiveMenu,
        mock_console: MagicMock,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test run dispatches valid actions, warns on invalid choice, and exits on '0'."""
        with (
            patch.object(menu, "display", side_effect=["bad", "1", "0"]),
            patch("muc.interactive_menu.click.pause") as mock_pause,
        ):
            menu.run()

        mock_soundboard.list_sounds.assert_called_once()
        mock_pause.assert_called_once_with("Press any key to continue...")
        printed = [str(call.args[0]) for call in mock_console.print.call_args_list if call.args]
        assert any("Invalid choice" in msg for msg in printed)
        assert any("Goodbye" in msg for msg in printed)

    def test_do_play_updates_last_played(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test that playing a sound updates last_played."""
        menu._do_play("airhorn")
        mock_soundboard.play_sound.assert_called_once_with("airhorn", blocking=True)
        assert menu.last_played == "airhorn"
        assert menu.last_played_time is not None

    def test_stop_sound(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
        mock_console: MagicMock,
    ) -> None:
        """Test stopping a sound."""
        menu._stop_sound()
        mock_soundboard.stop_sound.assert_called_once()
        mock_console.print.assert_called()

    def test_list_sounds(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test listing sounds."""
        menu._list_sounds()
        mock_soundboard.list_sounds.assert_called_once()

    def test_show_hotkeys(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test showing hotkeys."""
        menu._show_hotkeys()
        mock_soundboard.list_hotkeys.assert_called_once()

    def test_list_devices(
        self,
        menu: InteractiveMenu,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Test listing devices."""
        menu._list_devices()
        mock_audio_manager.print_devices.assert_called_once()

    def test_play_sound_exact_match(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test _play_sound plays immediately on exact match."""
        with patch("muc.interactive_menu.click.prompt", return_value="airhorn"):
            menu._play_sound()

        mock_soundboard.play_sound.assert_called_once_with("airhorn", blocking=True)

    def test_play_sound_fuzzy_single_match_confirmed(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test _play_sound confirms and plays when fuzzy search returns one match."""
        with (
            patch("muc.interactive_menu.click.prompt", return_value="horn"),
            patch("muc.interactive_menu.click.confirm", return_value=True),
        ):
            menu._play_sound()

        mock_soundboard.play_sound.assert_called_once_with("airhorn", blocking=True)

    def test_play_sound_fuzzy_single_match_declined(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test _play_sound skips playback when user declines single fuzzy match."""
        with (
            patch("muc.interactive_menu.click.prompt", return_value="horn"),
            patch("muc.interactive_menu.click.confirm", return_value=False),
        ):
            menu._play_sound()

        mock_soundboard.play_sound.assert_not_called()

    def test_play_sound_fuzzy_multiple_matches(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
        mock_console: MagicMock,
    ) -> None:
        """Test _play_sound lets user choose from multiple fuzzy matches."""
        matches = [
            SearchResult(name="airhorn", score=0.9, match_type="substring"),
            SearchResult(name="rickroll", score=0.6, match_type="fuzzy"),
        ]
        with (
            patch("muc.interactive_menu.search_sounds", return_value=matches),
            patch("muc.interactive_menu.click.prompt", side_effect=["r", 2]),
        ):
            menu._play_sound()

        mock_soundboard.play_sound.assert_called_once_with("rickroll", blocking=True)
        assert any(isinstance(call.args[0], Table) for call in mock_console.print.call_args_list if call.args)

    def test_play_sound_no_match(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
        mock_console: MagicMock,
    ) -> None:
        """Test _play_sound prints error when no sounds match."""
        with (
            patch("muc.interactive_menu.search_sounds", return_value=[]),
            patch("muc.interactive_menu.click.prompt", return_value="zzz"),
        ):
            menu._play_sound()

        mock_soundboard.play_sound.assert_not_called()
        printed = [str(call.args[0]) for call in mock_console.print.call_args_list if call.args]
        assert any("No sounds matching" in msg for msg in printed)

    def test_change_device_success_saves_profile(
        self,
        menu: InteractiveMenu,
        mock_audio_manager: MagicMock,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test _change_device updates and saves profile when device selection succeeds."""
        profile = MagicMock()
        mock_soundboard.hotkey_manager.profile_manager.get_active_profile.return_value = profile
        mock_audio_manager.set_output_device.return_value = True
        mock_audio_manager.get_device_identity.return_value = ("CABLE Input", "Windows WASAPI")

        with patch("muc.interactive_menu.click.prompt", return_value=2):
            menu._change_device()

        mock_audio_manager.print_devices.assert_called_once()
        mock_audio_manager.set_output_device.assert_called_once_with(2)
        assert profile.output_device_id == 2
        assert profile.output_device_name == "CABLE Input"
        assert profile.output_hostapi == "Windows WASAPI"
        mock_soundboard.hotkey_manager.profile_manager.save_profile.assert_called_once_with(profile)

    def test_change_device_failure_does_not_save(
        self,
        menu: InteractiveMenu,
        mock_audio_manager: MagicMock,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test _change_device does not save profile when set_output_device returns False."""
        mock_audio_manager.set_output_device.return_value = False

        with patch("muc.interactive_menu.click.prompt", return_value=99):
            menu._change_device()

        mock_soundboard.hotkey_manager.profile_manager.save_profile.assert_not_called()

    def test_adjust_volume_updates_and_saves_profile(
        self,
        menu: InteractiveMenu,
        mock_audio_manager: MagicMock,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test _adjust_volume converts percentage, sets audio volume, and saves profile."""
        profile = MagicMock()
        mock_soundboard.hotkey_manager.profile_manager.get_active_profile.return_value = profile

        def set_vol(val: float) -> None:
            mock_audio_manager.volume = val

        mock_audio_manager.set_volume.side_effect = set_vol

        with patch("muc.interactive_menu.click.prompt", return_value=60):
            menu._adjust_volume()

        mock_audio_manager.set_volume.assert_called_once_with(0.6)
        assert profile.volume == 0.6
        mock_soundboard.hotkey_manager.profile_manager.save_profile.assert_called_once_with(profile)

    def test_auto_play_runs_and_suppresses_keyboard_interrupt(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test _auto_play calls play_all_sounds and suppresses KeyboardInterrupt."""
        mock_soundboard.play_all_sounds.side_effect = KeyboardInterrupt
        menu._auto_play()
        mock_soundboard.play_all_sounds.assert_called_once()

    def test_start_listening_starts_and_stops_on_quit_hotkey(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test _start_listening defers metadata, registers quit hotkey, and flushes on stop."""
        deferred_at_start: list[bool] = []

        def start_side_effect(*, extra_hotkeys: dict[str, object] | None = None) -> None:
            deferred_at_start.append(mock_soundboard.defer_metadata_writes)
            assert extra_hotkeys is not None
            quit_cb = extra_hotkeys["<ctrl>+<shift>+q"]
            assert callable(quit_cb)
            quit_cb()

        mock_soundboard.start_listening.side_effect = start_side_effect

        menu._start_listening()

        assert deferred_at_start == [True]
        mock_soundboard.start_listening.assert_called_once()
        mock_soundboard.stop_listening.assert_called_once()
        mock_soundboard.metadata.flush.assert_called_once()
        assert mock_soundboard.defer_metadata_writes is False

    def test_start_listening_handles_keyboard_interrupt_and_flushes(
        self,
        menu: InteractiveMenu,
        mock_soundboard: MagicMock,
    ) -> None:
        """Test _start_listening stops cleanly and flushes metadata on KeyboardInterrupt."""
        mock_stop_event = MagicMock()
        mock_stop_event.wait.side_effect = KeyboardInterrupt
        mock_threading = MagicMock()
        mock_threading.Event.return_value = mock_stop_event

        with patch("muc.interactive_menu.threading", mock_threading):
            menu._start_listening()

        mock_soundboard.start_listening.assert_called_once()
        assert "extra_hotkeys" in mock_soundboard.start_listening.call_args.kwargs
        assert "<ctrl>+<shift>+q" in mock_soundboard.start_listening.call_args.kwargs["extra_hotkeys"]
        mock_soundboard.stop_listening.assert_called_once()
        mock_soundboard.metadata.flush.assert_called_once()
        assert mock_soundboard.defer_metadata_writes is False


class TestInteractiveMenuSearch:
    """Tests for search functionality in InteractiveMenu."""

    @pytest.fixture
    def menu_with_sounds(self) -> InteractiveMenu:
        """Create a menu with mock sounds.

        Returns:
            InteractiveMenu instance with mocked dependencies.

        """
        console = MagicMock()  # No spec to allow mock assertions
        soundboard = MagicMock()
        soundboard.sounds = {
            "airhorn": Path("/path/to/airhorn.mp3"),
            "rickroll": Path("/path/to/rickroll.mp3"),
            "explosion": Path("/path/to/explosion.mp3"),
        }
        audio_manager = MagicMock()
        audio_manager.volume = 0.75
        audio_manager.output_device_id = 1
        return InteractiveMenu(console, soundboard, audio_manager)

    @patch("muc.interactive_menu.click")
    @patch("muc.interactive_menu.search_sounds")
    def test_search_with_no_results(
        self,
        mock_search: MagicMock,
        mock_click: MagicMock,
        menu_with_sounds: InteractiveMenu,
    ) -> None:
        """Test search when no results found."""
        mock_click.prompt.return_value = "xyz"
        mock_search.return_value = []

        menu_with_sounds._search()

        mock_search.assert_called_once()
        menu_with_sounds.console.print.assert_called()  # pyright: ignore[reportAttributeAccessIssue]

    def test_search_single_result_highlights_and_plays_on_confirm(self) -> None:
        """Test _search highlights matched substring and plays single result when confirmed."""
        recording_console = Console(force_terminal=False, width=120, record=True)
        soundboard = MagicMock()
        soundboard.sounds = {
            "airhorn": Path("/path/to/airhorn.mp3"),
            "rickroll": Path("/path/to/rickroll.mp3"),
        }
        soundboard.metadata.get_metadata.return_value.tags = []
        audio_manager = MagicMock()
        menu = InteractiveMenu(recording_console, soundboard, audio_manager)

        with (
            patch("muc.interactive_menu.highlight_match", wraps=lambda text, q: f"[{q}]{text}") as mock_hl,
            patch("muc.interactive_menu.click.prompt", return_value="horn"),
            patch("muc.interactive_menu.click.confirm", return_value=True),
        ):
            menu._search()

        mock_hl.assert_called_with("airhorn", "horn")
        output = recording_console.export_text()
        assert "Search Results for 'horn'" in output
        assert "airhorn" in output
        soundboard.play_sound.assert_called_once_with("airhorn", blocking=True)

    def test_search_multiple_results_plays_selected_index(self) -> None:
        """Test _search displays multiple results and plays user-selected index."""
        recording_console = Console(force_terminal=False, width=120, record=True)
        soundboard = MagicMock()
        soundboard.sounds = {
            "airhorn": Path("/path/to/airhorn.mp3"),
            "foghorn": Path("/path/to/foghorn.mp3"),
            "rickroll": Path("/path/to/rickroll.mp3"),
        }
        soundboard.metadata.get_metadata.return_value.tags = []
        audio_manager = MagicMock()
        menu = InteractiveMenu(recording_console, soundboard, audio_manager)

        with (
            patch("muc.interactive_menu.click.prompt", side_effect=["horn", 2]),
            patch("muc.interactive_menu.click.confirm", return_value=True),
        ):
            menu._search()

        output = recording_console.export_text()
        assert "airhorn" in output
        assert "foghorn" in output
        soundboard.play_sound.assert_called_once()
        assert soundboard.play_sound.call_args.args[0] in {"airhorn", "foghorn"}

    def test_search_multiple_results_declined_does_not_play(self) -> None:
        """Test _search does not play when user declines to play any result."""
        recording_console = Console(force_terminal=False, width=120, record=True)
        soundboard = MagicMock()
        soundboard.sounds = {
            "airhorn": Path("/path/to/airhorn.mp3"),
            "foghorn": Path("/path/to/foghorn.mp3"),
        }
        soundboard.metadata.get_metadata.return_value.tags = []
        audio_manager = MagicMock()
        menu = InteractiveMenu(recording_console, soundboard, audio_manager)

        with (
            patch("muc.interactive_menu.click.prompt", return_value="horn"),
            patch("muc.interactive_menu.click.confirm", return_value=False),
        ):
            menu._search()

        soundboard.play_sound.assert_not_called()

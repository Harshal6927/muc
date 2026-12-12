# Copyright (c) 2025. All rights reserved.
"""Tests for the status_display module."""

import time
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from rich.console import Console
from rich.panel import Panel

from muc.status_display import StatusDisplay
from tests.helpers import make_recording_console


def _make_status_display(
    *,
    console: Console | MagicMock | None = None,
    device_name: str = "Test Device",
    volume: float = 0.75,
    sound_count: int = 10,
    hotkey_count: int = 5,
    **kwargs: Any,
) -> StatusDisplay:
    """Create a StatusDisplay instance with test defaults."""
    target_console = MagicMock(spec=Console) if console is None else console
    return StatusDisplay(
        console=target_console,
        device_name=device_name,
        volume=volume,
        sound_count=sound_count,
        hotkey_count=hotkey_count,
        **kwargs,
    )


def _render_panel(status: StatusDisplay, console: Console) -> str:
    """Render ``status._build_display()`` to ``console`` and return exported text."""
    console.print(status._build_display())
    return console.export_text()


class TestStatusDisplay:
    """Tests for StatusDisplay class."""

    @pytest.fixture
    def mock_console(self) -> MagicMock:
        """Create a mock console.

        Returns:
            Mocked Console instance.

        """
        return MagicMock(spec=Console)

    @pytest.fixture
    def status_display(self, mock_console: MagicMock) -> StatusDisplay:
        """Create a StatusDisplay instance for testing.

        Args:
            mock_console: Mocked console instance.

        Returns:
            StatusDisplay instance.

        """
        return _make_status_display(console=mock_console)

    def test_initialization(self, status_display: StatusDisplay) -> None:
        """Test StatusDisplay initializes with correct values."""
        assert status_display.device_name == "Test Device"
        assert status_display.volume == 0.75
        assert status_display.sound_count == 10
        assert status_display.hotkey_count == 5
        assert status_display.last_played is None
        assert status_display.is_playing is False

    def test_format_uptime_seconds(self, status_display: StatusDisplay) -> None:
        """Test uptime formatting for seconds only."""
        status_display.start_time = datetime.now(tz=UTC) - timedelta(seconds=30)
        assert status_display._format_uptime() == "0:30"

    def test_format_uptime_minutes(self, status_display: StatusDisplay) -> None:
        """Test uptime formatting for minutes."""
        status_display.start_time = datetime.now(tz=UTC) - timedelta(minutes=5, seconds=32)
        assert status_display._format_uptime() == "5:32"

    def test_format_uptime_hours(self, status_display: StatusDisplay) -> None:
        """Test uptime formatting for hours."""
        status_display.start_time = datetime.now(tz=UTC) - timedelta(hours=1, minutes=5, seconds=32)
        assert status_display._format_uptime() == "1:05:32"

    def test_update_playing(self, status_display: StatusDisplay) -> None:
        """Test updating the playing status."""
        status_display.update_playing("airhorn", "f1")
        assert status_display.last_played == "airhorn"
        assert status_display.last_played_key == "f1"
        assert status_display.is_playing is True

    def test_update_stopped(self, status_display: StatusDisplay) -> None:
        """Test updating to stopped status."""
        status_display.update_playing("airhorn")
        status_display.update_stopped()
        assert status_display.is_playing is False
        assert status_display.last_played == "airhorn"

    def test_update_volume(self, status_display: StatusDisplay) -> None:
        """Test updating volume."""
        status_display.update_volume(0.5)
        assert status_display.volume == 0.5

    def test_build_display_returns_panel(self, status_display: StatusDisplay) -> None:
        """Test that _build_display returns a Panel."""
        assert isinstance(status_display._build_display(), Panel)

    def test_build_display_with_playing_status(self, status_display: StatusDisplay) -> None:
        """Test display shows playing status."""
        status_display.update_playing("test_sound", "f1")
        assert status_display._build_display() is not None

    def test_build_display_is_playing_fn_true_keeps_playing_state(self) -> None:
        """Test _build_display keeps playing state while is_playing_fn returns True."""
        rec_console = make_recording_console()
        status = _make_status_display(console=rec_console, is_playing_fn=lambda: True)
        status.update_playing("airhorn", "<f1>")

        output = _render_panel(status, rec_console)

        assert status.is_playing is True
        assert status.current_sound == "airhorn"
        assert "Playing:" in output
        assert "airhorn" in output

    def test_build_display_is_playing_fn_false_resets_to_ready_preserving_last_played(self) -> None:
        """Test _build_display resets playing state when is_playing_fn transitions to False."""
        playing = True
        rec_console = make_recording_console()
        status = _make_status_display(console=rec_console, is_playing_fn=lambda: playing)
        status.update_playing("airhorn", "<f1>")
        _ = status._build_display()
        assert status.is_playing is True

        playing = False
        output = _render_panel(status, rec_console)

        assert status.is_playing is False
        assert status.current_sound is None
        assert status.last_played == "airhorn"
        assert status.last_played_key == "<f1>"
        assert "Ready" in output
        assert "Playing:" not in output
        assert "airhorn (<F1>)" in output

    def test_build_display_renders_default_and_custom_quit_hint(self) -> None:
        """Test footer renders default or custom quit_hint without hardcoded ESC."""
        default_console = make_recording_console()
        default_status = _make_status_display(console=default_console, volume=0.5, sound_count=2, hotkey_count=2)
        default_output = _render_panel(default_status, default_console)

        assert "Press Ctrl+Shift+Q or Ctrl+C to stop listening" in default_output
        assert "ESC" not in default_output

        custom_console = make_recording_console()
        custom_status = _make_status_display(
            console=custom_console,
            volume=0.5,
            sound_count=2,
            hotkey_count=2,
            quit_hint="F12 or Ctrl+C",
        )
        custom_output = _render_panel(custom_status, custom_console)

        assert "Press F12 or Ctrl+C to stop listening" in custom_output
        assert "ESC" not in custom_output

    @patch("muc.status_display.Live")
    def test_start_stop(
        self,
        mock_live_class: MagicMock,
        status_display: StatusDisplay,
    ) -> None:
        """Test start and stop methods."""
        mock_live = MagicMock()
        mock_live_class.return_value = mock_live

        status_display.start()

        mock_live_class.assert_called_once()
        mock_live.start.assert_called_once()

        time.sleep(0.1)

        status_display.stop()

        mock_live.stop.assert_called_once()
        assert status_display._stop_event.is_set()


class TestStatusDisplayEdgeCases:
    """Edge case tests for StatusDisplay."""

    def test_long_device_name_truncated(self) -> None:
        """Test that long device names are handled."""
        status = _make_status_display(device_name="A" * 100, volume=0.5, sound_count=5, hotkey_count=3)
        assert status._build_display() is not None

    def test_zero_volume(self) -> None:
        """Test display with zero volume."""
        status = _make_status_display(device_name="Test", volume=0.0, sound_count=5, hotkey_count=3)
        assert status._build_display() is not None

    def test_full_volume(self) -> None:
        """Test display with full volume."""
        status = _make_status_display(device_name="Test", volume=1.0, sound_count=5, hotkey_count=3)
        assert status._build_display() is not None

    def test_no_last_played(self) -> None:
        """Test display when no sound has been played."""
        status = _make_status_display(device_name="Test", volume=0.5, sound_count=5, hotkey_count=3)
        assert status.last_played is None
        assert status._build_display() is not None

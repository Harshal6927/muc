"""Unit tests for the MUC Soundboard Textual TUI."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from textual.widgets import Button, DataTable, Header, Input, Select, Static, TabbedContent

from muc.audio_tools import AudioNormalizer, AudioTrimmer
from muc.context import AppContext
from muc.tui.app import MUCApp, run_tui


def _make_app(
    tmp_path: Path,
    sounds_dir: Path | None = None,
    *,
    with_device: bool = True,
) -> MUCApp:
    """Create a MUCApp backed by an isolated AppContext in tmp_path."""
    ctx = AppContext()
    pm = ctx.profile_manager
    profile = pm.get_active_profile()
    if sounds_dir is not None:
        profile.sounds_dir = str(sounds_dir)
        profile.sounds_dirs = [str(sounds_dir)]
    else:
        empty_dir = tmp_path / "empty_sounds"
        empty_dir.mkdir(exist_ok=True)
        profile.sounds_dir = str(empty_dir)
        profile.sounds_dirs = [str(empty_dir)]
    if with_device:
        profile.output_device_id = 0
    pm.save_profile(profile)
    return MUCApp(ctx)


@pytest.fixture
def tui_env(
    temp_sounds_dir: Path,
    mock_sounddevice: MagicMock,
    mock_soundfile: MagicMock,
    mock_device_validation: MagicMock,
    mock_audio_validation: MagicMock,
    mock_pynput: MagicMock,
) -> Path:
    """Provide mocked audio/pynput environment with sample sounds."""
    return temp_sounds_dir


class TestTUIStartupAndNavigation:
    """Tests for MUCApp mounting, empty state, and tab navigation."""

    def test_app_mounts_with_sounds_and_tabs(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                tabs = app.query_one("#main-tabs", TabbedContent)
                assert tabs.tab_count == 5
                sounds_table = app.query_one("#sounds-table", DataTable)
                assert sounds_table.row_count == len(app.soundboard.sounds)
                assert sounds_table.row_count > 0
                status = app.query_one("#status-info", Static)
                assert "default" in str(status.render())

        asyncio.run(run())

    def test_app_mounts_with_empty_sounds_directory(
        self,
        tmp_path: Path,
        mock_sounddevice: MagicMock,
        mock_device_validation: MagicMock,
    ) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, sounds_dir=None, with_device=False)
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                sounds_table = app.query_one("#sounds-table", DataTable)
                assert sounds_table.row_count == 0
                hint = str(app.query_one("#sounds-empty-hint", Static).render())
                assert "No sounds found" in hint

        asyncio.run(run())

    def test_run_tui_invokes_app_run(self, tmp_path: Path, tui_env: Path) -> None:
        app = _make_app(tmp_path, tui_env)
        with patch("muc.tui.app.MUCApp", return_value=app) as mock_cls, patch.object(app, "run") as mock_run:
            run_tui(app.app_context)
            mock_cls.assert_called_once_with(app.app_context)
            mock_run.assert_called_once()

    def test_ctrl_c_quits_and_ctrl_q_does_not(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                await pilot.press("ctrl+q")
                await pilot.pause()
                assert app.is_running is True

                app.query_one("#sound-search", Input).focus()
                await pilot.pause()
                await pilot.press("ctrl+c")
                await pilot.pause()
                assert app.is_running is False

        asyncio.run(run())


class TestSoundsTab:
    """Tests for searching, filtering, playing, favoriting, tagging, volume, and info."""

    def test_search_and_filter_sounds(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            names = sorted(app.soundboard.sounds.keys())
            first, second = names[0], names[1]
            app.metadata_manager.add_tag(first, "meme")
            app.metadata_manager.set_favorite(second, is_favorite=True)

            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                table = app.query_one("#sounds-table", DataTable)
                assert table.row_count == len(names)

                search_input = app.query_one("#sound-search", Input)
                search_input.value = first
                await pilot.pause()
                assert table.row_count >= 1

                search_input.value = ""
                await pilot.pause()
                assert table.row_count == len(names)

                filter_select = app.query_one("#sound-filter", Select)
                filter_select.value = "__favorites__"
                await pilot.pause()
                assert table.row_count == 1

                filter_select.value = "tag:meme"
                await pilot.pause()
                assert table.row_count == 1

        asyncio.run(run())

    def test_play_stop_favorite_and_queue_buttons(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            first = sorted(app.soundboard.sounds.keys())[0]
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                with (
                    patch.object(app.soundboard, "play_sound", return_value=True) as mock_play,
                    patch.object(app.audio_manager, "stop_audio") as mock_stop,
                ):
                    await pilot.click("#btn-sound-play")
                    await pilot.pause()
                    mock_play.assert_called_once_with(first, blocking=False)

                    await pilot.click("#btn-sound-stop")
                    await pilot.pause()
                    mock_stop.assert_called()

                await pilot.click("#btn-sound-fav")
                await pilot.pause()
                assert app.metadata_manager.get_metadata(first).favorite is True

                await pilot.click("#btn-sound-queue")
                await pilot.pause()
                assert app.queue_manager.peek() == [first]

        asyncio.run(run())

    def test_modals_tags_volume_and_info(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            first = sorted(app.soundboard.sounds.keys())[0]
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()

                # Tags modal
                await pilot.click("#btn-sound-tags")
                await pilot.pause()
                app.screen.query_one("#input-tags", Input).value = "loud, intro"
                await pilot.click("#btn-save")
                await pilot.pause()
                assert app.metadata_manager.get_metadata(first).tags == ["loud", "intro"]

                # Volume modal
                await pilot.click("#btn-sound-vol")
                await pilot.pause()
                app.screen.query_one("#input-volume", Input).value = "75"
                await pilot.click("#btn-save")
                await pilot.pause()
                assert app.metadata_manager.get_metadata(first).volume == pytest.approx(0.75)

                # Info modal
                await pilot.click("#btn-sound-info")
                await pilot.pause()
                await pilot.click("#btn-close")
                await pilot.pause()

        asyncio.run(run())


class TestQueueAndHotkeysTabs:
    """Tests for Queue/Playlists and Hotkeys/Listener tabs."""

    def test_queue_and_playlist_operations(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            names = sorted(app.soundboard.sounds.keys())
            app.queue_manager.add(names[0], names[1])

            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                app.query_one("#main-tabs", TabbedContent).active = "tab-queue"
                await pilot.pause()

                q_table = app.query_one("#queue-table", DataTable)
                assert q_table.row_count == 2

                # Save as playlist
                await pilot.click("#btn-queue-save")
                await pilot.pause()
                app.screen.query_one("#input-playlist-name", Input).value = "gaming"
                await pilot.click("#btn-save")
                await pilot.pause()
                assert "gaming" in app.queue_manager.list_playlists()

                # Skip and Clear
                await pilot.click("#btn-queue-skip")
                await pilot.pause()
                assert app.queue_manager.size() == 1

                await pilot.click("#btn-queue-clear")
                await pilot.pause()
                assert app.queue_manager.is_empty()

                # Load playlist back & append
                await pilot.click("#btn-pl-load")
                await pilot.pause()
                assert app.queue_manager.size() == 2

                await pilot.click("#btn-pl-append")
                await pilot.pause()
                assert app.queue_manager.size() == 4

                # Delete playlist
                await pilot.click("#btn-pl-delete")
                await pilot.pause()
                await pilot.click("#btn-confirm")
                await pilot.pause()
                assert "gaming" not in app.queue_manager.list_playlists()

        asyncio.run(run())

    def test_hotkeys_listener_bind_unbind_and_reset(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            names = sorted(app.soundboard.sounds.keys())
            first, second = names[0], names[1]

            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                app.query_one("#main-tabs", TabbedContent).active = "tab-hotkeys"
                await pilot.pause()

                # Start & stop listening
                app.query_one("#btn-hk-listen", Button).press()
                await pilot.pause()
                assert app.is_listening is True

                app.query_one("#btn-hk-listen", Button).press()
                await pilot.pause()
                assert app.is_listening is False

                # Bind custom hotkey
                await pilot.click("#btn-hk-bind")
                await pilot.pause()
                app.screen.query_one("#input-hotkey", Input).value = "<ctrl>+1"
                app.screen.query_one("#select-sound", Select).value = first
                await pilot.click("#btn-bind")
                await pilot.pause()
                assert app.hotkey_manager.get_binding("<ctrl>+1") == first

                # Mode switch to custom
                app.query_one("#select-hk-mode", Select).value = "custom"
                await pilot.pause()
                assert app.profile_manager.get_active_profile().hotkey_mode == "custom"

                # Unbind selected
                await pilot.click("#btn-hk-unbind")
                await pilot.pause()
                assert app.hotkey_manager.get_binding("<ctrl>+1") is None

                # Reset custom
                app.hotkey_manager.bind("<ctrl>+2", second)
                await pilot.click("#btn-hk-reset")
                await pilot.pause(0.05)
                await pilot.click("#btn-confirm")
                await pilot.pause(0.05)
                assert app.hotkey_manager.get_all_bindings() == {}

        asyncio.run(run())


class TestSettingsAndToolsTabs:
    """Tests for Settings (devices, volume, profiles, dirs, cache) and Tools (trim, normalize, download)."""

    def test_settings_devices_volume_profiles_and_cache(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            expected_cable = app.audio_manager.find_virtual_cable()
            assert expected_cable is not None

            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                app.query_one("#main-tabs", TabbedContent).active = "tab-settings"
                await pilot.pause()

                # Volume -10%
                await pilot.click("#btn-vol-m10")
                await pilot.pause()
                assert app.audio_manager.volume == pytest.approx(0.9)
                assert app.profile_manager.get_active_profile().volume == pytest.approx(0.9)

                # Auto-detect VB-Cable
                await pilot.click("#btn-dev-vbcable")
                await pilot.pause()
                assert app.audio_manager.output_device_id == expected_cable

                # Profiles subtab: create
                app.query_one("#settings-subtabs", TabbedContent).active = "subtab-profiles"
                await pilot.pause(0.05)
                app.query_one("#btn-prof-create", Button).press()
                await pilot.pause(0.05)
                app.screen.query_one("#input-profile-name", Input).value = "cs2"
                app.screen.query_one("#btn-create", Button).press()
                await pilot.pause(0.05)
                assert "cs2" in app.profile_manager.list_profiles()

                # Cache subtab: toggle & clear
                app.query_one("#settings-subtabs", TabbedContent).active = "subtab-cache"
                await pilot.pause(0.05)
                app.query_one("#btn-cache-toggle", Button).press()
                await pilot.pause(0.05)
                assert app.audio_manager.cache_enabled is False
                app.query_one("#btn-cache-clear", Button).press()
                await pilot.pause()

        asyncio.run(run())

    def test_tools_trim_normalize_and_download(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            names = sorted(app.soundboard.sounds.keys())
            first = names[0]

            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                app.query_one("#main-tabs", TabbedContent).active = "tab-tools"
                await pilot.pause()

                # Trim
                app.query_one("#trim-sound", Select).value = first
                trimmed_out = tui_env / f"{first}_trimmed.wav"
                with patch.object(AudioTrimmer, "trim", return_value=trimmed_out) as mock_trim:
                    await pilot.click("#btn-trim-run")
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    mock_trim.assert_called_once()

                # Normalize analyze
                app.query_one("#tools-subtabs", TabbedContent).active = "subtab-normalize"
                await pilot.pause(0.05)
                fake_info = {"peak_db": -3.0, "rms_db": -10.0, "duration": 1.5, "peak": 0.7, "rms": 0.3}
                with patch.object(AudioNormalizer, "analyze", return_value=fake_info):
                    await pilot.click("#btn-norm-analyze")
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    norm_table = app.query_one("#norm-table", DataTable)
                    assert norm_table.row_count == len(names)

                # YouTube download
                app.query_one("#tools-subtabs", TabbedContent).active = "subtab-download"
                await pilot.pause(0.05)
                app.query_one("#dl-url", Input).value = "https://youtube.com/watch?v=dQw4w9WgXcQ"
                dl_out = tui_env / "dl.wav"
                with (
                    patch("muc.tui.tabs.tools_tab.check_yt_dlp_available", return_value=True),
                    patch("muc.tui.tabs.tools_tab.check_ffmpeg_available", return_value=True),
                    patch("muc.tui.tabs.tools_tab.YouTubeDownloader.download", return_value=dl_out) as mock_dl,
                ):
                    app.query_one("#btn-dl-run", Button).press()
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    mock_dl.assert_called_once()

        asyncio.run(run())

    def test_status_bar_buttons_and_unmount_cleanup(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                await pilot.click("#btn-status-listen")
                await pilot.pause()
                assert app.is_listening is True

                await pilot.click("#btn-status-vol-down")
                await pilot.pause()
                assert app.audio_manager.volume == pytest.approx(0.95)

                listen_btn = app.query_one("#btn-status-listen", Button)
                assert "Listening" in str(listen_btn.label)

            # After exiting run_test, on_unmount should have stopped listening
            assert app.soundboard.listener is None

        asyncio.run(run())

    def test_status_bar_does_not_overlap_header(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                header = app.query_one(Header)
                status_bar = app.query_one("#status-bar")
                assert status_bar.region.y >= header.region.bottom

        asyncio.run(run())

    def test_now_playing_row_indicator(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                sounds_tab = app.query_one("#sounds-tab")
                table = app.query_one("#sounds-table", DataTable)
                first_name = sorted(app.soundboard.sounds.keys())[0]

                with patch.object(app.audio_manager, "is_playing", return_value=True):
                    assert app.play_sound(first_name) is True
                    await pilot.pause()
                    cell_val = table.get_cell(first_name, "name")
                    assert "▶" in str(cell_val)

                sounds_tab.set_now_playing(None)  # type: ignore[attr-defined]
                await pilot.pause()
                assert str(table.get_cell(first_name, "name")) == first_name

        asyncio.run(run())

    def test_sounds_table_preserves_cursor_on_refresh(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                sounds_tab = app.query_one("#sounds-tab")
                table = app.query_one("#sounds-table", DataTable)
                table.move_cursor(row=2)
                await pilot.pause()
                selected_before = sounds_tab.get_selected_sound()  # type: ignore[attr-defined]
                assert selected_before is not None

                await pilot.click("#btn-sound-fav")
                await pilot.pause()
                assert sounds_tab.get_selected_sound() == selected_before  # type: ignore[attr-defined]

        asyncio.run(run())

    def test_queue_and_playlist_hints(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                app.query_one("#main-tabs", TabbedContent).active = "tab-queue"
                await pilot.pause()

                q_hint = str(app.query_one("#queue-hint", Static).render())
                pl_hint = str(app.query_one("#playlists-hint", Static).render())
                assert "Queue is empty" in q_hint
                assert "No saved playlists" in pl_hint

                first_name = sorted(app.soundboard.sounds.keys())[0]
                app.queue_manager.add(first_name)
                app.queue_manager.save_playlist("chill")
                app.query_one("#queue-tab").refresh_data()  # type: ignore[attr-defined]
                await pilot.pause()

                q_hint_after = str(app.query_one("#queue-hint", Static).render())
                pl_hint_after = str(app.query_one("#playlists-hint", Static).render())
                assert "1 sound(s) queued" in q_hint_after
                assert "1 playlist(s)" in pl_hint_after

        asyncio.run(run())

    def test_ptt_controls_in_settings_and_status_bar(self, tmp_path: Path, tui_env: Path) -> None:
        async def run() -> None:
            app = _make_app(tmp_path, tui_env)
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()

                # Status bar toggle without a configured key stays disabled
                await pilot.click("#btn-status-ptt")
                await pilot.pause()
                assert app.ptt_manager.enabled is False

                # Configure PTT key in Settings -> Push-to-Talk sub-tab
                app.query_one("#main-tabs", TabbedContent).active = "tab-settings"
                await pilot.pause(0.05)
                app.query_one("#settings-subtabs", TabbedContent).active = "subtab-ptt"
                await pilot.pause(0.05)

                app.query_one("#input-ptt-key", Input).value = "capslock"
                await pilot.click("#btn-ptt-set")
                await pilot.pause()
                assert app.ptt_manager.key == "<caps_lock>"
                assert app.profile_manager.get_active_profile().ptt_key == "<caps_lock>"

                # Enable via Settings button
                await pilot.click("#btn-ptt-toggle")
                await pilot.pause()
                assert app.ptt_manager.enabled is True
                assert app.profile_manager.get_active_profile().ptt_enabled is True
                assert "PTT On" in str(app.query_one("#btn-status-ptt", Button).label)

                # Toggle off via StatusBar button
                await pilot.click("#btn-status-ptt")
                await pilot.pause()
                assert app.ptt_manager.enabled is False

                # Toggle on via 'p' keybinding (focus off Input)
                app.query_one("#btn-ptt-toggle", Button).focus()
                await pilot.press("p")
                await pilot.pause()
                assert app.ptt_manager.enabled is True

                # Clear key
                await pilot.click("#btn-ptt-clear")
                await pilot.pause()
                assert app.ptt_manager.key is None
                assert app.ptt_manager.enabled is False
                assert app.profile_manager.get_active_profile().ptt_key is None

        asyncio.run(run())

"""Main Textual TUI application for MUC Soundboard."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any

import sounddevice as sd
from rich.console import Console
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.css.query import NoMatches
from textual.widgets import Footer, Header, Input, TabbedContent, TabPane

from muc.context import AppContext
from muc.push_to_talk import format_ptt_key
from muc.tui.tabs.hotkeys_tab import HotkeysTab
from muc.tui.tabs.queue_tab import QueueTab
from muc.tui.tabs.settings_tab import SettingsTab
from muc.tui.tabs.sounds_tab import SoundsTab
from muc.tui.tabs.tools_tab import ToolsTab
from muc.tui.widgets.status_bar import StatusBar

if TYPE_CHECKING:
    from textual.timer import Timer

    from muc.audio_manager import AudioManager
    from muc.hotkey_manager import HotkeyManager
    from muc.metadata import MetadataManager
    from muc.profile_manager import ProfileManager
    from muc.push_to_talk import PushToTalkManager
    from muc.queue_manager import QueueManager
    from muc.soundboard import Soundboard


class MUCApp(App[None], inherit_bindings=False):
    """Textual TUI application for MUC Soundboard."""

    CSS_PATH = "styles.tcss"
    TITLE = "MUC Soundboard"

    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit", priority=True),
        Binding("s", "stop_audio", "Stop"),
        Binding("l", "toggle_listen", "Listen"),
        Binding("p", "toggle_ptt", "PTT"),
        Binding("r", "rescan_sounds", "Rescan"),
        Binding("minus", "volume_down", "Vol -"),
        Binding("plus", "volume_up", "Vol +"),
        Binding("slash", "focus_search", "Search"),
    ]

    def __init__(self, app_context: AppContext | None = None) -> None:
        """Initialize the MUC Textual application.

        Args:
            app_context: Optional shared AppContext instance.

        """
        super().__init__()
        if app_context is None:
            app_context = AppContext(console=Console(quiet=True))
        else:
            # Ensure Rich console prints from core managers never corrupt Textual's terminal
            app_context.console = Console(quiet=True)
            if app_context._audio_manager is not None:
                app_context._audio_manager.console = app_context.console
            if app_context._soundboard is not None:
                app_context._soundboard.console = app_context.console

        self.app_context = app_context
        self._is_listening = False
        self._current_sound: str | None = None
        self._status_timer: Timer | None = None
        self._flush_timer: Timer | None = None

    @property
    def profile_manager(self) -> ProfileManager:
        """Return the shared ProfileManager."""
        return self.app_context.profile_manager

    @property
    def metadata_manager(self) -> MetadataManager:
        """Return the shared MetadataManager."""
        return self.app_context.metadata_manager

    @property
    def hotkey_manager(self) -> HotkeyManager:
        """Return the shared HotkeyManager."""
        return self.app_context.hotkey_manager

    @property
    def ptt_manager(self) -> PushToTalkManager:
        """Return the shared PushToTalkManager."""
        return self.app_context.ptt_manager

    @property
    def queue_manager(self) -> QueueManager:
        """Return the shared QueueManager."""
        return self.app_context.queue_manager

    @property
    def audio_manager(self) -> AudioManager:
        """Return the shared AudioManager."""
        return self.app_context.audio_manager

    @property
    def soundboard(self) -> Soundboard:
        """Return the shared Soundboard."""
        return self.app_context.soundboard

    @property
    def is_listening(self) -> bool:
        """Return whether the global hotkey listener is active."""
        return self._is_listening

    @property
    def current_sound(self) -> str | None:
        """Return the most recently triggered sound name, if any."""
        return self._current_sound

    def compose(self) -> ComposeResult:
        """Compose Header, StatusBar, TabbedContent, and Footer."""
        yield Header(show_clock=True)
        yield StatusBar(id="status-bar")
        with TabbedContent(id="main-tabs"):
            with TabPane("Sounds", id="tab-sounds"):
                yield SoundsTab(id="sounds-tab")
            with TabPane("Queue & Playlists", id="tab-queue"):
                yield QueueTab(id="queue-tab")
            with TabPane("Hotkeys", id="tab-hotkeys"):
                yield HotkeysTab(id="hotkeys-tab")
            with TabPane("Settings", id="tab-settings"):
                yield SettingsTab(id="settings-tab")
            with TabPane("Tools", id="tab-tools"):
                yield ToolsTab(id="tools-tab")
        yield Footer()

    def on_mount(self) -> None:
        """Set up hotkeys, initial status bar, and background refresh timers."""
        self.soundboard.setup_hotkeys()
        self.refresh_all_tabs()
        self.refresh_status_bar()
        self._status_timer = self.set_interval(0.5, self._poll_playback_status)
        self._flush_timer = self.set_interval(5.0, self._flush_metadata_if_listening)

    def on_unmount(self) -> None:
        """Clean up audio playback, queue worker, and hotkey listener on exit."""
        if self._status_timer is not None:
            self._status_timer.stop()
        if self._flush_timer is not None:
            self._flush_timer.stop()

        with contextlib.suppress(NoMatches):
            self.query_one("#queue-tab", QueueTab).stop_queue_playback()

        if self._is_listening:
            self.stop_listening()

        if self.app_context._soundboard is not None:
            self.app_context._soundboard.stop_listening()
            self.app_context._soundboard.metadata.flush()
            self.app_context._soundboard.defer_metadata_writes = False
            self.app_context._soundboard.on_hotkey_play = None
        if self.app_context._audio_manager is not None:
            self.app_context._audio_manager.stop_audio()
        if self.app_context._ptt_manager is not None:
            self.app_context._ptt_manager.release()

    def _poll_playback_status(self) -> None:
        if not self.is_running:
            return
        if not self.audio_manager.is_playing() and self._current_sound is not None:
            self._current_sound = None
        self.refresh_status_bar()
        self._sync_now_playing()

    def _flush_metadata_if_listening(self) -> None:
        if self._is_listening:
            self.metadata_manager.flush()

    def _get_device_name(self) -> str:
        am = self.audio_manager
        if am.output_device_id is None:
            return "Not configured"
        if am.device_info is not None:
            return am.device_info.name
        try:
            dev: Any = sd.query_devices(am.output_device_id)
            return str(dev["name"])
        except Exception:  # noqa: BLE001
            return f"ID {am.output_device_id}"

    def set_current_sound(self, sound_name: str | None) -> None:
        """Record the most recently triggered sound name."""
        self._current_sound = sound_name

    def _sync_now_playing(self) -> None:
        """Sync the SoundsTab now-playing row indicator with current audio state."""
        active = self._current_sound if self.audio_manager.is_playing() else None
        with contextlib.suppress(NoMatches):
            self.query_one("#sounds-tab", SoundsTab).set_now_playing(active)

    def refresh_status_bar(self) -> None:
        """Update the docked StatusBar from current runtime state."""
        if not self.is_running:
            return
        profile_name = self.profile_manager.active_profile_name
        self.sub_title = f"Profile: {profile_name}"
        with contextlib.suppress(NoMatches):
            bar = self.query_one("#status-bar", StatusBar)
            bar.refresh_status(
                profile_name=profile_name,
                device_name=self._get_device_name(),
                volume=self.audio_manager.volume,
                is_playing=self.audio_manager.is_playing(),
                current_sound=self._current_sound,
                is_listening=self._is_listening,
                sound_count=len(self.soundboard.sounds),
                hotkey_count=len(self.soundboard.hotkeys),
                ptt_enabled=self.ptt_manager.enabled,
                ptt_key=self.ptt_manager.key,
            )

    def refresh_all_tabs(self) -> None:
        """Refresh all mounted tab views."""
        for tab_id, tab_cls in (
            ("#sounds-tab", SoundsTab),
            ("#queue-tab", QueueTab),
            ("#hotkeys-tab", HotkeysTab),
            ("#settings-tab", SettingsTab),
            ("#tools-tab", ToolsTab),
        ):
            with contextlib.suppress(NoMatches):
                tab = self.query_one(tab_id, tab_cls)
                tab.refresh_data()

    def play_sound(self, sound_name: str) -> bool:
        """Play a sound non-blocking and update UI state."""
        if self.audio_manager.output_device_id is None:
            self.notify("No output device configured. Select one in Settings.", severity="warning")
            return False
        started = self.soundboard.play_sound(sound_name, blocking=False)
        if started:
            self._current_sound = sound_name
            self.refresh_all_tabs()
            self.refresh_status_bar()
            self._sync_now_playing()
        else:
            self.notify(f"Could not play '{sound_name}'.", severity="error")
        return started

    def set_master_volume(self, volume: float) -> None:
        """Update master volume, persist to active profile, and refresh status bar."""
        clamped = max(0.0, min(1.0, volume))
        self.audio_manager.set_volume(clamped)
        profile = self.profile_manager.get_active_profile()
        profile.volume = self.audio_manager.volume
        self.profile_manager.save_profile(profile)
        self.refresh_status_bar()

    def set_ptt_key(self, raw_key: str) -> bool:
        """Validate, apply, and persist a Push-to-Talk key."""
        try:
            normalized = self.ptt_manager.set_key(raw_key)
        except ValueError:
            self.notify(
                f"Invalid Push-to-Talk key: {raw_key}. Examples: v, space, caps_lock, lalt",
                severity="error",
            )
            return False
        profile = self.profile_manager.get_active_profile()
        profile.ptt_key = normalized
        self.profile_manager.save_profile(profile)
        self.refresh_status_bar()
        self.notify(f"Push-to-Talk key set to {format_ptt_key(normalized)}.")
        return True

    def clear_ptt_key(self) -> None:
        """Clear the Push-to-Talk key, disable PTT, and persist to the active profile."""
        self.ptt_manager.set_enabled(False)
        self.ptt_manager.set_key(None)
        profile = self.profile_manager.get_active_profile()
        profile.ptt_key = None
        profile.ptt_enabled = False
        self.profile_manager.save_profile(profile)
        self.refresh_status_bar()
        self.notify("Push-to-Talk key cleared and disabled.")

    def set_ptt_enabled(self, enabled: bool) -> bool:
        """Enable or disable Push-to-Talk and persist to the active profile."""
        if enabled and self.ptt_manager.key is None:
            self.notify("Set a Push-to-Talk key in Settings → Push-to-Talk first.", severity="warning")
            return False
        self.ptt_manager.set_enabled(enabled)
        profile = self.profile_manager.get_active_profile()
        profile.ptt_enabled = enabled
        self.profile_manager.save_profile(profile)
        self.refresh_status_bar()
        if enabled:
            self.notify(f"Push-to-Talk enabled ({format_ptt_key(self.ptt_manager.key)}).")
        else:
            self.notify("Push-to-Talk disabled.")
        return True

    def _handle_hotkey_play_threadsafe(self, sound_name: str, hotkey: str) -> None:
        """Bridge pynput background thread hotkey callback onto Textual's event loop."""
        if self.is_running:
            self.call_from_thread(self._on_hotkey_played, sound_name)

    def _on_hotkey_played(self, sound_name: str) -> None:
        self._current_sound = sound_name
        self.refresh_status_bar()
        self._sync_now_playing()

    def _handle_quit_hotkey_threadsafe(self) -> None:
        """Bridge quit hotkey callback onto Textual's event loop."""
        if self.is_running:
            self.call_from_thread(self.stop_listening)

    def start_listening(self, quit_key: str = "<ctrl>+<shift>+q") -> None:
        """Start the global hotkey listener."""
        normalized_quit = self.hotkey_manager.normalize_hotkey(quit_key)
        if not normalized_quit:
            self.notify(f"Invalid quit hotkey: {quit_key}", severity="error")
            return

        sb = self.soundboard
        am = self.audio_manager
        if not sb.sounds:
            self.notify("No sounds found to listen for.", severity="warning")
            return

        sb.setup_hotkeys()
        if am.cache_enabled:
            hotkey_paths = list(dict.fromkeys(sb.sounds[n] for n in sb.hotkeys.values() if n in sb.sounds))
            if hotkey_paths:
                am.preload_sounds(hotkey_paths)

        sb.on_hotkey_play = self._handle_hotkey_play_threadsafe
        sb.defer_metadata_writes = True
        sb.start_listening(extra_hotkeys={normalized_quit: self._handle_quit_hotkey_threadsafe})
        self._is_listening = True
        self.refresh_all_tabs()
        self.refresh_status_bar()
        self.notify(f"Listening for hotkeys (press {quit_key} to stop).")

    def stop_listening(self) -> None:
        """Stop the global hotkey listener and flush deferred metadata."""
        sb = self.soundboard
        sb.stop_listening()
        sb.metadata.flush()
        sb.defer_metadata_writes = False
        sb.on_hotkey_play = None
        self._is_listening = False
        self.refresh_all_tabs()
        self.refresh_status_bar()
        self.notify("Stopped listening for hotkeys.")

    def reload_runtime(self) -> None:
        """Reset runtime managers after profile/directory changes and refresh all views."""
        if self._is_listening:
            self.stop_listening()
        self.app_context.reset_runtime()
        self.soundboard.setup_hotkeys()
        self.refresh_all_tabs()
        self.refresh_status_bar()

    # ── StatusBar message handlers ───────────────────────────────────────────

    def on_status_bar_stop_requested(self, event: StatusBar.StopRequested) -> None:
        """Handle StatusBar Stop button."""
        self.action_stop_audio()

    def on_status_bar_volume_delta_requested(self, event: StatusBar.VolumeDeltaRequested) -> None:
        """Handle StatusBar Vol - / Vol + buttons."""
        self.set_master_volume(self.audio_manager.volume + event.delta)
        with contextlib.suppress(NoMatches):
            self.query_one("#settings-tab", SettingsTab).refresh_data()

    def on_status_bar_listen_toggle_requested(self, event: StatusBar.ListenToggleRequested) -> None:
        """Handle StatusBar Listen toggle button."""
        self.action_toggle_listen()

    def on_status_bar_ptt_toggle_requested(self, event: StatusBar.PttToggleRequested) -> None:
        """Handle StatusBar PTT toggle button."""
        self.action_toggle_ptt()

    # ── Global Keybinding Actions ────────────────────────────────────────────

    def action_stop_audio(self) -> None:
        """Stop currently playing audio and queue worker."""
        try:
            self.query_one("#queue-tab", QueueTab).stop_queue_playback()
        except Exception:  # noqa: BLE001
            self.audio_manager.stop_audio()
        self._current_sound = None
        self.refresh_status_bar()
        self._sync_now_playing()

    def action_toggle_listen(self) -> None:
        """Toggle global hotkey listening."""
        if self._is_listening:
            self.stop_listening()
        else:
            try:
                quit_key = self.query_one("#hotkeys-tab", HotkeysTab).get_quit_key()
            except Exception:  # noqa: BLE001
                quit_key = "<ctrl>+<shift>+q"
            self.start_listening(quit_key)

    def action_toggle_ptt(self) -> None:
        """Toggle Push-to-Talk on or off."""
        self.set_ptt_enabled(not self.ptt_manager.enabled)
        with contextlib.suppress(NoMatches):
            self.query_one("#settings-tab", SettingsTab).refresh_data()

    def action_rescan_sounds(self) -> None:
        """Rescan sound directories and refresh UI."""
        self.soundboard._scan_sounds()
        self.soundboard.hotkeys.clear()
        self.soundboard.setup_hotkeys()
        self.refresh_all_tabs()
        self.refresh_status_bar()
        self.notify(f"Rescanned: {len(self.soundboard.sounds)} sound(s) loaded.")

    def action_volume_down(self) -> None:
        """Decrease master volume by 5%."""
        self.set_master_volume(self.audio_manager.volume - 0.05)

    def action_volume_up(self) -> None:
        """Increase master volume by 5%."""
        self.set_master_volume(self.audio_manager.volume + 0.05)

    def action_focus_search(self) -> None:
        """Switch to Sounds tab and focus the search input."""
        tabs = self.query_one("#main-tabs", TabbedContent)
        tabs.active = "tab-sounds"
        self.query_one("#sound-search", Input).focus()


def run_tui(app_context: AppContext | None = None) -> None:
    """Launch the MUC Soundboard Textual TUI."""
    app = MUCApp(app_context)
    app.run()

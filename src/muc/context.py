"""Shared lazy application context and error-handling Click group."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import rich_click as click
from rich.console import Console

from muc.exceptions import MUCError
from muc.profile_manager import Profile, ProfileManager

if TYPE_CHECKING:
    from muc.audio_manager import AudioManager
    from muc.hotkey_manager import HotkeyManager
    from muc.metadata import MetadataManager
    from muc.push_to_talk import PushToTalkManager
    from muc.queue_manager import QueueManager
    from muc.soundboard import Soundboard


def save_profile_device(
    pm: ProfileManager,
    profile: Profile,
    audio_manager: AudioManager,
    device_id: int,
) -> None:
    """Persist selected output device ID and identity to the active profile."""
    device_name, hostapi = audio_manager.get_device_identity(device_id)
    profile.output_device_id = device_id
    profile.output_device_name = device_name
    profile.output_hostapi = hostapi
    pm.save_profile(profile)


class AppContext:
    """Lazily initializes shared managers and soundboard for a CLI invocation."""

    def __init__(self, console: Console | None = None, *, debug: bool = False) -> None:
        """Initialize application context with lightweight configuration."""
        self.console = console or Console()
        self.debug = debug
        self._profile_manager: ProfileManager | None = None
        self._metadata_manager: MetadataManager | None = None
        self._hotkey_manager: HotkeyManager | None = None
        self._ptt_manager: PushToTalkManager | None = None
        self._queue_manager: QueueManager | None = None
        self._audio_manager: AudioManager | None = None
        self._soundboard: Soundboard | None = None

    @property
    def profile_manager(self) -> ProfileManager:
        """Return the shared ProfileManager instance."""
        if self._profile_manager is None:
            self._profile_manager = ProfileManager()
        return self._profile_manager

    @property
    def metadata_manager(self) -> MetadataManager:
        """Return the shared MetadataManager instance."""
        if self._metadata_manager is None:
            from muc.metadata import MetadataManager

            self._metadata_manager = MetadataManager()
        return self._metadata_manager

    @property
    def hotkey_manager(self) -> HotkeyManager:
        """Return the shared HotkeyManager instance."""
        if self._hotkey_manager is None:
            from muc.hotkey_manager import HotkeyManager

            self._hotkey_manager = HotkeyManager(self.profile_manager)
        return self._hotkey_manager

    @property
    def ptt_manager(self) -> PushToTalkManager:
        """Return the shared PushToTalkManager initialized from the active profile."""
        if self._ptt_manager is None:
            from muc.push_to_talk import PushToTalkManager

            profile = self.profile_manager.get_active_profile()
            self._ptt_manager = PushToTalkManager(
                key=profile.ptt_key,
                enabled=profile.ptt_enabled,
            )
        return self._ptt_manager

    @property
    def queue_manager(self) -> QueueManager:
        """Return the shared QueueManager instance."""
        if self._queue_manager is None:
            from muc.queue_manager import QueueManager

            self._queue_manager = QueueManager()
        return self._queue_manager

    @property
    def audio_manager(self) -> AudioManager:
        """Return an AudioManager configured from the active profile without scanning sounds."""
        if self._audio_manager is None:
            from muc.audio_manager import AudioManager

            profile = self.profile_manager.get_active_profile()
            manager = AudioManager(
                self.console,
                cache_enabled=profile.cache_enabled,
                cache_size_mb=profile.cache_size_mb,
                ptt_manager=self.ptt_manager,
            )
            resolved_device_id = manager.resolve_output_device(
                profile.output_device_id,
                profile.output_device_name,
                profile.output_hostapi,
            )
            if (
                resolved_device_id is not None
                and manager.set_output_device(resolved_device_id)
                and resolved_device_id != profile.output_device_id
            ):
                save_profile_device(self.profile_manager, profile, manager, resolved_device_id)

            manager.volume = profile.volume
            self._audio_manager = manager
        return self._audio_manager

    @property
    def soundboard(self) -> Soundboard:
        """Return a Soundboard initialized with shared managers and profile sound paths."""
        if self._soundboard is None:
            from muc.soundboard import Soundboard

            profile = self.profile_manager.get_active_profile()
            self._soundboard = Soundboard(
                self.audio_manager,
                console=self.console,
                metadata_manager=self.metadata_manager,
                hotkey_manager=self.hotkey_manager,
                sounds_dirs=profile.get_sounds_paths(),
            )
        return self._soundboard

    def reset_runtime(self) -> None:
        """Stop active audio/hotkeys and clear runtime managers so they reload from the active profile."""
        if self._soundboard is not None:
            self._soundboard.stop_listening()
            self._soundboard.metadata.flush()
        if self._audio_manager is not None:
            self._audio_manager.stop_audio()
        if self._ptt_manager is not None:
            self._ptt_manager.release()
        self._audio_manager = None
        self._soundboard = None
        self._hotkey_manager = None
        self._ptt_manager = None


def get_app_context(ctx: click.Context) -> AppContext:
    """Retrieve or lazily create the ``AppContext`` stored on a Click context."""
    if isinstance(ctx.obj, AppContext):
        return ctx.obj
    app = AppContext()
    ctx.obj = app
    return app


class MUCRichGroup(click.RichGroup):
    """RichGroup that handles MUCError consistently across CLI and CliRunner invocations."""

    def invoke(self, ctx: click.Context) -> Any:  # noqa: ANN401
        """Invoke command and render MUCError cleanly before exiting."""
        try:
            return super().invoke(ctx)
        except MUCError as e:
            app = ctx.obj if isinstance(ctx.obj, AppContext) else None
            out = app.console if app is not None else Console()
            out.print(f"\n[red]✗[/red] {e.message}")
            if e.suggestion:
                out.print(f"[dim]💡 {e.suggestion}[/dim]")
            out.print(f"\n[dim]Error code: E{e.code} | Run with --debug for more details[/dim]")
            ctx.exit(1)

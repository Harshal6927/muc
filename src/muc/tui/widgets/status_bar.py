"""Top status bar widget for MUC Soundboard TUI."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.message import Message
from textual.widgets import Button, Static

from muc.push_to_talk import format_ptt_key


class StatusBar(Horizontal):
    """Compact status bar showing profile, device, volume, playback, and listener state."""

    class StopRequested(Message):
        """Posted when the user clicks the Stop button."""

    class VolumeDeltaRequested(Message):
        """Posted when the user clicks Vol - or Vol +."""

        def __init__(self, delta: float) -> None:
            super().__init__()
            self.delta = delta

    class ListenToggleRequested(Message):
        """Posted when the user clicks the Listen toggle button."""

    class PttToggleRequested(Message):
        """Posted when the user clicks the PTT toggle button."""

    def compose(self) -> ComposeResult:
        """Compose status readout and quick-action buttons."""
        yield Static("Loading...", id="status-info")
        with Horizontal(id="status-actions"):
            yield Button("⏹ Stop", id="btn-status-stop", variant="warning")
            yield Button("Vol -", id="btn-status-vol-down")
            yield Button("Vol +", id="btn-status-vol-up")
            yield Button("🎙 PTT", id="btn-status-ptt")
            yield Button("🎧 Listen", id="btn-status-listen", variant="primary")

    def refresh_status(
        self,
        *,
        profile_name: str,
        device_name: str,
        volume: float,
        is_playing: bool,
        current_sound: str | None,
        is_listening: bool,
        sound_count: int,
        hotkey_count: int,
        ptt_enabled: bool = False,
        ptt_key: str | None = None,
    ) -> None:
        """Update the status bar text and listener/PTT button state."""
        vol_pct = int(round(volume * 100))
        filled = max(0, min(10, int(round(volume * 10))))
        vol_bar = f"{'█' * filled}{'░' * (10 - filled)} {vol_pct}%"

        if is_playing and current_sound:
            play_str = f"[green]▶ Playing: {current_sound}[/green]"
        elif is_playing:
            play_str = "[green]▶ Playing[/green]"
        else:
            play_str = "[dim]● Ready[/dim]"

        short_device = device_name[:27] + "…" if len(device_name) > 28 else device_name
        line1 = f"[bold cyan]{profile_name}[/bold cyan] │ Device: [cyan]{short_device}[/cyan] │ Vol: {vol_bar}"
        listen_str = "[bold green]🎧 Listening[/bold green]" if is_listening else "[dim]○ Listener off[/dim]"
        if ptt_enabled and ptt_key:
            ptt_str = f"[bold green]🎙 PTT: {format_ptt_key(ptt_key)}[/bold green]"
        elif ptt_key:
            ptt_str = f"[dim]🎙 PTT Off ({format_ptt_key(ptt_key)})[/dim]"
        else:
            ptt_str = "[dim]🎙 PTT Off[/dim]"
        line2 = f"{play_str} │ {listen_str} │ {ptt_str} │ [dim]{hotkey_count} hotkeys · {sound_count} sounds[/dim]"
        self.query_one("#status-info", Static).update(f"{line1}\n{line2}")

        ptt_btn = self.query_one("#btn-status-ptt", Button)
        if ptt_enabled:
            ptt_btn.label = "🎙 PTT On"
            ptt_btn.variant = "success"
        else:
            ptt_btn.label = "🎙 PTT"
            ptt_btn.variant = "default"

        listen_btn = self.query_one("#btn-status-listen", Button)
        if is_listening:
            listen_btn.label = "⏹ Listening"
            listen_btn.variant = "success"
        else:
            listen_btn.label = "🎧 Listen"
            listen_btn.variant = "primary"

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Forward quick-action button clicks as messages."""
        btn_id = event.button.id
        if btn_id == "btn-status-stop":
            self.post_message(self.StopRequested())
        elif btn_id == "btn-status-vol-down":
            self.post_message(self.VolumeDeltaRequested(-0.05))
        elif btn_id == "btn-status-vol-up":
            self.post_message(self.VolumeDeltaRequested(0.05))
        elif btn_id == "btn-status-ptt":
            self.post_message(self.PttToggleRequested())
        elif btn_id == "btn-status-listen":
            self.post_message(self.ListenToggleRequested())

"""Reusable modal dialogs for MUC Soundboard TUI."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Select, Static

if TYPE_CHECKING:
    from pathlib import Path

    from muc.metadata import SoundMetadata
    from muc.validators import AudioFileInfo


class ConfirmModal(ModalScreen[bool]):
    """Simple Yes/No confirmation modal."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, message: str) -> None:
        super().__init__()
        self._title = title
        self._message = message

    def compose(self) -> ComposeResult:
        """Compose confirmation dialog."""
        with Vertical(classes="modal-dialog"):
            yield Label(self._title, classes="modal-title")
            yield Static(self._message, classes="modal-body")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel", id="btn-cancel")
                yield Button("Confirm", id="btn-confirm", variant="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle button clicks."""
        self.dismiss(event.button.id == "btn-confirm")

    def action_cancel(self) -> None:
        """Dismiss with False."""
        self.dismiss(False)


class SoundInfoModal(ModalScreen[None]):
    """Modal displaying detailed audio file & metadata information."""

    BINDINGS = [Binding("escape", "close_modal", "Close")]

    def __init__(
        self,
        sound_name: str,
        audio_path: Path,
        metadata: SoundMetadata,
        file_info: AudioFileInfo | None,
        on_preview: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self._sound_name = sound_name
        self._audio_path = audio_path
        self._metadata = metadata
        self._file_info = file_info
        self._on_preview = on_preview

    def compose(self) -> ComposeResult:
        """Compose sound details dialog."""
        file_size = self._audio_path.stat().st_size if self._audio_path.exists() else 0
        size_str = f"{file_size / (1024 * 1024):.1f} MB" if file_size > 1024 * 1024 else f"{file_size / 1024:.1f} KB"

        if self._file_info and self._file_info.is_valid:
            mins = int(self._file_info.duration // 60)
            secs = self._file_info.duration % 60
            dur_str = f"{mins}:{secs:05.2f}"
            ch_str = f"{self._file_info.channels} ({'Stereo' if self._file_info.channels >= 2 else 'Mono'})"
            spec_lines = (
                f"Format: {self._file_info.format}\n"
                f"Duration: {dur_str}\n"
                f"Sample Rate: {self._file_info.sample_rate} Hz\n"
                f"Channels: {ch_str}"
            )
        else:
            spec_lines = f"File info unavailable ({self._file_info.error if self._file_info else 'error'})"

        last_played = self._metadata.last_played.strftime("%Y-%m-%d %H:%M") if self._metadata.last_played else "Never"
        tags_str = ", ".join(self._metadata.tags) if self._metadata.tags else "None"

        body = (
            f"[bold]Path:[/bold] {self._audio_path}\n"
            f"[bold]Size:[/bold] {size_str}\n"
            f"{spec_lines}\n\n"
            f"[bold]Tags:[/bold] {tags_str}\n"
            f"[bold]Sound Volume:[/bold] {int(self._metadata.volume * 100)}%\n"
            f"[bold]Favorite:[/bold] {'Yes ★' if self._metadata.favorite else 'No'}\n"
            f"[bold]Play Count:[/bold] {self._metadata.play_count}\n"
            f"[bold]Last Played:[/bold] {last_played}"
        )

        with Vertical(classes="modal-dialog"):
            yield Label(f"Sound Info: {self._sound_name}", classes="modal-title")
            yield Static(body, classes="modal-body")
            with Horizontal(classes="modal-buttons"):
                if self._on_preview is not None:
                    yield Button("▶ Preview (3s)", id="btn-preview", variant="primary")
                yield Button("Close", id="btn-close")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Preview or Close."""
        if event.button.id == "btn-preview" and self._on_preview is not None:
            self._on_preview(self._sound_name)
        else:
            self.dismiss(None)

    def action_close_modal(self) -> None:
        """Close the modal."""
        self.dismiss(None)


class EditTagsModal(ModalScreen[list[str] | None]):
    """Modal for editing comma-separated tags for a sound."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, sound_name: str, current_tags: list[str]) -> None:
        super().__init__()
        self._sound_name = sound_name
        self._current_tags = current_tags

    def compose(self) -> ComposeResult:
        """Compose tag editor dialog."""
        with Vertical(classes="modal-dialog"):
            yield Label(f"Edit Tags: {self._sound_name}", classes="modal-title")
            yield Static("Enter comma-separated tags:", classes="modal-body")
            yield Input(
                value=", ".join(self._current_tags),
                placeholder="meme, loud, effect",
                id="input-tags",
            )
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel", id="btn-cancel")
                yield Button("Save", id="btn-save", variant="primary")

    def on_mount(self) -> None:
        """Focus the tags input."""
        self.query_one("#input-tags", Input).focus()

    def _submit(self) -> None:
        raw = self.query_one("#input-tags", Input).value
        tags = [t.strip().lower() for t in raw.split(",") if t.strip()]
        self.dismiss(tags)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Submit on Enter."""
        self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Save or Cancel."""
        if event.button.id == "btn-save":
            self._submit()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        """Cancel modal."""
        self.dismiss(None)


class SoundVolumeModal(ModalScreen[float | None]):
    """Modal for setting per-sound volume (0% to 200%)."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, sound_name: str, current_volume: float) -> None:
        super().__init__()
        self._sound_name = sound_name
        self._current_volume = current_volume

    def compose(self) -> ComposeResult:
        """Compose volume editor dialog."""
        with Vertical(classes="modal-dialog"):
            yield Label(f"Sound Volume: {self._sound_name}", classes="modal-title")
            yield Static("Enter volume percentage (0 - 200):", classes="modal-body")
            yield Input(
                value=str(int(round(self._current_volume * 100))),
                placeholder="100",
                id="input-volume",
            )
            yield Static("", id="volume-error", classes="status-error")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel", id="btn-cancel")
                yield Button("Save", id="btn-save", variant="primary")

    def on_mount(self) -> None:
        """Focus the volume input."""
        self.query_one("#input-volume", Input).focus()

    def _submit(self) -> None:
        raw = self.query_one("#input-volume", Input).value.strip().rstrip("%")
        try:
            pct = float(raw)
        except ValueError:
            self.query_one("#volume-error", Static).update("Please enter a valid number (0 - 200).")
            return
        if pct < 0 or pct > 200:
            self.query_one("#volume-error", Static).update("Volume must be between 0 and 200%.")
            return
        self.dismiss(pct / 100.0)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Submit on Enter."""
        self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Save or Cancel."""
        if event.button.id == "btn-save":
            self._submit()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        """Cancel modal."""
        self.dismiss(None)


class BindHotkeyModal(ModalScreen[tuple[str, str] | None]):
    """Modal for binding a hotkey string to a sound."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(
        self,
        sound_names: list[str],
        validator: Callable[[str], str | None],
        initial_sound: str | None = None,
    ) -> None:
        super().__init__()
        self._sound_names = sorted(sound_names)
        self._validator = validator
        self._initial_sound = initial_sound

    def compose(self) -> ComposeResult:
        """Compose hotkey binding dialog."""
        options = [(name, name) for name in self._sound_names]
        if self._initial_sound in self._sound_names:
            initial: object = self._initial_sound
        elif self._sound_names:
            initial = self._sound_names[0]
        else:
            initial = Select.BLANK

        with Vertical(classes="modal-dialog"):
            yield Label("Bind Custom Hotkey", classes="modal-title")
            yield Static("Hotkey (e.g., f1, <ctrl>+<shift>+a, <alt>+1):", classes="modal-body")
            yield Input(placeholder="f1 or <ctrl>+<shift>+a", id="input-hotkey")
            yield Static("Sound:", classes="modal-body")
            yield Select(options, value=initial, id="select-sound", allow_blank=True)
            yield Static("", id="hotkey-error", classes="status-error")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel", id="btn-cancel")
                yield Button("Bind", id="btn-bind", variant="primary")

    def on_mount(self) -> None:
        """Focus hotkey input."""
        self.query_one("#input-hotkey", Input).focus()

    def _submit(self) -> None:
        raw_key = self.query_one("#input-hotkey", Input).value.strip()
        normalized = self._validator(raw_key)
        if not normalized:
            self.query_one("#hotkey-error", Static).update("Invalid hotkey format.")
            return
        selected = self.query_one("#select-sound", Select).value
        if selected is Select.BLANK or not isinstance(selected, str):
            self.query_one("#hotkey-error", Static).update("Please select a sound.")
            return
        self.dismiss((normalized, selected))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Submit on Enter."""
        self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Bind or Cancel."""
        if event.button.id == "btn-bind":
            self._submit()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        """Cancel modal."""
        self.dismiss(None)


class CreateProfileModal(ModalScreen[dict[str, str] | None]):
    """Modal for creating a new configuration profile."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, existing_profiles: list[str]) -> None:
        super().__init__()
        self._existing_profiles = sorted(existing_profiles)

    def compose(self) -> ComposeResult:
        """Compose profile creation dialog."""
        copy_options: list[tuple[str, str]] = [("(None - Fresh defaults)", "")]
        copy_options.extend((name, name) for name in self._existing_profiles)

        with Vertical(classes="modal-dialog"):
            yield Label("Create New Profile", classes="modal-title")
            yield Input(placeholder="Profile name (e.g., cs2)", id="input-profile-name")
            yield Input(placeholder="Display name (optional)", id="input-profile-display")
            yield Input(placeholder="Description (optional)", id="input-profile-desc")
            yield Static("Copy settings from:", classes="modal-body")
            yield Select(copy_options, value="", id="select-copy-from", allow_blank=False)
            yield Static("", id="profile-error", classes="status-error")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel", id="btn-cancel")
                yield Button("Create", id="btn-create", variant="primary")

    def on_mount(self) -> None:
        """Focus profile name input."""
        self.query_one("#input-profile-name", Input).focus()

    def _submit(self) -> None:
        name = self.query_one("#input-profile-name", Input).value.strip()
        if not name:
            self.query_one("#profile-error", Static).update("Profile name cannot be empty.")
            return
        display = self.query_one("#input-profile-display", Input).value.strip()
        desc = self.query_one("#input-profile-desc", Input).value.strip()
        copy_from_val = self.query_one("#select-copy-from", Select).value
        copy_from = str(copy_from_val) if copy_from_val and copy_from_val is not Select.BLANK else ""
        self.dismiss(
            {
                "name": name,
                "display_name": display,
                "description": desc,
                "copy_from": copy_from,
            },
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Create or Cancel."""
        if event.button.id == "btn-create":
            self._submit()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        """Cancel modal."""
        self.dismiss(None)


class SavePlaylistModal(ModalScreen[str | None]):
    """Modal for naming a playlist when saving the current queue."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def compose(self) -> ComposeResult:
        """Compose save playlist dialog."""
        with Vertical(classes="modal-dialog"):
            yield Label("Save Queue as Playlist", classes="modal-title")
            yield Input(placeholder="Playlist name (e.g., gaming)", id="input-playlist-name")
            yield Static("", id="playlist-error", classes="status-error")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel", id="btn-cancel")
                yield Button("Save", id="btn-save", variant="primary")

    def on_mount(self) -> None:
        """Focus playlist name input."""
        self.query_one("#input-playlist-name", Input).focus()

    def _submit(self) -> None:
        name = self.query_one("#input-playlist-name", Input).value.strip()
        if not name:
            self.query_one("#playlist-error", Static).update("Playlist name cannot be empty.")
            return
        self.dismiss(name)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Submit on Enter."""
        self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Save or Cancel."""
        if event.button.id == "btn-save":
            self._submit()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        """Cancel modal."""
        self.dismiss(None)


class AddDirectoryModal(ModalScreen[tuple[str, bool] | None]):
    """Modal for adding a sounds directory."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def compose(self) -> ComposeResult:
        """Compose add directory dialog."""
        with Vertical(classes="modal-dialog"):
            yield Label("Add Sounds Directory", classes="modal-title")
            yield Input(placeholder="Path to sounds directory", id="input-dir-path")
            yield Checkbox("Create directory if it does not exist", value=True, id="chk-create-dir")
            yield Static("", id="dir-error", classes="status-error")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel", id="btn-cancel")
                yield Button("Add", id="btn-add", variant="primary")

    def on_mount(self) -> None:
        """Focus directory path input."""
        self.query_one("#input-dir-path", Input).focus()

    def _submit(self) -> None:
        path_str = self.query_one("#input-dir-path", Input).value.strip()
        if not path_str:
            self.query_one("#dir-error", Static).update("Directory path cannot be empty.")
            return
        create_if_missing = self.query_one("#chk-create-dir", Checkbox).value
        self.dismiss((path_str, create_if_missing))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Submit on Enter."""
        self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Add or Cancel."""
        if event.button.id == "btn-add":
            self._submit()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        """Cancel modal."""
        self.dismiss(None)

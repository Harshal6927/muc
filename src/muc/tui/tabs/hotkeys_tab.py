"""Hotkey bindings and listener tab for MUC Soundboard TUI."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Container, Horizontal
from textual.widgets import Button, DataTable, Input, Label, Select, Static

from muc.tui.screens.modals import BindHotkeyModal, ConfirmModal

if TYPE_CHECKING:
    from muc.tui.app import MUCApp


class HotkeysTab(Container):
    """Manage custom/default hotkey bindings and global hotkey listener."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self._row_hotkeys: list[str] = []

    @property
    def muc_app(self) -> MUCApp:
        """Return the typed MUCApp instance."""
        return cast("MUCApp", self.app)

    def compose(self) -> ComposeResult:
        """Compose listener controls, mode selector, and bindings table."""
        with Horizontal(classes="toolbar"):
            yield Button("▶ Start Listening", id="btn-hk-listen", variant="primary")
            yield Label("Mode:")
            yield Select(
                [("Merged (Default + Custom)", "merged"), ("Default (F1-F10)", "default"), ("Custom Only", "custom")],
                value="merged",
                id="select-hk-mode",
                allow_blank=False,
            )
            yield Label("Quit key:")
            yield Input(value="<ctrl>+<shift>+q", placeholder="Quit hotkey", id="input-quit-key")
        yield DataTable(id="hotkeys-table", cursor_type="row")
        yield Static("", id="hotkeys-hint", classes="hint-text")
        with Horizontal(classes="action-bar"):
            yield Button("+ Bind Hotkey", id="btn-hk-bind", variant="primary")
            yield Button("Unbind Selected", id="btn-hk-unbind")
            yield Button("Reset Custom", id="btn-hk-reset", variant="error")

    def on_mount(self) -> None:
        """Initialize table columns and populate bindings."""
        table = self.query_one("#hotkeys-table", DataTable)
        table.add_columns("Hotkey", "Sound Name", "Source")
        self.refresh_data()

    def refresh_data(self) -> None:
        """Sync mode selector, listener button, and hotkey table."""
        sb = self.muc_app.soundboard
        hm = self.muc_app.hotkey_manager
        profile = self.muc_app.profile_manager.get_active_profile()

        mode_select = self.query_one("#select-hk-mode", Select)
        if mode_select.value != profile.hotkey_mode:
            mode_select.value = profile.hotkey_mode

        listen_btn = self.query_one("#btn-hk-listen", Button)
        if self.muc_app.is_listening:
            listen_btn.label = "⏹ Stop Listening"
            listen_btn.variant = "success"
        else:
            listen_btn.label = "▶ Start Listening"
            listen_btn.variant = "primary"

        custom_bindings = hm.get_all_bindings()
        table = self.query_one("#hotkeys-table", DataTable)
        table.clear()

        sorted_keys = sorted(sb.hotkeys.keys())
        self._row_hotkeys = sorted_keys
        for key in sorted_keys:
            sound_name = sb.hotkeys[key]
            source = Text("Custom", style="bold magenta") if key in custom_bindings else Text("Default", style="dim")
            table.add_row(key.upper(), sound_name, source, key=key)

        hint = self.query_one("#hotkeys-hint", Static)
        hint.update(f"{len(sorted_keys)} active hotkey(s) ({len(custom_bindings)} custom)")

    def _selected_hotkey(self) -> str | None:
        table = self.query_one("#hotkeys-table", DataTable)
        if not self._row_hotkeys or table.cursor_row < 0 or table.cursor_row >= len(self._row_hotkeys):
            return None
        return self._row_hotkeys[table.cursor_row]

    def get_quit_key(self) -> str:
        """Return the configured quit hotkey string."""
        return self.query_one("#input-quit-key", Input).value.strip() or "<ctrl>+<shift>+q"

    def on_select_changed(self, event: Select.Changed) -> None:
        """Persist hotkey mode change and re-setup bindings."""
        if event.select.id != "select-hk-mode" or not isinstance(event.value, str):
            return
        pm = self.muc_app.profile_manager
        profile = pm.get_active_profile()
        if profile.hotkey_mode == event.value:
            return
        profile.hotkey_mode = event.value
        pm.save_profile(profile)
        self.muc_app.soundboard.hotkeys.clear()
        self.muc_app.soundboard.setup_hotkeys(mode=event.value)
        if self.muc_app.is_listening:
            self.muc_app.stop_listening()
            self.muc_app.start_listening(self.get_quit_key())
        self.refresh_data()
        self.muc_app.refresh_all_tabs()
        self.muc_app.refresh_status_bar()
        self.muc_app.notify(f"Hotkey mode set to '{event.value}'.")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle hotkey tab buttons."""
        btn_id = event.button.id
        if btn_id == "btn-hk-listen":
            if self.muc_app.is_listening:
                self.muc_app.stop_listening()
            else:
                self.muc_app.start_listening(self.get_quit_key())
            self.refresh_data()
        elif btn_id == "btn-hk-bind":
            if not self.muc_app.soundboard.sounds:
                self.muc_app.notify("No sounds available to bind.", severity="warning")
                return

            def on_bind(result: tuple[str, str] | None) -> None:
                if result is None:
                    return
                hotkey, sound_name = result
                self.muc_app.hotkey_manager.bind(hotkey, sound_name)
                self.muc_app.soundboard.hotkeys.clear()
                self.muc_app.soundboard.setup_hotkeys()
                self.muc_app.refresh_all_tabs()
                self.muc_app.refresh_status_bar()
                self.muc_app.notify(f"Bound {hotkey.upper()} → {sound_name}")

            self.muc_app.push_screen(
                BindHotkeyModal(
                    list(self.muc_app.soundboard.sounds.keys()),
                    self.muc_app.hotkey_manager.normalize_hotkey,
                ),
                on_bind,
            )
        elif btn_id == "btn-hk-unbind":
            key = self._selected_hotkey()
            if not key:
                self.muc_app.notify("Select a hotkey row first.", severity="warning")
                return
            if self.muc_app.hotkey_manager.unbind(key):
                self.muc_app.soundboard.hotkeys.clear()
                self.muc_app.soundboard.setup_hotkeys()
                self.muc_app.refresh_all_tabs()
                self.muc_app.refresh_status_bar()
                self.muc_app.notify(f"Unbound {key.upper()}.")
            else:
                self.muc_app.notify(
                    "Default F-key bindings cannot be unbound directly; switch mode to 'custom'.", severity="warning"
                )
        elif btn_id == "btn-hk-reset":

            def on_confirm(confirmed: bool | None) -> None:
                if not confirmed:
                    return
                count = self.muc_app.hotkey_manager.clear_all()
                self.muc_app.soundboard.hotkeys.clear()
                self.muc_app.soundboard.setup_hotkeys()
                self.muc_app.refresh_all_tabs()
                self.muc_app.refresh_status_bar()
                self.muc_app.notify(f"Cleared {count} custom hotkey binding(s).")

            self.muc_app.push_screen(
                ConfirmModal("Reset Custom Hotkeys", "Clear all custom hotkey bindings for this profile?"),
                on_confirm,
            )

"""Queue and playlists management tab for MUC Soundboard TUI."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, cast

from textual import work
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.widgets import Button, DataTable, Label, Static

from muc.tui.screens.modals import ConfirmModal, SavePlaylistModal

if TYPE_CHECKING:
    from muc.tui.app import MUCApp


class QueueTab(Container):
    """Manage playback queue and saved playlists."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self._queue_items: list[str] = []
        self._playlist_names: list[str] = []
        self._stop_queue_event = threading.Event()

    @property
    def muc_app(self) -> MUCApp:
        """Return the typed MUCApp instance."""
        return cast("MUCApp", self.app)

    def compose(self) -> ComposeResult:
        """Compose playback toolbar and split Queue and Saved Playlists panes."""
        with Horizontal(classes="toolbar"):
            yield Button("▶ Play Queue", id="btn-queue-play", variant="primary")
            yield Button("⏹ Stop", id="btn-queue-stop", variant="warning")
            yield Button("⏭ Skip", id="btn-queue-skip")
            yield Button("🔀 Shuffle", id="btn-queue-shuffle")
        with Horizontal(classes="split-panes"):
            with Vertical(classes="split-left"):
                yield Label("Playback Queue", classes="pane-title")
                yield DataTable(id="queue-table", cursor_type="row")
                yield Static("", id="queue-hint", classes="pane-hint")
                with Horizontal(classes="action-bar"):
                    yield Button("Remove", id="btn-queue-remove")
                    yield Button("Clear", id="btn-queue-clear")
                    yield Button("💾 Save Playlist", id="btn-queue-save")
            with Vertical(classes="split-right"):
                yield Label("Saved Playlists", classes="pane-title")
                yield DataTable(id="playlists-table", cursor_type="row")
                yield Static("", id="playlists-hint", classes="pane-hint")
                with Horizontal(classes="action-bar"):
                    yield Button("Load (Replace)", id="btn-pl-load", variant="primary")
                    yield Button("Append", id="btn-pl-append")
                    yield Button("Delete", id="btn-pl-delete", variant="error")

    def on_mount(self) -> None:
        """Initialize table columns and load data."""
        self.query_one("#queue-table", DataTable).add_columns("#", "Sound Name")
        self.query_one("#playlists-table", DataTable).add_columns("Playlist", "Sounds")
        self.refresh_data()

    def refresh_data(self) -> None:
        """Refresh queue and playlist tables from QueueManager."""
        qm = self.muc_app.queue_manager

        queue_table = self.query_one("#queue-table", DataTable)
        queue_table.clear()
        self._queue_items = qm.peek()
        for idx, name in enumerate(self._queue_items, 1):
            queue_table.add_row(str(idx), name)

        pl_table = self.query_one("#playlists-table", DataTable)
        pl_table.clear()
        playlists = qm.list_playlists()
        self._playlist_names = sorted(playlists.keys())
        for pl_name in self._playlist_names:
            pl_table.add_row(pl_name, str(playlists[pl_name]), key=pl_name)

        queue_hint = self.query_one("#queue-hint", Static)
        if self._queue_items:
            queue_hint.update(f"{len(self._queue_items)} sound(s) queued")
        else:
            queue_hint.update("Queue is empty — add sounds from the Sounds tab with + Queue.")

        pl_hint = self.query_one("#playlists-hint", Static)
        if self._playlist_names:
            pl_hint.update(f"{len(self._playlist_names)} playlist(s)")
        else:
            pl_hint.update("No saved playlists — build a queue, then Save Playlist.")

    def _selected_queue_sound(self) -> str | None:
        table = self.query_one("#queue-table", DataTable)
        if not self._queue_items or table.cursor_row < 0 or table.cursor_row >= len(self._queue_items):
            return None
        return self._queue_items[table.cursor_row]

    def _selected_playlist(self) -> str | None:
        table = self.query_one("#playlists-table", DataTable)
        if not self._playlist_names or table.cursor_row < 0 or table.cursor_row >= len(self._playlist_names):
            return None
        return self._playlist_names[table.cursor_row]

    def stop_queue_playback(self) -> None:
        """Signal the queue playback worker to stop."""
        self._stop_queue_event.set()
        self.muc_app.soundboard.stop_sound()

    @work(thread=True, exclusive=True)
    def _play_queue_worker(self) -> None:
        """Play queued sounds sequentially in a background thread."""
        self._stop_queue_event.clear()
        qm = self.muc_app.queue_manager
        sb = self.muc_app.soundboard

        while not self._stop_queue_event.is_set():
            sound_name = qm.next()
            if sound_name is None:
                break
            if self.muc_app.is_running:
                self.muc_app.call_from_thread(self._on_queue_item_started, sound_name)
            sb.play_sound(sound_name, blocking=True)

        if self.muc_app.is_running:
            self.muc_app.call_from_thread(self._on_queue_finished)

    def _on_queue_item_started(self, sound_name: str) -> None:
        self.muc_app.set_current_sound(sound_name)
        self.refresh_data()
        self.muc_app.refresh_status_bar()

    def _on_queue_finished(self) -> None:
        self.refresh_data()
        self.muc_app.refresh_status_bar()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle queue and playlist actions."""
        btn_id = event.button.id
        qm = self.muc_app.queue_manager

        if btn_id == "btn-queue-play":
            if qm.is_empty():
                self.muc_app.notify("Queue is empty.", severity="warning")
                return
            self._play_queue_worker()
        elif btn_id == "btn-queue-stop":
            self.stop_queue_playback()
            self.muc_app.refresh_status_bar()
        elif btn_id == "btn-queue-skip":
            skipped = qm.next()
            self.refresh_data()
            if skipped:
                self.muc_app.notify(f"Skipped '{skipped}'.")
            else:
                self.muc_app.notify("Queue is empty.", severity="warning")
        elif btn_id == "btn-queue-shuffle":
            if qm.is_empty():
                self.muc_app.notify("Queue is empty.", severity="warning")
                return
            qm.shuffle()
            self.refresh_data()
            self.muc_app.notify("Queue shuffled.")
        elif btn_id == "btn-queue-remove":
            sound = self._selected_queue_sound()
            if not sound:
                self.muc_app.notify("Select a queued sound first.", severity="warning")
                return
            removed = qm.remove(sound)
            self.refresh_data()
            self.muc_app.notify(f"Removed {removed} occurrence(s) of '{sound}'.")
        elif btn_id == "btn-queue-clear":
            count = qm.clear()
            self.refresh_data()
            self.muc_app.notify(f"Cleared {count} sound(s) from queue.")
        elif btn_id == "btn-queue-save":
            if qm.is_empty():
                self.muc_app.notify("Cannot save empty queue as playlist.", severity="warning")
                return

            def on_save(name: str | None) -> None:
                if name and qm.save_playlist(name):
                    self.refresh_data()
                    self.muc_app.notify(f"Saved playlist '{name}'.")

            self.muc_app.push_screen(SavePlaylistModal(), on_save)
        elif btn_id in ("btn-pl-load", "btn-pl-append"):
            pl_name = self._selected_playlist()
            if not pl_name:
                self.muc_app.notify("Select a playlist first.", severity="warning")
                return
            append = btn_id == "btn-pl-append"
            if qm.load_playlist(pl_name, append=append):
                self.refresh_data()
                verb = "Appended" if append else "Loaded"
                self.muc_app.notify(f"{verb} playlist '{pl_name}'.")
        elif btn_id == "btn-pl-delete":
            pl_name = self._selected_playlist()
            if not pl_name:
                self.muc_app.notify("Select a playlist first.", severity="warning")
                return

            def on_confirm(confirmed: bool | None) -> None:
                if confirmed and qm.delete_playlist(pl_name):
                    self.refresh_data()
                    self.muc_app.notify(f"Deleted playlist '{pl_name}'.")

            self.muc_app.push_screen(
                ConfirmModal("Delete Playlist", f"Delete saved playlist '{pl_name}'?"),
                on_confirm,
            )

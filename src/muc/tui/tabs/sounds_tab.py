"""Sounds library, search, and playback tab for MUC Soundboard TUI."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, cast

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Container, Horizontal
from textual.widgets import Button, DataTable, Input, Select, Static

from muc.search import search_sounds
from muc.tui.screens.modals import BindHotkeyModal, EditTagsModal, SoundInfoModal, SoundVolumeModal
from muc.validators import validate_audio_file_safe

if TYPE_CHECKING:
    from muc.tui.app import MUCApp


class SoundsTab(Container):
    """Browse, search, play, and manage sound library items."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self._row_sounds: list[str] = []
        self._filter_mode: str = "__all__"
        self._now_playing: str | None = None

    @property
    def muc_app(self) -> MUCApp:
        """Return the typed MUCApp instance."""
        return cast("MUCApp", self.app)

    def compose(self) -> ComposeResult:
        """Compose filter bar, sounds DataTable, and action bar."""
        with Horizontal(classes="toolbar"):
            yield Input(placeholder="Search sounds or tags... (/)", id="sound-search")
            yield Select(
                [("All Sounds", "__all__"), ("★ Favorites", "__favorites__")], value="__all__", id="sound-filter"
            )
            yield Button("↻ Rescan", id="btn-sounds-rescan")
        yield DataTable(id="sounds-table", cursor_type="row")
        yield Static("", id="sounds-empty-hint", classes="hint-text")
        with Horizontal(classes="action-bar"):
            yield Button("▶ Play", id="btn-sound-play", variant="primary")
            yield Button("⏹ Stop", id="btn-sound-stop", variant="warning")
            yield Button("★ Favorite", id="btn-sound-fav")
            yield Button("🏷 Tags", id="btn-sound-tags")
            yield Button("🔊 Volume", id="btn-sound-vol")
            yield Button("⌨ Bind", id="btn-sound-bind")
            yield Button("ℹ Info", id="btn-sound-info")
            yield Button("+ Queue", id="btn-sound-queue")

    def on_mount(self) -> None:
        """Configure table columns and populate initial rows."""
        table = self.query_one("#sounds-table", DataTable)
        table.add_column("★", key="fav", width=2)
        table.add_column("Sound Name", key="name", width=40)
        table.add_column("Hotkey", key="hotkey", width=16)
        table.add_column("Vol", key="vol", width=6)
        table.add_column("Tags", key="tags", width=30)
        table.add_column("Plays", key="plays", width=6)
        self.refresh_data()

    def set_now_playing(self, sound_name: str | None) -> None:
        """Highlight the currently playing sound row in the table."""
        if sound_name == self._now_playing:
            return
        prev = self._now_playing
        self._now_playing = sound_name
        table = self.query_one("#sounds-table", DataTable)
        if prev is not None:
            with contextlib.suppress(Exception):
                table.update_cell(prev, "name", prev)
        if sound_name is not None:
            with contextlib.suppress(Exception):
                table.update_cell(sound_name, "name", Text(f"▶ {sound_name}", style="bold green"))

    def refresh_data(self) -> None:
        """Refresh filter options and sound table rows from the soundboard."""
        sb = self.muc_app.soundboard
        meta_mgr = self.muc_app.metadata_manager

        # Update filter dropdown with available tags
        filter_select = self.query_one("#sound-filter", Select)
        tag_counts = meta_mgr.get_all_tags_with_counts()
        options: list[tuple[str, str]] = [
            ("All Sounds", "__all__"),
            ("★ Favorites", "__favorites__"),
        ]
        for tag_name in sorted(tag_counts):
            options.append((f"Tag: {tag_name} ({tag_counts[tag_name]})", f"tag:{tag_name}"))

        current_val = self._filter_mode
        valid_values = {v for _, v in options}
        if current_val not in valid_values:
            current_val = "__all__"
            self._filter_mode = "__all__"

        with filter_select.prevent(Select.Changed):
            filter_select.set_options(options)
            filter_select.value = current_val

        # Determine matching sound names
        query = self.query_one("#sound-search", Input).value.strip()
        all_names = sorted(sb.sounds.keys())

        if current_val == "__favorites__":
            favs = set(meta_mgr.get_favorites())
            all_names = [n for n in all_names if n in favs]
        elif current_val.startswith("tag:"):
            tag_name = current_val[4:]
            tagged = set(meta_mgr.get_sounds_by_tag(tag_name))
            all_names = [n for n in all_names if n in tagged]

        if query:
            subset = {n: sb.sounds[n] for n in all_names}
            tags_map = {n: meta_mgr.get_metadata(n).tags for n in all_names}
            results = search_sounds(query, subset, tags_map, limit=max(len(all_names), 10))
            display_names = [r.name for r in results]
        else:
            display_names = all_names

        sound_to_hotkey = {v: k for k, v in sb.hotkeys.items()}
        prev_selected = self.get_selected_sound()
        table = self.query_one("#sounds-table", DataTable)
        table.clear()
        self._row_sounds = display_names

        for name in display_names:
            meta = meta_mgr.get_metadata(name)
            fav_mark = "★" if meta.favorite else ""
            name_cell: str | Text = Text(f"▶ {name}", style="bold green") if name == self._now_playing else name
            hotkey = sound_to_hotkey.get(name)
            hotkey_str = hotkey.upper() if hotkey else "-"
            vol_str = f"{int(round(meta.volume * 100))}%"
            tags_str = ", ".join(meta.tags[:3]) if meta.tags else "-"
            if len(meta.tags) > 3:
                tags_str += "…"
            table.add_row(fav_mark, name_cell, hotkey_str, vol_str, tags_str, str(meta.play_count), key=name)

        if prev_selected is not None and prev_selected in display_names:
            table.move_cursor(row=display_names.index(prev_selected))

        hint = self.query_one("#sounds-empty-hint", Static)
        if not sb.sounds:
            hint.update(f"No sounds found in {sb.sounds_dir}. Add .wav/.mp3/.ogg/.flac files or configure directories.")
        elif not display_names:
            hint.update("No sounds match the current search or filter.")
        else:
            hint.update(f"Showing {len(display_names)} of {len(sb.sounds)} sound(s)  │  Enter to play")

    def get_selected_sound(self) -> str | None:
        """Return the currently highlighted sound name, if any."""
        table = self.query_one("#sounds-table", DataTable)
        if not self._row_sounds or table.cursor_row < 0 or table.cursor_row >= len(self._row_sounds):
            return None
        return self._row_sounds[table.cursor_row]

    def on_input_changed(self, event: Input.Changed) -> None:
        """Filter table live as the user types."""
        if event.input.id == "sound-search":
            self.refresh_data()

    def on_select_changed(self, event: Select.Changed) -> None:
        """Filter table when filter dropdown changes."""
        if event.select.id == "sound-filter" and isinstance(event.value, str):
            self._filter_mode = event.value
            self.refresh_data()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        """Play sound when a table row is activated (Enter / double click)."""
        if event.data_table.id == "sounds-table":
            sound = self.get_selected_sound()
            if sound:
                self.muc_app.play_sound(sound)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle action bar buttons."""
        btn_id = event.button.id
        if btn_id == "btn-sounds-rescan":
            self.muc_app.action_rescan_sounds()
            return
        if btn_id == "btn-sound-stop":
            self.muc_app.action_stop_audio()
            return

        sound = self.get_selected_sound()
        if not sound:
            self.muc_app.notify("Select a sound first.", severity="warning")
            return

        if btn_id == "btn-sound-play":
            self.muc_app.play_sound(sound)
        elif btn_id == "btn-sound-fav":
            is_fav = self.muc_app.metadata_manager.toggle_favorite(sound)
            self.refresh_data()
            state = "added to" if is_fav else "removed from"
            self.muc_app.notify(f"'{sound}' {state} favorites.")
        elif btn_id == "btn-sound-tags":
            self._open_tags_modal(sound)
        elif btn_id == "btn-sound-vol":
            self._open_volume_modal(sound)
        elif btn_id == "btn-sound-bind":
            self._open_bind_modal(sound)
        elif btn_id == "btn-sound-info":
            self._open_info_modal(sound)
        elif btn_id == "btn-sound-queue":
            self.muc_app.queue_manager.add(sound)
            self.muc_app.refresh_all_tabs()
            self.muc_app.notify(f"Added '{sound}' to queue.")

    def _open_tags_modal(self, sound: str) -> None:
        current = list(self.muc_app.metadata_manager.get_metadata(sound).tags)

        def on_done(new_tags: list[str] | None) -> None:
            if new_tags is None:
                return
            meta_mgr = self.muc_app.metadata_manager
            old_tags = set(meta_mgr.get_metadata(sound).tags)
            new_set = set(new_tags)
            to_remove = old_tags - new_set
            to_add = [t for t in new_tags if t not in old_tags]
            if to_remove:
                meta_mgr.remove_tags(sound, to_remove)
            if to_add:
                meta_mgr.add_tags(sound, to_add)
            self.refresh_data()
            self.muc_app.notify(f"Updated tags for '{sound}'.")

        self.muc_app.push_screen(EditTagsModal(sound, current), on_done)

    def _open_volume_modal(self, sound: str) -> None:
        current = self.muc_app.metadata_manager.get_metadata(sound).volume

        def on_done(new_vol: float | None) -> None:
            if new_vol is None:
                return
            self.muc_app.metadata_manager.set_volume(sound, new_vol)
            self.refresh_data()
            self.muc_app.notify(f"Set volume for '{sound}' to {int(round(new_vol * 100))}%.")

        self.muc_app.push_screen(SoundVolumeModal(sound, current), on_done)

    def _open_bind_modal(self, sound: str) -> None:
        def on_done(result: tuple[str, str] | None) -> None:
            if result is None:
                return
            hotkey, target_sound = result
            self.muc_app.hotkey_manager.bind(hotkey, target_sound)
            self.muc_app.soundboard.setup_hotkeys()
            self.muc_app.refresh_all_tabs()
            self.muc_app.refresh_status_bar()
            self.muc_app.notify(f"Bound {hotkey.upper()} → {target_sound}")

        self.muc_app.push_screen(
            BindHotkeyModal(
                list(self.muc_app.soundboard.sounds.keys()),
                self.muc_app.hotkey_manager.normalize_hotkey,
                initial_sound=sound,
            ),
            on_done,
        )

    def _open_info_modal(self, sound: str) -> None:
        audio_path = self.muc_app.soundboard.sounds[sound]
        meta = self.muc_app.metadata_manager.get_metadata(sound)
        file_info = validate_audio_file_safe(audio_path)

        def preview_fn(name: str) -> None:
            self.muc_app.soundboard.play_sound(name, blocking=False, max_duration=3.0)
            self.muc_app.refresh_status_bar()

        self.muc_app.push_screen(SoundInfoModal(sound, audio_path, meta, file_info, on_preview=preview_fn))

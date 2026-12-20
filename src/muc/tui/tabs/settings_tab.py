"""Settings tab (Devices & Volume, Profiles, Directories, Cache) for MUC Soundboard TUI."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.widgets import Button, DataTable, Input, Label, Static, TabbedContent, TabPane

from muc.context import save_profile_device
from muc.push_to_talk import format_ptt_key
from muc.sounds_directories import SoundsDirectoryManager
from muc.tui.screens.modals import AddDirectoryModal, ConfirmModal, CreateProfileModal

if TYPE_CHECKING:
    from muc.tui.app import MUCApp


class SettingsTab(Container):
    """Configure audio devices, master volume, profiles, directories, and audio cache."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self._device_ids: list[int] = []
        self._profile_names: list[str] = []
        self._dir_paths: list[str] = []

    @property
    def muc_app(self) -> MUCApp:
        """Return the typed MUCApp instance."""
        return cast("MUCApp", self.app)

    def compose(self) -> ComposeResult:
        """Compose sub-tabs for Devices & Volume, Profiles, Directories, and Cache."""
        with TabbedContent(id="settings-subtabs"):
            with TabPane("Devices & Volume", id="subtab-devices"):
                yield DataTable(id="devices-table", cursor_type="row")
                with Horizontal(classes="action-bar"):
                    yield Button("Set Output Device", id="btn-dev-set", variant="primary")
                    yield Button("Auto-Detect VB-Cable", id="btn-dev-vbcable")
                    yield Button("↻ Refresh", id="btn-dev-refresh")
                with Vertical(classes="form-grid"):
                    yield Label("Master Volume", classes="pane-title")
                    with Horizontal(classes="vol-row"):
                        yield Static("", id="master-vol-display")
                        yield Button("-10%", id="btn-vol-m10", compact=True)
                        yield Button("-5%", id="btn-vol-m5", compact=True)
                        yield Button("+5%", id="btn-vol-p5", compact=True)
                        yield Button("+10%", id="btn-vol-p10", compact=True)
                        yield Button("Mute", id="btn-vol-mute", variant="warning", compact=True)
                    with Horizontal(classes="vol-row"):
                        yield Label("Exact %:")
                        yield Input(value="100", placeholder="0-100", id="input-master-vol")
                        yield Button("Apply %", id="btn-vol-apply", variant="primary", compact=True)

            with TabPane("Profiles", id="subtab-profiles"):
                yield DataTable(id="profiles-table", cursor_type="row")
                with Horizontal(classes="action-bar"):
                    yield Button("Switch Profile", id="btn-prof-switch", variant="primary")
                    yield Button("+ Create", id="btn-prof-create")
                    yield Button("Set Default", id="btn-prof-default")
                    yield Button("Delete", id="btn-prof-delete", variant="error")

            with TabPane("Directories", id="subtab-dirs"):
                yield DataTable(id="dirs-table", cursor_type="row")
                yield Static("", id="dirs-conflicts", classes="hint-text")
                with Horizontal(classes="action-bar"):
                    yield Button("+ Add Directory", id="btn-dir-add", variant="primary")
                    yield Button("Remove Selected", id="btn-dir-remove", variant="error")
                    yield Button("↻ Rescan Library", id="btn-dir-rescan")

            with TabPane("Cache", id="subtab-cache"):
                yield Static("", id="cache-stats-box", classes="stats-box")
                with Horizontal(classes="form-row"):
                    yield Label("Max Size (MB):", classes="form-label")
                    yield Input(value="100", placeholder="100", id="input-cache-size")
                    yield Button("Set Size", id="btn-cache-size", variant="primary")
                with Horizontal(classes="action-bar"):
                    yield Button("Toggle Enable/Disable", id="btn-cache-toggle")
                    yield Button("Preload Hotkeys", id="btn-cache-preload-hk")
                    yield Button("Preload Favorites", id="btn-cache-preload-fav")
                    yield Button("Preload All", id="btn-cache-preload-all")
                    yield Button("Clear Cache", id="btn-cache-clear", variant="error")

            with TabPane("Push-to-Talk", id="subtab-ptt"):
                yield Static("", id="ptt-status-box", classes="stats-box")
                with Horizontal(classes="form-row"):
                    yield Label("PTT Key:", classes="form-label")
                    yield Input(value="", placeholder="e.g. v, caps_lock, lalt, space, f13", id="input-ptt-key")
                    yield Button("Set Key", id="btn-ptt-set", variant="primary")
                with Horizontal(classes="action-bar"):
                    yield Button("Enable PTT", id="btn-ptt-toggle", variant="primary")
                    yield Button("Clear Key", id="btn-ptt-clear", variant="error")
                yield Static(
                    "When enabled, MUC holds this keyboard key while audio plays and releases it when playback stops.\n"
                    "Supported single keys: a-z, 0-9, space, tab, caps_lock, lalt, ralt, lctrl, rctrl, lshift, rshift, "
                    "f1-f24, etc.",
                    id="ptt-hint",
                    classes="hint-text",
                )

    def on_mount(self) -> None:
        """Initialize tables and load settings data."""
        self.query_one("#devices-table", DataTable).add_columns("ID", "Device Name", "In", "Out", "Status")
        self.query_one("#profiles-table", DataTable).add_columns("Name", "Display Name", "Status", "Device", "Volume")
        self.query_one("#dirs-table", DataTable).add_columns("#", "Path", "Sounds", "Status")
        self.refresh_data()

    def refresh_data(self) -> None:
        """Refresh devices, volume, profiles, directories, and cache stats."""
        self._refresh_devices()
        self._refresh_volume()
        self._refresh_profiles()
        self._refresh_directories()
        self._refresh_cache()
        self._refresh_ptt()

    def _refresh_devices(self) -> None:
        am = self.muc_app.audio_manager
        table = self.query_one("#devices-table", DataTable)
        table.clear()
        self._device_ids = []
        try:
            devices = list(am.list_devices())
        except Exception:  # noqa: BLE001
            devices = []
        for idx, dev in enumerate(devices):
            self._device_ids.append(idx)
            is_selected = am.output_device_id == idx
            is_input_only = int(dev["max_output_channels"]) == 0
            status = Text("✓ Selected", style="bold green") if is_selected else Text("")
            dev_name = Text(str(dev["name"]), style="dim") if is_input_only else str(dev["name"])
            table.add_row(
                str(idx),
                dev_name,
                str(dev["max_input_channels"]),
                str(dev["max_output_channels"]),
                status,
                key=str(idx),
            )

    def _refresh_volume(self) -> None:
        vol = self.muc_app.audio_manager.volume
        pct = int(round(vol * 100))
        filled = max(0, min(20, int(round(vol * 20))))
        bar = f"[cyan]{'█' * filled}[/cyan][dim]{'░' * (20 - filled)}[/dim] [bold]{pct}%[/bold]"
        self.query_one("#master-vol-display", Static).update(bar)
        self.query_one("#input-master-vol", Input).value = str(pct)

    def _refresh_profiles(self) -> None:
        pm = self.muc_app.profile_manager
        active = pm.active_profile_name
        default = pm.default_profile_name
        table = self.query_one("#profiles-table", DataTable)
        table.clear()
        self._profile_names = sorted(pm.list_profiles())
        for name in self._profile_names:
            p = pm.get_profile(name)
            if p is None:
                continue
            status_parts: list[tuple[str, str]] = []
            if name == active:
                status_parts.append(("● Active", "bold green"))
            if name == default:
                if status_parts:
                    status_parts.append(("  ", ""))
                status_parts.append(("★ Default", "yellow"))
            status = Text.assemble(*status_parts) if status_parts else Text("-", style="dim")
            dev = str(p.output_device_id) if p.output_device_id is not None else "-"
            vol = f"{int(round(p.volume * 100))}%"
            table.add_row(name, p.display_name, status, dev, vol, key=name)

    def _refresh_directories(self) -> None:
        profile = self.muc_app.profile_manager.get_active_profile()
        paths = profile.get_sounds_paths()
        manager = SoundsDirectoryManager(paths)
        counts = manager.get_sound_counts()
        table = self.query_one("#dirs-table", DataTable)
        table.clear()
        self._dir_paths = [str(p) for p in paths]
        for idx, (path_obj, dir_resolved) in enumerate(zip(paths, manager.directories, strict=False), 1):
            exists = dir_resolved.exists()
            cnt = counts.get(dir_resolved, 0)
            status = Text("✓ OK", style="green") if exists else Text("✗ Not found", style="red")
            table.add_row(str(idx), str(path_obj), str(cnt), status)

        conflicts = manager.get_conflicts()
        conflict_widget = self.query_one("#dirs-conflicts", Static)
        if conflicts:
            names = ", ".join(sorted(conflicts.keys())[:5])
            suffix = "…" if len(conflicts) > 5 else ""
            conflict_widget.update(f"[yellow]⚠[/yellow] {len(conflicts)} sound name conflict(s): {names}{suffix}")
        else:
            conflict_widget.update("[green]✓[/green] No sound name conflicts across directories.")

    def _refresh_cache(self) -> None:
        am = self.muc_app.audio_manager
        profile = self.muc_app.profile_manager.get_active_profile()
        stats = am.cache_stats
        state = "Enabled" if am.cache_enabled else "Disabled"
        text = (
            f"[bold]Status:[/bold] {state}   "
            f"[bold]Entries:[/bold] {stats['entries']}   "
            f"[bold]Size:[/bold] {stats['size_mb']:.1f} / {stats['max_size_mb']:.1f} MB\n"
            f"[bold]Hits:[/bold] {stats['hits']}   "
            f"[bold]Misses:[/bold] {stats['misses']}   "
            f"[bold]Hit Rate:[/bold] {stats['hit_rate_percent']:.1f}%"
        )
        self.query_one("#cache-stats-box", Static).update(text)
        self.query_one("#input-cache-size", Input).value = str(profile.cache_size_mb)

    def _refresh_ptt(self) -> None:
        ptt = self.muc_app.ptt_manager
        state = "[bold green]Enabled[/bold green]" if ptt.enabled else "[dim]Disabled[/dim]"
        key_display = format_ptt_key(ptt.key)
        holding = "[bold green]Holding[/bold green]" if ptt.is_holding else "[dim]Idle[/dim]"
        text = f"[bold]Status:[/bold] {state}   [bold]Key:[/bold] {key_display}   [bold]State:[/bold] {holding}"
        self.query_one("#ptt-status-box", Static).update(text)

        toggle_btn = self.query_one("#btn-ptt-toggle", Button)
        if ptt.enabled:
            toggle_btn.label = "Disable PTT"
            toggle_btn.variant = "warning"
        else:
            toggle_btn.label = "Enable PTT"
            toggle_btn.variant = "primary"

        ptt_input = self.query_one("#input-ptt-key", Input)
        if not ptt_input.has_focus:
            ptt_input.value = ptt.key or ""

    def _selected_device_id(self) -> int | None:
        table = self.query_one("#devices-table", DataTable)
        if not self._device_ids or table.cursor_row < 0 or table.cursor_row >= len(self._device_ids):
            return None
        return self._device_ids[table.cursor_row]

    def _selected_profile_name(self) -> str | None:
        table = self.query_one("#profiles-table", DataTable)
        if not self._profile_names or table.cursor_row < 0 or table.cursor_row >= len(self._profile_names):
            return None
        return self._profile_names[table.cursor_row]

    def _selected_dir_path(self) -> str | None:
        table = self.query_one("#dirs-table", DataTable)
        if not self._dir_paths or table.cursor_row < 0 or table.cursor_row >= len(self._dir_paths):
            return None
        return self._dir_paths[table.cursor_row]

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Route settings button clicks to handlers."""
        btn_id = event.button.id or ""
        if btn_id.startswith("btn-dev-"):
            self._handle_device_button(btn_id)
        elif btn_id.startswith("btn-vol-"):
            self._handle_volume_button(btn_id)
        elif btn_id.startswith("btn-prof-"):
            self._handle_profile_button(btn_id)
        elif btn_id.startswith("btn-dir-"):
            self._handle_dir_button(btn_id)
        elif btn_id.startswith("btn-cache-"):
            self._handle_cache_button(btn_id)
        elif btn_id.startswith("btn-ptt-"):
            self._handle_ptt_button(btn_id)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Apply PTT key when Enter is pressed in the PTT key input."""
        if event.input.id == "input-ptt-key":
            self._handle_ptt_button("btn-ptt-set")

    def _handle_ptt_button(self, btn_id: str) -> None:
        if btn_id == "btn-ptt-set":
            raw_key = self.query_one("#input-ptt-key", Input).value
            if self.muc_app.set_ptt_key(raw_key):
                self._refresh_ptt()
                self.query_one("#input-ptt-key", Input).value = self.muc_app.ptt_manager.key or ""
        elif btn_id == "btn-ptt-toggle":
            self.muc_app.set_ptt_enabled(not self.muc_app.ptt_manager.enabled)
            self._refresh_ptt()
        elif btn_id == "btn-ptt-clear":
            self.muc_app.clear_ptt_key()
            self._refresh_ptt()
            self.query_one("#input-ptt-key", Input).value = ""

    def _handle_device_button(self, btn_id: str) -> None:
        am = self.muc_app.audio_manager
        pm = self.muc_app.profile_manager
        profile = pm.get_active_profile()

        if btn_id == "btn-dev-refresh":
            self._refresh_devices()
            self.muc_app.notify("Audio device list refreshed.")
        elif btn_id == "btn-dev-set":
            dev_id = self._selected_device_id()
            if dev_id is None:
                self.muc_app.notify("Select a device row first.", severity="warning")
                return
            if am.set_output_device(dev_id):
                save_profile_device(pm, profile, am, dev_id)
                self._refresh_devices()
                self.muc_app.refresh_status_bar()
                self.muc_app.notify(f"Output device set to ID {dev_id}.")
            else:
                self.muc_app.notify(f"Device ID {dev_id} is not a valid output device.", severity="error")
        elif btn_id == "btn-dev-vbcable":
            cable_id = am.find_virtual_cable()
            if cable_id is None:
                self.muc_app.notify("No virtual audio cable detected.", severity="warning")
                return
            if am.set_output_device(cable_id):
                save_profile_device(pm, profile, am, cable_id)
                self._refresh_devices()
                self.muc_app.refresh_status_bar()
                self.muc_app.notify(f"Selected virtual audio device (ID {cable_id}).")

    def _handle_volume_button(self, btn_id: str) -> None:
        current = self.muc_app.audio_manager.volume
        if btn_id == "btn-vol-m10":
            self.muc_app.set_master_volume(current - 0.10)
        elif btn_id == "btn-vol-m5":
            self.muc_app.set_master_volume(current - 0.05)
        elif btn_id == "btn-vol-p5":
            self.muc_app.set_master_volume(current + 0.05)
        elif btn_id == "btn-vol-p10":
            self.muc_app.set_master_volume(current + 0.10)
        elif btn_id == "btn-vol-mute":
            self.muc_app.set_master_volume(0.0)
        elif btn_id == "btn-vol-apply":
            raw = self.query_one("#input-master-vol", Input).value.strip().rstrip("%")
            try:
                pct = float(raw)
            except ValueError:
                self.muc_app.notify("Invalid volume percentage.", severity="error")
                return
            self.muc_app.set_master_volume(pct / 100.0)
        self._refresh_volume()
        self._refresh_profiles()

    def _handle_profile_button(self, btn_id: str) -> None:
        pm = self.muc_app.profile_manager
        if btn_id == "btn-prof-create":

            def on_create(data: dict[str, str] | None) -> None:
                if not data:
                    return
                try:
                    p = pm.create_profile(
                        name=data["name"],
                        display_name=data["display_name"],
                        description=data["description"],
                        copy_from=data["copy_from"] or None,
                    )
                    self._refresh_profiles()
                    self.muc_app.notify(f"Created profile '{p.name}'.")
                except ValueError as e:
                    self.muc_app.notify(str(e), severity="error")

            self.muc_app.push_screen(CreateProfileModal(pm.list_profiles()), on_create)
            return

        name = self._selected_profile_name()
        if not name:
            self.muc_app.notify("Select a profile first.", severity="warning")
            return

        if btn_id == "btn-prof-switch":
            if pm.switch_profile(name):
                self.muc_app.reload_runtime()
                self.muc_app.notify(f"Switched to profile '{name}'.")
        elif btn_id == "btn-prof-default":
            if pm.set_default_profile(name):
                self._refresh_profiles()
                self.muc_app.notify(f"Set '{name}' as default profile.")
        elif btn_id == "btn-prof-delete":

            def on_delete(confirmed: bool | None) -> None:
                if not confirmed:
                    return
                try:
                    was_active = pm.active_profile_name == name
                    if pm.delete_profile(name):
                        if was_active:
                            self.muc_app.reload_runtime()
                        else:
                            self._refresh_profiles()
                        self.muc_app.notify(f"Deleted profile '{name}'.")
                except ValueError as e:
                    self.muc_app.notify(str(e), severity="error")

            self.muc_app.push_screen(ConfirmModal("Delete Profile", f"Delete profile '{name}'?"), on_delete)

    def _handle_dir_button(self, btn_id: str) -> None:
        pm = self.muc_app.profile_manager
        profile = pm.get_active_profile()

        if btn_id == "btn-dir-rescan":
            self.muc_app.action_rescan_sounds()
            self._refresh_directories()
            return

        if btn_id == "btn-dir-add":

            def on_add(res: tuple[str, bool] | None) -> None:
                if res is None:
                    return
                path_str, create_missing = res
                path_obj = Path(path_str).expanduser().resolve()
                dirs = list(profile.sounds_dirs)
                if str(path_obj) in dirs:
                    self.muc_app.notify("Directory already configured.", severity="warning")
                    return
                if not path_obj.exists():
                    if create_missing:
                        path_obj.mkdir(parents=True, exist_ok=True)
                    else:
                        self.muc_app.notify("Directory does not exist.", severity="error")
                        return
                dirs.append(str(path_obj))
                profile.sounds_dirs = dirs
                pm.save_profile(profile)
                self.muc_app.reload_runtime()
                self.muc_app.notify(f"Added directory: {path_obj}")

            self.muc_app.push_screen(AddDirectoryModal(), on_add)
            return

        if btn_id == "btn-dir-remove":
            selected = self._selected_dir_path()
            if not selected:
                self.muc_app.notify("Select a directory row first.", severity="warning")
                return
            dirs = list(profile.sounds_dirs)
            target_resolved = str(Path(selected).resolve())
            if selected in dirs:
                dirs.remove(selected)
            elif target_resolved in dirs:
                dirs.remove(target_resolved)
            else:
                self.muc_app.notify("Directory cannot be removed (only default fallback active).", severity="warning")
                return
            profile.sounds_dirs = dirs
            pm.save_profile(profile)
            self.muc_app.reload_runtime()
            self.muc_app.notify(f"Removed directory: {selected}")

    def _handle_cache_button(self, btn_id: str) -> None:
        am = self.muc_app.audio_manager
        pm = self.muc_app.profile_manager
        profile = pm.get_active_profile()

        if btn_id == "btn-cache-toggle":
            new_state = not am.cache_enabled
            am.set_cache_enabled(new_state)
            profile.cache_enabled = new_state
            pm.save_profile(profile)
            self._refresh_cache()
            self.muc_app.notify(f"Audio cache {'enabled' if new_state else 'disabled'}.")
        elif btn_id == "btn-cache-clear":
            am.clear_cache()
            self._refresh_cache()
            self.muc_app.notify("Audio cache cleared.")
        elif btn_id == "btn-cache-size":
            raw = self.query_one("#input-cache-size", Input).value.strip()
            try:
                size_mb = int(raw)
            except ValueError:
                self.muc_app.notify("Enter a valid integer size in MB.", severity="error")
                return
            if size_mb < 1:
                self.muc_app.notify("Cache size must be at least 1 MB.", severity="error")
                return
            am.set_cache_size(size_mb)
            profile.cache_size_mb = size_mb
            pm.save_profile(profile)
            self._refresh_cache()
            self.muc_app.notify(f"Cache size set to {size_mb} MB.")
        elif btn_id in ("btn-cache-preload-hk", "btn-cache-preload-fav", "btn-cache-preload-all"):
            if not am.cache_enabled:
                self.muc_app.notify("Enable cache before preloading.", severity="warning")
                return
            sb = self.muc_app.soundboard
            meta_mgr = self.muc_app.metadata_manager
            paths: list[Path] = []
            if btn_id == "btn-cache-preload-all":
                paths = list(sb.sounds.values())
            elif btn_id == "btn-cache-preload-hk":
                paths = [sb.sounds[s] for s in sb.hotkeys.values() if s in sb.sounds]
            else:
                paths = [sb.sounds[n] for n in sb.sounds if meta_mgr.get_metadata(n).favorite]
            unique_paths = list(dict.fromkeys(paths))
            if not unique_paths:
                self.muc_app.notify("No matching sounds to preload.", severity="warning")
                return
            self._preload_worker(unique_paths)

    @work(thread=True)
    def _preload_worker(self, paths: list[Path]) -> None:
        loaded = self.muc_app.audio_manager.preload_sounds(paths)
        if self.muc_app.is_running:
            self.muc_app.call_from_thread(self._on_preload_done, loaded)

    def _on_preload_done(self, loaded: int) -> None:
        self._refresh_cache()
        self.muc_app.notify(f"Preloaded {loaded} sound(s) into cache.")

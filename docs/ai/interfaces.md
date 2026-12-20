# MUC CLI & TUI Interfaces

Quick map of every CLI command module (`src/muc/commands/`) and Textual TUI component (`src/muc/tui/`).

## CLI Commands (`muc cli <command>`)

All modules implement `register_commands(cli_group: click.Group)` and are registered on `cli_commands` in `src/muc/cli.py`. Errors inheriting from `MUCError` are handled by `MUCRichGroup`.

| Module | Commands & Options | `AppContext` Access |
| --- | --- | --- |
| `playback.py` | `setup`, `devices`, `play [sound_name]`, `stop`, `volume [0.0..1.0]`, `auto [--sequential]`, `listen [--quit-key "<ctrl>+<shift>+q"]`, `interactive` | `setup`: `profile_manager` (+ fresh `AudioManager`); `devices`: fresh `AudioManager` only; `stop`: `audio_manager`; `volume`: `profile_manager`; `play`/`auto`/`listen`: `soundboard` (`listen` also `hotkey_manager`, `audio_manager`, `profile_manager`); `interactive`: calls `run_tui(app)` |
| `library.py` | `sounds [--tag/-t] [--favorites/-f]`, `search [query]`, `info <sound_name> [--preview/-p]`, `tag <sound_name> <tags...>`, `untag <sound_name> <tags...>`, `tags [--cleanup]`, `favorite <sound_name> [--on|--off]`, `favorites`, `sound-volume <sound_name> [0.0..2.0]`, `validate` | `tags`: `metadata_manager` only; `validate`: `soundboard` + `profile_manager`; all others: `soundboard` + `metadata_manager` |
| `hotkeys.py` | `hotkeys`, `bind <hotkey> <sound_name>`, `unbind <hotkey_or_sound>`, `hotkeys-reset` | `hotkeys-reset`: `hotkey_manager` only; others: `soundboard` (`bind`/`unbind` also `hotkey_manager`) |
| `ptt.py` | `ptt [status]`, `ptt key <key> [--enable/-e]`, `ptt enable`, `ptt disable`, `ptt toggle`, `ptt clear` | `profile_manager` (+ updates `app._ptt_manager` directly if already initialized) |
| `queue.py` | `queue add <sounds...>`, `queue show`, `queue clear`, `queue play`, `queue skip`, `queue shuffle`, `queue remove <sound_name>`, `playlist save <name>`, `playlist load <name> [--append/-a]`, `playlist list`, `playlist delete <name>`, `playlist show <name>`, `playlist rename <old> <new>` | `queue add`/`queue play`: `soundboard` + `queue_manager`; all others: `queue_manager` only |
| `profiles.py` | `profile list`, `profile create <name> [--display/-d] [--description] [--copy/-c]`, `profile switch <name>`, `profile delete <name> [--force/-f]`, `profile show [name]`, `profile set-default <name>`, `config export <output> [--profile/-p] [--all] [--no-hotkeys]`, `config import <input_file> [--name/-n] [--overwrite] [--sounds-dir]`, `dirs list`, `dirs add <path>`, `dirs remove <path>`, `dirs conflicts` | `profile_manager` only (no sound scan) |
| `tools.py` | `download <url> [--name/-n] [--start/-s] [--end/-e] [--format/-f wav\|mp3\|ogg]`, `trim <sound_name> [--start/-s] [--end/-e] [--output/-o] [--fade-in] [--fade-out] [--preview/-p]`, `normalize [sound_name] [--all] [--target/-t -3.0] [--mode peak\|rms] [--in-place] [--analyze/-a]` | `download`: `profile_manager` (touches `soundboard` only if user confirms play); `trim`: `soundboard` + `audio_manager`; `normalize`: `soundboard` |
| `cache.py` | `cache stats`, `cache clear`, `cache preload [--hotkeys/-h] [--favorites/-f] [--all]`, `cache enable`, `cache disable`, `cache size <mb>` | `stats`/`clear`: `audio_manager`; `preload`: `soundboard` + `audio_manager` (+ `metadata_manager` for `--favorites`); `enable`/`disable`/`size`: `profile_manager` |

Note: Some help docstrings inside `src/muc/commands/*.py` show `muc <cmd>` examples from before the `muc cli` subcommand split; actual invocation is always `muc cli <cmd>`.

## Textual TUI (`src/muc/tui/`)

Entrypoint: `run_tui(app_context=None)` in `src/muc/tui/app.py` (re-exported by `src/muc/tui/__init__.py`).

### `MUCApp` (`src/muc/tui/app.py`)

- `CSS_PATH = "styles.tcss"`, `TITLE = "MUC Soundboard"`, `inherit_bindings=False`.
- Replaces `app_context.console` with `Console(quiet=True)` to prevent Rich prints from corrupting the TUI.
- Proxies properties to `self.app_context`: `profile_manager`, `metadata_manager`, `hotkey_manager`, `ptt_manager`, `queue_manager`, `audio_manager`, `soundboard`.
- **Global bindings**: `ctrl+c` (`quit`, priority), `s` (`stop_audio`), `l` (`toggle_listen`), `p` (`toggle_ptt`), `r` (`rescan_sounds`), `minus` (`volume_down`, -5%), `plus` (`volume_up`, +5%), `slash` (`focus_search`).
- **Timers**: `0.5s` `_poll_playback_status`, `5.0s` `_flush_metadata_if_listening`.
- **Thread bridging**: `pynput` hotkey/quit callbacks use `self.call_from_thread(...)` when `self.is_running`.
- **Lifecycle helpers**: `refresh_all_tabs()`, `refresh_status_bar()`, `play_sound(sound_name)`, `set_master_volume(volume)`, `set_ptt_key(raw_key)`, `clear_ptt_key()`, `set_ptt_enabled(enabled)`, `start_listening(quit_key)`, `stop_listening()`, `reload_runtime()`.
- **`on_unmount()`**: Stops timers, signals `QueueTab.stop_queue_playback()`, stops listener, flushes metadata, stops audio, releases PTT.

### `StatusBar` (`src/muc/tui/widgets/status_bar.py`)

- Mounted as `#status-bar` with `#status-info` readout and `#status-actions` buttons: `#btn-status-stop`, `#btn-status-vol-down`, `#btn-status-vol-up`, `#btn-status-ptt`, `#btn-status-listen`.
- Posts `Message` subclasses handled by `MUCApp`: `StopRequested`, `VolumeDeltaRequested(delta)`, `ListenToggleRequested`, `PttToggleRequested`.

### Tabs (`src/muc/tui/tabs/`)

All tabs implement `refresh_data()` and expose a `muc_app` typed property.

| Tab Class & ID | `TabPane` ID | Key Controls / Sub-tabs |
| --- | --- | --- |
| `SoundsTab` (`#sounds-tab`) | `#tab-sounds` | `#sound-search`, `#sound-filter`, `#sounds-table`, `#sounds-empty-hint`, `set_now_playing(sound_name)`. Actions: Play, Stop, Favorite, Tags, Volume, Bind, Info, + Queue, Rescan. |
| `QueueTab` (`#queue-tab`) | `#tab-queue` | Split `#queue-table` / `#playlists-table`. Background `@work(thread=True, exclusive=True)` `_play_queue_worker` + `stop_queue_playback()` (`_stop_queue_event`). |
| `HotkeysTab` (`#hotkeys-tab`) | `#tab-hotkeys` | `#btn-hk-listen`, `#select-hk-mode` (`merged`/`default`/`custom`), `#input-quit-key` (`get_quit_key()`), `#hotkeys-table`. Actions: Bind, Unbind, Reset Custom. |
| `SettingsTab` (`#settings-tab`) | `#tab-settings` | `#settings-subtabs` with 5 sub-tabs: `#subtab-devices` (Devices & Volume), `#subtab-profiles` (Profiles), `#subtab-dirs` (Directories), `#subtab-cache` (Cache), `#subtab-ptt` (Push-to-Talk). |
| `ToolsTab` (`#tools-tab`) | `#tab-tools` | `#tools-subtabs` with 3 sub-tabs: `#subtab-trim` (Trim), `#subtab-normalize` (Normalize + `#norm-table`), `#subtab-download` (YouTube Download + `#dl-progress`). |

### Modals (`src/muc/tui/screens/modals.py`)

All modals bind `escape` to dismiss/cancel:

| Modal Class | Dismiss Type | Purpose |
| --- | --- | --- |
| `ConfirmModal(title, message)` | `bool` | Yes/No confirmation |
| `SoundInfoModal(sound_name, audio_path, metadata, file_info, on_preview=None)` | `None` | File specs & metadata + optional 3s preview |
| `EditTagsModal(sound_name, current_tags)` | `list[str] | None` | Comma-separated tag editor |
| `SoundVolumeModal(sound_name, current_volume)` | `float | None` | Per-sound volume % (`0`–`200` → `0.0`–`2.0`) |
| `BindHotkeyModal(sound_names, validator, initial_sound=None)` | `tuple[str, str] | None` | Validate hotkey & pick sound |
| `CreateProfileModal(existing_profiles)` | `dict[str, str] | None` | `name`, `display_name`, `description`, `copy_from` |
| `SavePlaylistModal()` | `str | None` | Name for saved queue playlist |
| `AddDirectoryModal()` | `tuple[str, bool] | None` | `(path_str, create_if_missing)` |

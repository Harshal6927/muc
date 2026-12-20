# MUC Architecture & Lifecycle

Concise reference for AI agents. Read this before modifying core runtime flow, persistence schemas, playback/PTT behavior, or error handling.

## Entrypoints

- `muc` (`muc.cli:main` → `cli` Click group in `src/muc/cli.py`):
  - Initializes logging via `init_logging(debug=debug)` and ensures `ctx.obj` is an `AppContext`.
  - With **no subcommand**, imports and calls `muc.tui.run_tui(ctx.obj)` (Textual TUI).
- `muc cli <cmd>` (`cli_commands` Click group in `src/muc/cli.py`):
  - Registers 8 command modules via `register_commands(cli_commands)`: `playback`, `library`, `hotkeys`, `queue`, `profiles`, `ptt`, `tools`, `cache`.
  - Uses `MUCRichGroup` (`src/muc/context.py`) so `MUCError` is rendered with `message`, `suggestion`, and `E<code>` and exits with code `1` consistently across CLI and `CliRunner`.

## `AppContext` Lazy Wiring (`src/muc/context.py`)

`AppContext` lazily constructs shared managers per invocation:

| Property | Construction | Notes |
| --- | --- | --- |
| `profile_manager` | `ProfileManager()` | Defaults to `~/.muc/` |
| `metadata_manager` | `MetadataManager()` | Defaults to `~/.muc/metadata.json` |
| `hotkey_manager` | `HotkeyManager(self.profile_manager)` | Loads `profile.hotkeys` |
| `ptt_manager` | `PushToTalkManager(key=profile.ptt_key, enabled=profile.ptt_enabled)` | Registers `atexit` release |
| `queue_manager` | `QueueManager()` | Defaults to `~/.muc/playlists.json` & `queue.json` |
| `audio_manager` | `AudioManager(console, cache_enabled=..., cache_size_mb=..., ptt_manager=self.ptt_manager)` | Calls `resolve_output_device(...)`; persists shifted device ID via `save_profile_device()`; sets `manager.volume = profile.volume` |
| `soundboard` | `Soundboard(self.audio_manager, console=self.console, metadata_manager=self.metadata_manager, hotkey_manager=self.hotkey_manager, sounds_dirs=profile.get_sounds_paths())` | Immediately calls `_scan_sounds()` |

- `reset_runtime()` stops hotkey listener, flushes metadata, stops audio, releases PTT, and clears `_audio_manager`, `_soundboard`, `_hotkey_manager`, `_ptt_manager` (keeps `profile_manager`, `metadata_manager`, `queue_manager`).
- `get_app_context(ctx)` returns `ctx.obj` if it is an `AppContext`, else creates and attaches one.

## Playback, Hotkey & PTT Lifecycle

1. **Trigger**:
   - Manual: `Soundboard.play_sound(name, blocking=..., max_duration=...)`
   - Hotkey: `pynput.keyboard.GlobalHotKeys` invokes `Soundboard._create_hotkey_handler(sound_name, hotkey)`
2. **Volume lookup**: Reads `metadata.get_metadata(sound_name).volume` (`0.0`–`2.0`).
3. **Stop previous & prepare audio** (`AudioManager.play_audio` → `_load_and_prepare_audio`):
   - Validates/caches `self._device_info` (`DeviceInfo`), then calls `self.stop_audio()`.
   - Checks `LRUAudioCache` keyed by `str(audio_file)`. On miss, reads float32 2D array via `soundfile.read(..., dtype="float32", always_2d=True)` and stores adjusted array in cache.
   - `_adjust_channels(data, max_channels)` tiles channels up and zero-pads remainder if too few, or slices `[:, :max_channels]` if too many.
   - Applies `self.volume * sound_volume` without mutating cached arrays, then clips to `[-1.0, 1.0]` as `float32`.
   - Applies optional `max_duration` sample truncation in `play_audio()`.
4. **Acquire PTT & play**: `play_audio()` acquires PTT (`_acquire_ptt()`), then calls `sd.play(data, samplerate, device=self.output_device_id)`.
5. **PTT release**:
   - `blocking=True`: loops checking `self._get_stream().active` (or renders Rich progress bar when `show_progress and self.console.is_terminal`), releases PTT in `finally:`.
   - `blocking=False`: `_start_ptt_watcher()` spawns a daemon thread polling `is_playing()` every `0.05s` guarded by `_ptt_watch_gen` and `_ptt_watch_stop` (`threading.Event`); releases PTT once stream stops.
   - `stop_audio()` calls `sd.stop()` and always calls `release_ptt()` in `finally:`.
   - `PushToTalkManager` also registers a weakref `atexit` handler `_release_on_exit`.
6. **Deferred metadata writes**:
   - `muc cli listen` and `MUCApp.start_listening()` set `soundboard.defer_metadata_writes = True` and call `metadata.flush()` every 5s and on stop/unmount.
   - `defer_metadata_writes` applies only to hotkey-triggered plays (`_create_hotkey_handler`); manual `play_sound()` always saves immediately (`save=True`).

## Persistent State (`~/.muc/`) & JSON Schemas

All JSON writes use `muc.persistence.atomic_write_json()` (same-dir temp file + `os.replace`).

- `config.json` (global config, `CONFIG_VERSION = 2`):
  ```json
  {
    "version": 2,
    "default_profile": "default",
    "active_profile": "default",
    "global_settings": {}
  }
  ```
  Legacy configs without `"version"` auto-migrate to `profiles/default.json` and back up to `config.json.legacy_backup`.
- `profiles/<name>.json`:
  ```json
  {
    "name": "default",
    "display_name": "Default",
    "description": "Default configuration profile",
    "created_at": "<ISO-8601 UTC>",
    "updated_at": "<ISO-8601 UTC>",
    "settings": {
      "output_device_id": null,
      "output_device_name": null,
      "output_hostapi": null,
      "volume": 1.0,
      "sounds_dir": "<cwd>/sounds",
      "hotkeys": {},
      "hotkey_mode": "merged",
      "ptt_enabled": false,
      "ptt_key": null,
      "cache_enabled": true,
      "cache_size_mb": 100,
      "preload_mode": null
    }
  }
  ```
  Optional key `sounds_dirs: list[str]` is added when multiple directories are configured.
- `metadata.json`:
  ```json
  {
    "sounds": {
      "<name>": {
        "tags": [],
        "volume": 1.0,
        "favorite": false,
        "play_count": 0,
        "last_played": "<ISO-8601>|null"
      }
    },
    "tags": []
  }
  ```
- `queue.json`: `["sound1", "sound2"]`
- `playlists.json`: `{"playlist_name": ["sound1", "sound2"]}`
- `scan_cache.json`: `{"<resolved_path>": {"mtime_ns", "size", "duration", "sample_rate", "channels", "format", "is_valid", "error"}}`
- `logs/muc.log`: Loguru rotating DEBUG file (`rotation="1 MB"`, `retention="5 days"`, `compression="zip"`, `enqueue=True`).

## Key Invariants & Gotchas

- **Lazy sound scanning**: Do not access `app.soundboard` in CLI commands that do not need the scanned sound library.
- **TUI console silencing**: `MUCApp.__init__` forces `app_context.console = Console(quiet=True)` (and updates already-created `audio_manager.console`/`soundboard.console`) so Rich prints never corrupt Textual's display.
- **Lazy `pynput` imports**: `muc.soundboard.keyboard` and `muc.push_to_talk.keyboard` are module-level `None` sentinels lazily importing `pynput.keyboard`. Tests patch these module attributes directly.
- **Cache invalidation on channel change**: `AudioManager.set_output_device()` clears `LRUAudioCache` when the new device has a different `output_channels` count.
- **Multi-directory override**: `SoundsDirectoryManager.scan_all()` iterates directories in order; later directories override earlier ones when `audio_file.stem` matches.
- **Path-traversal safety**: `validate_profile_name()` rejects empty strings, `\x00`, `..`, `/`, `\` and `ProfileManager._validate_profile_name()` checks resolved path stays under `profiles_dir`. `ConfigTransfer.import_profile()` rejects unsafe `$SOUNDS_DIR/...` paths; `import_all()` rejects zip entries with `..` or path depth != 2.
- **PTT keys**: Single keys only (no `+` multi-key combos; `normalize_ptt_key()` rejects them).

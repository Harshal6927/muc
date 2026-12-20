# MUC Module & API Reference

Compact index of `src/muc/*.py` public classes, functions, and error codes. For CLI commands and TUI screens/widgets, see [interfaces.md](interfaces.md).

## Core & Orchestration

| Module | Key Exports & Responsibilities |
| --- | --- |
| `__init__.py` | `__version__` (from `importlib.metadata.version("muc")`, fallback `"0.0.0.dev0"`). |
| `cli.py` | `console`, `cli` (root Click group; launches TUI when no subcommand), `cli_commands` (`muc cli` group registering command modules), `main()` (top-level error handling for `KeyboardInterrupt`, `MUCError`, `OSError`, `RuntimeError`). |
| `context.py` | `AppContext` (lazy properties: `profile_manager`, `metadata_manager`, `hotkey_manager`, `ptt_manager`, `queue_manager`, `audio_manager`, `soundboard`; method `reset_runtime()`), `get_app_context(ctx)`, `save_profile_device(pm, profile, audio_manager, device_id)`, `MUCRichGroup`. |
| `soundboard.py` | `keyboard` (lazy sentinel), `Soundboard` — attrs: `sounds: dict[str, Path]`, `sound_sources: dict[str, Path]`, `hotkeys: dict[str, str]`, `listener`, `invalid_files: list[tuple[Path, str]]`, `on_hotkey_play`, `defer_metadata_writes`. Methods: `_scan_sounds()`, `setup_default_hotkeys()`, `setup_hotkeys(*, mode=None)`, `set_hotkey(key, sound_name)`, `start_listening(extra_hotkeys=None)`, `stop_listening()`, `play_sound(sound_name, *, blocking=False, max_duration=None)`, `play_all_sounds(*, shuffle=True)`, `list_sounds()`, `list_hotkeys()`, `stop_sound()`. |
| `audio_manager.py` | `AudioManager` (`DEFAULT_CACHE_SIZE_MB = 100`) — attrs: `output_device_id`, `device_info` (property), `volume`, `ptt_manager`, `cache_enabled`, `cache_stats` (property). Devices: `list_devices()`, `get_device_identity(device_id)`, `resolve_output_device(device_id, device_name=None, hostapi=None)`, `find_virtual_cable()`, `print_devices()`, `set_output_device(device_id)`. Playback: `set_volume(volume)`, `play_audio(audio_file, *, blocking=False, sound_volume=1.0, show_progress=True, max_duration=None)`, `stop_audio()`, `is_playing()`, `release_ptt()`. Cache: `preload_sounds(paths)`, `clear_cache()`, `set_cache_enabled(enabled)`, `set_cache_size(size_mb)`. |
| `push_to_talk.py` | `keyboard` (lazy sentinel), `PTT_SPECIAL_KEYS`, `PTT_KEY_ALIASES`, `normalize_ptt_key(key) -> str | None`, `format_ptt_key(key) -> str`, `PushToTalkManager(key=None, enabled=False)` — props: `key`, `enabled`, `is_holding`, `should_hold`; methods: `set_key(key)`, `set_enabled(enabled)`, `press()`, `release()`. |

## Persistence, State & Library

| Module | Key Exports & Responsibilities |
| --- | --- |
| `persistence.py` | `atomic_write_json(path, data, *, indent=2)` — writes UTF-8 JSON to a same-dir temp file and swaps via `os.replace`. |
| `profile_manager.py` | `validate_profile_name(name)`, `Profile` dataclass (fields: `name`, `display_name`, `description`, `created_at`, `updated_at`, `settings`; props: `output_device_id`, `output_device_name`, `output_hostapi`, `cache_enabled`, `cache_size_mb`, `preload_mode`, `volume`, `sounds_dir`, `sounds_dirs`, `hotkeys`, `hotkey_mode`, `ptt_enabled`, `ptt_key`; methods: `get_sounds_paths()`, `to_dict()`, `from_dict()`), `ProfileManager(base_dir=None)` (`CONFIG_VERSION = 2`, thread-safe `RLock`: `active_profile_name`, `default_profile_name`, `list_profiles()`, `get_profile()`, `get_active_profile()`, `save_profile()`, `create_profile(name, display_name="", description="", copy_from=None)`, `delete_profile()`, `switch_profile()`, `set_default_profile()`). |
| `metadata.py` | `SoundMetadata` dataclass (`tags`, `volume`, `favorite`, `play_count`, `last_played`, `to_dict()`, `from_dict()`), `MetadataManager(metadata_file=None)` (thread-safe `RLock`: `load()`, `save()`, `flush()`, `get_metadata()`, `add_tag()`, `add_tags()`, `remove_tag()`, `remove_tags()`, `get_sounds_by_tag()`, `get_sounds_by_tags()`, `get_favorites()`, `set_favorite(sound_name, *, is_favorite)`, `toggle_favorite()`, `set_volume()` clamped `[0.0, 2.0]`, `record_play(sound_name, *, save=True)`, `get_all_tags_with_counts()`, `cleanup_unused_tags()`). |
| `hotkey_manager.py` | `HotkeyManager(profile_manager=None)` — class vars: `MODIFIERS`, `KEY_ALIASES`, `SPECIAL_KEYS`. Methods: `normalize_hotkey(hotkey)`, `bind(hotkey, sound_name)`, `unbind(hotkey)`, `unbind_sound(sound_name)`, `get_binding(hotkey)`, `get_all_bindings()`, `clear_all()`, `get_hotkeys_for_sound(sound_name)`, `is_valid_hotkey(hotkey)`. |
| `queue_manager.py` | `QueueManager(playlists_file=None, queue_file=None)` (thread-safe `RLock`). Queue: `add(*sound_names)`, `clear()`, `next()`, `peek()`, `size()`, `is_empty()`, `shuffle()`, `remove(sound_name)`. Playlists: `save_playlist(name)`, `load_playlist(name, *, append=False)`, `delete_playlist(name)`, `list_playlists()`, `get_playlist(name)`, `rename_playlist(old_name, new_name)`. |
| `sounds_directories.py` | `SoundsDirectoryManager(directories=None)` — `add_directory(path)`, `remove_directory(path)`, `scan_all() -> dict[str, tuple[Path, Path]]` (later dirs win), `scan_directory(directory)`, `get_sound_counts()`, `list_directories(console)`, `get_directories_as_strings()`, `from_strings(dir_strings)`, `find_sound(name)`, `get_conflicts()`, `show_conflicts(console)`. |
| `config_transfer.py` | `ConfigTransfer(profile_manager=None)` (`EXPORT_VERSION = 1`) — `export_profile(profile_name, output_path, *, include_hotkeys=True, portable_paths=True)` (uses `$SOUNDS_DIR` placeholders), `export_all(output_path)` (ZIP + `manifest.json`), `import_profile(input_path, new_name=None, *, overwrite=False, sounds_dir=None)`, `import_all(archive_path, *, overwrite=False)`. |

## Caching, Audio Tools & Utilities

| Module | Key Exports & Responsibilities |
| --- | --- |
| `cache.py` | `CachedAudio` dataclass (`data`, `samplerate`, `size_bytes`, `path`, `access_count`; `from_file(path)`), `LRUAudioCache(max_size_bytes=None)` (`DEFAULT_MAX_SIZE = 100 MB`, thread-safe `Lock`: `get(key)`, `put(key, audio)`, `preload(paths)`, `clear()`, `contains(key)`, `stats` prop, `__len__`, `__contains__`). |
| `scan_cache.py` | `ScanCache(cache_file=None)` — `get_or_validate(path, validator) -> AudioFileInfo` (keyed by resolved path + `mtime_ns` + `size`), `invalidate(path)`, `clear()`, `save()`. |
| `audio_tools.py` | `AudioTrimmer`: `parse_time_to_seconds(time_str)`, `format_seconds(seconds)`, `get_duration(audio_path)`, `trim(input_path, output_path=None, start=0, end=None, fade_in=0, fade_out=0)`. `AudioNormalizer`: `analyze(audio_path)`, `normalize(input_path, output_path=None, target_db=-3.0, mode="peak", *, in_place=False)`, `normalize_batch(files, target_db=-3.0, mode="peak", *, in_place=False, progress_callback=None)`. |
| `downloader.py` | `check_yt_dlp_available()`, `check_ffmpeg_available()`, `YouTubeDownloader(console, sounds_dir)` (`URL_PATTERNS`: `watch?v=`, `youtu.be/`, `shorts/`; `validate_url(url)`, `get_video_info(url)`, `download(url, output_name=None, start_time=None, end_time=None, audio_format="wav", audio_quality="192", progress_callback=None, video_info=None)`). |
| `search.py` | `SearchResult(name, score, match_type)`, `fuzzy_match(query, text)`, `search_sounds(query, sounds, tags=None, limit=10, min_score=0.3)` (tags weighted `0.8x`), `highlight_match(text, query)`. |
| `status_display.py` | `StatusDisplay(console, device_name, volume, sound_count, hotkey_count, *, is_playing_fn=None, quit_hint="Ctrl+Shift+Q or Ctrl+C", ptt_enabled=False, ptt_key=None)` — Rich `Live` panel for `muc cli listen`. Methods: `update_playing(sound_name, hotkey=None)`, `update_stopped()`, `update_volume(volume)`, `start()`, `stop()`. |
| `validators.py` | `SUPPORTED_FORMATS = {".wav", ".mp3", ".ogg", ".flac"}`, `MAX_AUDIO_DURATION = 300`, `AudioFileInfo`, `DeviceInfo`, `validate_audio_file(file_path, *, warn_long_duration=True)`, `validate_audio_file_safe(file_path, *, warn_long_duration=False)`, `validate_device(device_id)`, `validate_device_safe(device_id)`. |
| `logging_config.py` | `LOG_DIR` (`~/.muc/logs`), `LOG_FILE` (`~/.muc/logs/muc.log`), `setup_logging(*, debug=False, log_to_file=True)`, `get_logger(name)`, `init_logging(*, debug=False)`, `reset_logging()`. |

## Exceptions (`src/muc/exceptions.py`)

Base class `MUCError(message=None, suggestion=None, details=None)` with `code: ClassVar[ErrorCode]`, `__str__()` → `"[E<code>] <message>"`, and `format_for_user()`.

| Base Subclass | Subclass | `ErrorCode` | Value |
| --- | --- | --- | --- |
| `ConfigurationError` | `ConfigNotFoundError` | `CONFIG_NOT_FOUND` | `100` |
| | `ConfigCorruptedError` | `CONFIG_CORRUPTED` | `101` |
| | `ConfigInvalidFieldError` | `CONFIG_INVALID_FIELD` | `102` |
| | `ConfigPermissionError` | `CONFIG_PERMISSION_DENIED` | `103` |
| `AudioDeviceError` | `DeviceNotFoundError` | `DEVICE_NOT_FOUND` | `200` |
| | `DeviceNoOutputError` | `DEVICE_NO_OUTPUT` | `201` |
| | `DeviceDisconnectedError` | `DEVICE_DISCONNECTED` | `202` |
| | `DeviceBusyError` | `DEVICE_BUSY` | `203` |
| | `DevicePermissionError` | `DEVICE_PERMISSION_DENIED` | `204` |
| `AudioFileError` | `AudioFileNotFoundError` | `FILE_NOT_FOUND` | `300` |
| | `AudioFileCorruptedError` | `FILE_CORRUPTED` | `301` |
| | `AudioFileUnsupportedError` | `FILE_UNSUPPORTED_FORMAT` | `302` |
| | `AudioFilePermissionError` | `FILE_PERMISSION_DENIED` | `303` |
| | `AudioFileTooLargeError` | `FILE_TOO_LARGE` | `304` |
| `HotkeyError` | `HotkeyInvalidError` | `HOTKEY_INVALID` | `400` |
| | `HotkeyConflictError` | `HOTKEY_ALREADY_BOUND` | `401` |
| | `HotkeySystemReservedError` | `HOTKEY_SYSTEM_RESERVED` | `402` |
| `MUCError` | (fallback) | `UNKNOWN_ERROR` | `999` |

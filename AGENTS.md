# MUC Soundboard - Coding Guidelines

MUC is a Python (`>=3.11`) CLI soundboard managed with `uv` that routes audio through virtual microphones (VB-Cable) for gaming using `sounddevice`, `soundfile`, `numpy`, `pynput`, and `rich-click`.

## Architecture & Key Modules

```
CLI (src/muc/cli.py + src/muc/commands/) → AppContext (src/muc/context.py) → Soundboard (src/muc/soundboard.py) → AudioManager (src/muc/audio_manager.py) → VB-Cable
                                                                                   │                                        │
                                                                                   ├─ MetadataManager (src/muc/metadata.py) └─ LRUAudioCache (src/muc/cache.py)
                                                                                   ├─ HotkeyManager (src/muc/hotkey_manager.py)
                                                                                   ├─ ScanCache (src/muc/scan_cache.py)
                                                                                   └─ SoundsDirectoryManager (src/muc/sounds_directories.py)
```

- `src/muc/cli.py` — `rich-click` entrypoint (`muc = "muc.cli:main"`), registers command modules
- `src/muc/context.py` — `AppContext` lazy manager/soundboard initialization, `get_app_context()`, `MUCRichGroup`, and `save_profile_device()`
- `src/muc/commands/` — Modular CLI commands (`playback.py`, `library.py`, `hotkeys.py`, `queue.py`, `profiles.py`, `tools.py`, `cache.py`)
- `src/muc/soundboard.py` — Sound directory scanning, validation, hotkey binding setup, and playback orchestration
- `src/muc/audio_manager.py` — Device discovery/validation, channel adjustment, volume scaling, and `sounddevice` playback
- `src/muc/cache.py` — Thread-safe `LRUAudioCache` (`CachedAudio`) for in-memory audio buffers
- `src/muc/scan_cache.py` — Persistent `ScanCache` (`~/.muc/scan_cache.json`) for mtime/size-keyed audio file validation
- `src/muc/persistence.py` — `atomic_write_json()` helper for safe JSON state persistence
- `src/muc/profile_manager.py` — Multi-profile configuration (`~/.muc/config.json` and `~/.muc/profiles/*.json`)
- `src/muc/metadata.py` — Tags, favorites, per-sound volume, and play statistics (`~/.muc/metadata.json`)
- `src/muc/hotkey_manager.py` — Custom hotkey normalization and persistence in active profile
- `src/muc/queue_manager.py` — Persistent playback queue (`~/.muc/queue.json`) and saved playlists (`~/.muc/playlists.json`)
- `src/muc/sounds_directories.py` — Multi-directory scanning with override and conflict detection
- `src/muc/config_transfer.py` — JSON/ZIP profile export and import
- `src/muc/audio_tools.py` — `AudioTrimmer` and `AudioNormalizer`
- `src/muc/downloader.py` — Optional YouTube audio download via `yt-dlp` and `ffmpeg`
- `src/muc/search.py` — Fuzzy search over sound names and tags
- `src/muc/interactive_menu.py` & `src/muc/status_display.py` — Interactive TUI menu and live `listen` status panel
- `src/muc/validators.py` — `SUPPORTED_FORMATS` (`.wav`, `.mp3`, `.ogg`, `.flac`), file/device validators
- `src/muc/exceptions.py` — `MUCError` hierarchy with `ErrorCode` ranges (`1xx` config, `2xx` device, `3xx` file, `4xx` hotkey)
- `src/muc/logging_config.py` — Loguru setup (`~/.muc/logs/muc.log`)

## Development Workflow

Prefer `uv run` commands directly (works on Windows without `make`):

```bash
# Run tests (mocked audio hardware)
uv run pytest tests/ -q

# Run tests with branch coverage (65% minimum enforced in pyproject.toml)
uv run pytest tests/ --cov=src/muc --cov-report=term-missing

# Run the CLI
uv run muc --help

# Install optional YouTube downloader support (also requires ffmpeg in PATH)
uv sync --extra yt-dlp
```

`Makefile` targets (`make test`, `make coverage`, `make lint`) are also available. Note:
- `make lint` runs `pre-commit run -a` (AST/TOML/whitespace checks, `ruff`, `ruff-format`, `codespell`, and `conventional-pre-commit` on `commit-msg`).
- `ruff` and `pyright` are configured in `.pre-commit-config.yaml` and `pyproject.toml` and included in `pyproject.toml` dev dependencies.

## Code Patterns & Conventions

- **Imports:** Both `src/muc/` modules and `tests/` use absolute `from muc.<mod>` imports (package root is `src/muc` via Hatchling).
- **CLI commands:** Add commands in `src/muc/commands/` using `rich-click`, type hints, docstrings, and `register_commands(cli_group)`. Use `get_app_context(ctx)` from `muc.context`, and only access `app.soundboard` when the command needs the scanned sound library; use `app.profile_manager`, `app.queue_manager`, `app.metadata_manager`, or `app.audio_manager` directly otherwise.
- **Error handling:** Raise subclasses of `MUCError` from `src/muc/exceptions.py` with a clear `message`, recovery `suggestion`, and `details` dict.
- **Style:**
  - Type hints on all functions including return types; line length `120` (`pyproject.toml`).
  - Google-style docstrings with `Args:` / `Returns:` / `Raises:` sections.
  - Rich markup for CLI output: `[green]✓[/green]`, `[red]✗[/red]`, `[yellow]⚠[/yellow]`.
  - Config, metadata, queue, playlists, scan cache, and logs live under `~/.muc/`.

## Testing

- **No hardware required:** Tests mock `sounddevice`, `soundfile`, `pynput`, and audio validation via `tests/conftest.py` (`mock_audio_manager`, `mock_sounddevice`, `mock_soundfile`, `mock_device_validation`, `mock_audio_validation`, `mock_pynput`, `temp_sounds_dir`).
- **Home directory gotcha:** `ProfileManager`, `MetadataManager`, `QueueManager`, `ScanCache`, and `logging_config` default to `~/.muc/`. `tests/conftest.py` provides an autouse `isolate_muc_home` fixture that redirects `Path.home()`, `HOME`/`USERPROFILE`, and `LOG_DIR`/`LOG_FILE` to `tmp_path`; when writing standalone scripts or explicit path tests, pass temporary paths so real `~/.muc/` is untouched.
- **Configuration:** Markers `@pytest.mark.slow` and `@pytest.mark.integration` (`--strict-markers`); `branch = true` coverage with `fail_under = 65`.

## Where to Add New Features

- **CLI command:** Add to `src/muc/commands/<module>.py` (registered in `src/muc/cli.py`) and cover in `tests/integration/test_cli.py`.
- **Domain manager:** Create `src/muc/<feature>.py` with unit tests in `tests/unit/test_<feature>.py`.
- **Exception:** Add to `ErrorCode` and `MUCError` subclasses in `src/muc/exceptions.py`.

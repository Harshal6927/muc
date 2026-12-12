# MUC Soundboard - Coding Guidelines

MUC is a Python (`>=3.13`) CLI soundboard managed with `uv` that routes audio through virtual microphones (VB-Cable) for gaming using `sounddevice`, `soundfile`, `numpy`, `pynput`, and `rich-click`.

## Architecture & Key Modules

```
CLI (src/cli.py) → Soundboard (src/soundboard.py) → AudioManager (src/audio_manager.py) → VB-Cable
                        │                                    │
                        ├─ MetadataManager (src/metadata.py) └─ LRUAudioCache (src/cache.py)
                        ├─ HotkeyManager (src/hotkey_manager.py)
                        └─ SoundsDirectoryManager (src/sounds_directories.py)
```

- `src/cli.py` — `rich-click` entrypoint (`muc = "src.cli:main"`), commands, and `get_soundboard()` helper
- `src/soundboard.py` — Sound directory scanning, validation, hotkey binding setup, and playback orchestration
- `src/audio_manager.py` — Device discovery/validation, channel adjustment, volume scaling, and `sounddevice` playback
- `src/cache.py` — Thread-safe `LRUAudioCache` (`CachedAudio`) for in-memory audio buffers
- `src/profile_manager.py` — Multi-profile configuration (`~/.muc/config.json` and `~/.muc/profiles/*.json`)
- `src/metadata.py` — Tags, favorites, per-sound volume, and play statistics (`~/.muc/metadata.json`)
- `src/hotkey_manager.py` — Custom hotkey normalization and persistence in active profile
- `src/queue_manager.py` — In-memory playback queue and saved playlists (`~/.muc/playlists.json`)
- `src/sounds_directories.py` — Multi-directory scanning with override and conflict detection
- `src/config_transfer.py` — JSON/ZIP profile export and import
- `src/audio_tools.py` — `AudioTrimmer` and `AudioNormalizer`
- `src/downloader.py` — Optional YouTube audio download via `yt-dlp` and `ffmpeg`
- `src/search.py` — Fuzzy search over sound names and tags
- `src/interactive_menu.py` & `src/status_display.py` — Interactive TUI menu and live `listen` status panel
- `src/validators.py` — `SUPPORTED_FORMATS` (`.wav`, `.mp3`, `.ogg`, `.flac`, `.m4a`), file/device validators
- `src/exceptions.py` — `MUCError` hierarchy with `ErrorCode` ranges (`1xx` config, `2xx` device, `3xx` file, `4xx` hotkey)
- `src/logging_config.py` — Loguru setup (`~/.muc/logs/muc.log`)

## Development Workflow

Prefer `uv run` commands directly (works on Windows without `make`):

```bash
# Run tests (mocked audio hardware)
uv run pytest tests/ -q

# Run tests with branch coverage (65% minimum enforced in pyproject.toml)
uv run pytest tests/ --cov=src --cov-report=term-missing

# Run the CLI
uv run muc --help

# Install optional YouTube downloader support (also requires ffmpeg in PATH)
uv sync --extra yt-dlp
```

`Makefile` targets (`make test`, `make coverage`, `make lint`) are also available. Note:
- `make lint` runs `pre-commit run -a` (AST/TOML/whitespace checks, `ruff`, `ruff-format`, `codespell`, and `conventional-pre-commit` on `commit-msg`).
- `ruff` is configured in `.pre-commit-config.yaml` and `pyproject.toml`, not listed in `pyproject.toml` dev dependencies.

## Code Patterns & Conventions

- **Imports:** Keep imports consistent with the module you edit (`src/` uses both `from src.<mod>` in `cli.py`/`soundboard.py`/`hotkey_manager.py`/`config_transfer.py`/`interactive_menu.py` and relative `from .<mod>` elsewhere; tests import via `from src.<mod>`).
- **CLI commands:** Use `@cli.command()` (or group decorators) with `rich-click`, type hints, and docstrings. Only call `get_soundboard()` when the command needs the scanned sound library; use `ProfileManager()` / `QueueManager()` directly for profile or playlist-only commands.
- **Error handling:** Raise subclasses of `MUCError` from `src/exceptions.py` with a clear `message`, recovery `suggestion`, and `details` dict.
- **Style:**
  - Type hints on all functions including return types; line length `120` (`pyproject.toml`).
  - Google-style docstrings with `Args:` / `Returns:` / `Raises:` sections.
  - Rich markup for CLI output: `[green]✓[/green]`, `[red]✗[/red]`, `[yellow]⚠[/yellow]`.
  - Config, metadata, playlists, and logs live under `~/.muc/`.

## Testing

- **No hardware required:** Tests mock `sounddevice`, `soundfile`, `pynput`, and audio validation via `tests/conftest.py` (`mock_audio_manager`, `mock_sounddevice`, `mock_soundfile`, `mock_device_validation`, `mock_audio_validation`, `mock_pynput`, `temp_sounds_dir`).
- **Home directory gotcha:** `ProfileManager`, `MetadataManager`, `QueueManager`, and `logging_config` default to `~/.muc/`. When testing code that instantiates them (including `Soundboard()` and `cli`), pass temporary paths or patch `LOG_DIR`/`LOG_FILE` / `ProfileManager` so tests do not touch the real `~/.muc/` directory.
- **Configuration:** Markers `@pytest.mark.slow` and `@pytest.mark.integration` (`--strict-markers`); `branch = true` coverage with `fail_under = 65`.

## Where to Add New Features

- **CLI command:** Add to `src/cli.py` and cover in `tests/integration/test_cli.py`.
- **Domain manager:** Create `src/<feature>.py` with unit tests in `tests/unit/test_<feature>.py`.
- **Exception:** Add to `ErrorCode` and `MUCError` subclasses in `src/exceptions.py`.

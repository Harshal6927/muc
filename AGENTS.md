# MUC Soundboard - Coding Guidelines

MUC is a Python (`>=3.11`) CLI and Textual TUI soundboard managed with `uv` that routes audio through virtual microphones (VB-Cable) for gaming using `sounddevice`, `soundfile`, `numpy`, `pynput`, `rich-click`, `loguru`, and `textual`.

Running `muc` with no subcommand launches the Textual TUI; all CLI subcommands live under `muc cli <cmd>`.

## AI Agent Reference Docs (Read First)

Before scanning the codebase, read only the relevant doc under `docs/ai/`:

| Doc | Read when... |
| --- | --- |
| [docs/ai/architecture.md](docs/ai/architecture.md) | Changing runtime flow, `AppContext`, playback/PTT/hotkey lifecycle, `~/.muc/` schemas, or invariants |
| [docs/ai/modules.md](docs/ai/modules.md) | Looking up public APIs, module responsibilities, or `ErrorCode` values |
| [docs/ai/interfaces.md](docs/ai/interfaces.md) | Adding/modifying `muc cli` commands, TUI tabs, widgets, modals, or keybindings |
| [docs/ai/testing.md](docs/ai/testing.md) | Writing tests or checking fixtures, helpers, markers, coverage, lint, or CI config |

## Architecture & Key Modules

```text
TUI (src/muc/tui/) ─┐
                    ├─→ AppContext (src/muc/context.py) → Soundboard (src/muc/soundboard.py) → AudioManager (src/muc/audio_manager.py) → VB-Cable
CLI (cli.py +       ┘                                        │                                      ├─ LRUAudioCache (src/muc/cache.py)
  commands/*.py)                                             ├─ MetadataManager (metadata.py)       └─ PushToTalkManager (push_to_talk.py)
                                                             ├─ HotkeyManager (hotkey_manager.py)
                                                             ├─ ScanCache (scan_cache.py)
                                                             └─ SoundsDirectoryManager (sounds_directories.py)
```

- `src/muc/cli.py` — `rich-click` entrypoint (`muc = "muc.cli:main"`); launches Textual TUI by default, registers command modules under `muc cli <cmd>`
- `src/muc/context.py` — Lazy `AppContext` (`profile_manager`, `metadata_manager`, `hotkey_manager`, `ptt_manager`, `queue_manager`, `audio_manager`, `soundboard`), `reset_runtime()`, `get_app_context()`, `MUCRichGroup`, `save_profile_device()`
- `src/muc/commands/` — Modular CLI commands (`playback.py`, `library.py`, `hotkeys.py`, `ptt.py`, `queue.py`, `profiles.py`, `tools.py`, `cache.py`)
- `src/muc/tui/` — Textual TUI (`app.py`, `styles.tcss`, `widgets/status_bar.py`, `screens/modals.py`, `tabs/`: `sounds_tab.py`, `queue_tab.py`, `hotkeys_tab.py`, `settings_tab.py`, `tools_tab.py`)
- `src/muc/soundboard.py` — Sound directory scanning, validation, hotkey binding setup, and playback orchestration
- `src/muc/audio_manager.py` — Device discovery/validation, channel adjustment, volume scaling, `sounddevice` playback, and optional PTT hold/release
- `src/muc/push_to_talk.py` — `PushToTalkManager`, `normalize_ptt_key`, and `format_ptt_key`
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
- `src/muc/status_display.py` — Live Rich status panel for `muc cli listen`
- `src/muc/validators.py` — `SUPPORTED_FORMATS` (`.wav`, `.mp3`, `.ogg`, `.flac`), file/device validators
- `src/muc/exceptions.py` — `MUCError` hierarchy with `ErrorCode` ranges (`1xx` config, `2xx` device, `3xx` file, `4xx` hotkey, `9xx` general)
- `src/muc/logging_config.py` — Loguru setup (`~/.muc/logs/muc.log`)

## Development Workflow

Prefer `uv run` commands directly (works on Windows without `make`):

```bash
# Run targeted tests (mocked audio hardware)
uv run pytest tests/unit/test_<module>.py -q

# Run all tests with branch coverage (65% minimum enforced in pyproject.toml)
uv run pytest tests/ --cov=src/muc --cov-report=term-missing -q

# Lint, format check, and type check
uv run ruff check .
uv run ruff format --check .
uv run pyright

# Run CLI help
uv run muc --help
uv run muc cli --help

# Install optional YouTube downloader support (also requires ffmpeg in PATH)
uv sync --extra yt-dlp
```

`Makefile` targets: `make test`, `make coverage`, `make lint`, and `make release` (`tools/prepare_release.py`). Note:
- `make lint` runs `pre-commit install` and `pre-commit run -a` (AST/case/merge/TOML/debug/EOF/line-ending/whitespace checks, `ruff-check --fix`, `ruff-format`, and `codespell`; `.pre-commit-config.yaml` also defines `conventional-pre-commit` on `commit-msg`).
- `pyright` is configured in `pyproject.toml` (basic mode on `src/muc`) and run in CI (`.github/workflows/test.yml`), not in `.pre-commit-config.yaml`.

## Code Patterns & Conventions

- **Imports:** Both `src/muc/` modules and `tests/` use absolute `from muc.<mod>` imports (package root is `src/muc` via Hatchling).
- **CLI commands:** Add commands in `src/muc/commands/` using `rich-click`, type hints, docstrings, and `register_commands(cli_group)`, registered on `cli_commands` in `src/muc/cli.py` (`muc cli <cmd>`). Use `get_app_context(ctx)` from `muc.context`, and only access `app.soundboard` when the command needs the scanned sound library; use `app.profile_manager`, `app.queue_manager`, `app.metadata_manager`, `app.hotkey_manager`, `app.ptt_manager`, or `app.audio_manager` directly otherwise.
- **TUI:** `MUCApp` forces `Console(quiet=True)` so manager Rich prints never corrupt Textual's terminal. Use `@work(thread=True)` for blocking audio/IO work and `call_from_thread(...)` to bridge `pynput` callbacks onto Textual's event loop.
- **Error handling:** Raise subclasses of `MUCError` from `src/muc/exceptions.py` with a clear `message`, recovery `suggestion`, and `details` dict.
- **Style:**
  - Type hints on all functions including return types; line length `120` (`pyproject.toml`).
  - Google-style docstrings with `Args:` / `Returns:` / `Raises:` sections.
  - Rich markup for CLI output: `[green]✓[/green]`, `[red]✗[/red]`, `[yellow]⚠[/yellow]`.
  - Config, metadata, queue, playlists, scan cache, and logs live under `~/.muc/`.

## Testing

- **No hardware required:** `tests/conftest.py` installs a fallback `sounddevice` stub when PortAudio is unavailable and provides `mock_audio_manager`, `mock_sounddevice`, `mock_soundfile`, `mock_device_validation`, `mock_audio_validation`, `mock_pynput` (patches both `muc.soundboard.keyboard` and `muc.push_to_talk.keyboard`), and `temp_sounds_dir`. Pure factories live in `tests/helpers.py`.
- **Home directory & logging isolation:** Autouse `isolate_muc_home` redirects `Path.home()`, `HOME`/`USERPROFILE`, and `LOG_DIR`/`LOG_FILE` to `tmp_path`; autouse `reset_loguru` resets Loguru after every test. When writing standalone scripts or explicit path tests, pass temporary paths so real `~/.muc/` is untouched.
- **Suites & configuration:** Unit tests (`tests/unit/`, including `test_tui.py` using `app.run_test`), CLI integration tests (`tests/integration/test_cli.py` invoking `["cli", ...]`), and benchmarks (`tests/benchmarks/test_performance.py`). Markers `@pytest.mark.slow` and `@pytest.mark.integration` (`--strict-markers`); `branch = true` coverage with `fail_under = 65`.

## Where to Add New Features

- **CLI command:** Add to `src/muc/commands/<module>.py` (registered on `cli_commands` in `src/muc/cli.py`) and cover in `tests/integration/test_cli.py`.
- **TUI tab/widget/modal:** Add under `src/muc/tui/` (wired into `src/muc/tui/app.py`) and cover in `tests/unit/test_tui.py`.
- **Domain manager:** Create `src/muc/<feature>.py` with unit tests in `tests/unit/test_<feature>.py`.
- **Exception:** Add to `ErrorCode` and `MUCError` subclasses in `src/muc/exceptions.py`.

## Keeping Documentation Up to Date (Mandatory)

Whenever you add a feature, fix a bug that changes behavior or invariants, or modify CLI commands, TUI screens/bindings, module APIs, config schemas, error codes, or test fixtures/tooling, update the affected docs in the same task:

- Architecture, runtime flow, playback/PTT/hotkey lifecycle, `~/.muc/` schemas, or subtle bug-fix invariants → [docs/ai/architecture.md](docs/ai/architecture.md)
- New/changed module, public class/function signature, or `ErrorCode` → [docs/ai/modules.md](docs/ai/modules.md)
- New/changed CLI command/option or TUI tab/modal/binding/widget → [docs/ai/interfaces.md](docs/ai/interfaces.md) (and [README.md](README.md) if user-facing)
- New/changed test fixture, helper, marker, lint/typecheck, or CI setup → [docs/ai/testing.md](docs/ai/testing.md)
- Structural module layout, workflow, or convention changes → `AGENTS.md`

# MUC Testing & Quality Checks

Quick reference for running tests, writing isolated mocked tests, and matching CI checks.

## Test Layout

- `tests/conftest.py` — PortAudio fallback stub, autouse isolation fixtures, shared mocks.
- `tests/helpers.py` — Pure factory helpers (no fixtures).
- `tests/integration/test_cli.py` — End-to-end Click CLI tests (`CliRunner`).
- `tests/benchmarks/test_performance.py` — Performance benchmarks.
- `tests/unit/`:
  - `test_audio_manager.py`, `test_audio_tools.py`, `test_cache.py`, `test_config_transfer.py`, `test_downloader.py`, `test_exceptions.py`, `test_hotkey_manager.py`, `test_logging_config.py`, `test_metadata.py`, `test_profile_manager.py`, `test_push_to_talk.py`, `test_queue_manager.py`, `test_scan_cache.py`, `test_search.py`, `test_soundboard.py`, `test_sounds_directories.py`, `test_status_display.py`, `test_tui.py`, `test_validators.py`

## `tests/conftest.py` Fixtures & Gotchas

- **PortAudio fallback stub**: `_ensure_sounddevice_importable()` runs at import time and inserts a `sys.modules["sounddevice"]` stub if PortAudio cannot initialize.
- **Autouse fixtures**:
  - `isolate_muc_home`: redirects `Path.home()`, `HOME`, `USERPROFILE`, `muc.logging_config.LOG_DIR`, and `muc.logging_config.LOG_FILE` to `tmp_path` so real `~/.muc/` is never touched.
  - `reset_loguru`: calls `reset_logging()` after every test.
- **Hardware/I/O mock fixtures & patch targets**:
  - `mock_device_list`: 5 devices — `0`: Speakers (2 out), `1`: Microphone (0 out), `2`: CABLE Input (8 out), `3`: CABLE Output (0 out), `4`: Headphones (2 out).
  - `mock_sounddevice`: patches `muc.audio_manager.sd`.
  - `mock_soundfile`: patches `muc.audio_manager.sf` (returns 1s stereo float32 @ 44100 Hz).
  - `mock_device_validation`: patches `muc.audio_manager.validate_device`.
  - `mock_audio_validation`: patches `muc.soundboard.validate_audio_file_safe`.
  - `mock_pynput`: patches **both** `muc.soundboard.keyboard` and `muc.push_to_talk.keyboard`.
  - `mock_audio_manager`: `MagicMock` with `console`, `play_audio=True`, `stop_audio`, `output_device_id=2`, `volume=1.0`.
  - `temp_sounds_dir`: creates `sound1.wav`, `sound2.mp3`, `sound3.ogg`, `subdir/sound4.flac`.
  - `console`: recording Rich `Console(force_terminal=True, width=120, record=True)`.

## `tests/helpers.py` Builders

Pure helper functions for unit/integration tests:
`make_audio_file_info`, `make_device_info`, `make_cached_audio`, `make_query_devices_side_effect`, `touch_files`, `make_sound_dir`, `write_json`, `read_json`, `make_recording_console`.

## Testing Recipes

- **CLI commands**: Invoke with the `"cli"` group prefix:
  ```python
  CliRunner().invoke(cli, ["cli", "sounds"])
  ```
- **TUI tests** (`tests/unit/test_tui.py`): Run inside `asyncio.run(...)` with Textual's pilot (no `pytest-asyncio` dependency):
  ```python
  async with app.run_test(size=(120, 40)) as pilot:
      await pilot.pause()
  ```
- **Markers & coverage** (`pyproject.toml`):
  - `--strict-markers`; registered markers: `@pytest.mark.slow`, `@pytest.mark.integration`.
  - `branch = true`, `source = ["src/muc"]`, `fail_under = 65`.

## Commands (Tests, Lint, Typecheck, Release)

```bash
# Targeted unit/integration test (preferred during iteration)
uv run pytest tests/unit/test_<module>.py -q

# Full test suite with branch coverage (matches CI)
uv run pytest tests/ --cov=src/muc --cov-report=term-missing -q

# Lint & formatting (ruff config in pyproject.toml)
uv run ruff check .
uv run ruff format --check .

# Type checking (basic mode, src/muc only; runs in CI test.yml, not pre-commit)
uv run pyright

# Pre-commit hooks (.pre-commit-config.yaml: AST/EOF/EOL/whitespace, ruff, codespell)
uv run pre-commit run --files <paths>
# or all files via Makefile:
make lint

# Release version bump (updates pyproject.toml)
uv run python tools/prepare_release.py
# or: make release
```

CI workflows:
- `.github/workflows/test.yml`: matrix `ubuntu-latest` / `windows-latest` × Python `3.11`, `3.12`, `3.13`; runs `pytest --cov`, `ruff check .`, and `pyright`.
- `.github/workflows/lint.yml`: runs `pre-commit/action` on Python `3.13` (default-stage hooks from `.pre-commit-config.yaml`; `conventional-pre-commit` is configured for local `commit-msg` hooks only).

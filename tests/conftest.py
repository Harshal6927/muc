# ruff: noqa: DOC201, DOC402
"""Shared pytest fixtures for MUC tests."""

import importlib
import sys
import types
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from rich.console import Console


def _ensure_sounddevice_importable() -> None:
    """Install a fallback sounddevice stub when PortAudio cannot initialize."""
    if "sounddevice" in sys.modules:
        return
    try:
        importlib.import_module("sounddevice")
    except Exception as exc:
        if not isinstance(exc, OSError) and type(exc).__name__ != "PortAudioError":
            raise

        class _PortAudioError(Exception):
            """Fallback PortAudioError when PortAudio is unavailable."""

        def _query_devices(device: int | str | None = None, kind: str | None = None) -> list[dict[str, Any]]:
            """Mimic sounddevice.query_devices when no PortAudio backend is available."""
            if device is not None:
                raise ValueError(f"No audio device available: {device}")
            return []

        stub = types.ModuleType("sounddevice")
        stub.PortAudioError = _PortAudioError  # type: ignore[attr-defined]
        stub.query_devices = MagicMock(side_effect=_query_devices)  # type: ignore[attr-defined]
        stub.query_hostapis = MagicMock(return_value=[])  # type: ignore[attr-defined]
        stub.play = MagicMock()  # type: ignore[attr-defined]
        stub.stop = MagicMock()  # type: ignore[attr-defined]
        stub.get_stream = MagicMock(  # type: ignore[attr-defined]
            side_effect=RuntimeError("play()/rec()/playrec() was not called yet"),
        )
        sys.modules["sounddevice"] = stub


_ensure_sounddevice_importable()

import sounddevice as sd  # noqa: E402

from muc.exceptions import DeviceNoOutputError, DeviceNotFoundError  # noqa: E402
from muc.logging_config import reset_logging  # noqa: E402
from muc.validators import AudioFileInfo, DeviceInfo  # noqa: E402

from .helpers import (  # noqa: E402
    make_audio_file_info,
    make_device_info,
    make_query_devices_side_effect,
    make_recording_console,
    make_sound_dir,
)


@pytest.fixture(autouse=True)
def isolate_muc_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate ~/.muc, HOME/USERPROFILE, and log paths to a per-test temporary directory."""
    log_dir = tmp_path / ".muc" / "logs"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr("muc.logging_config.LOG_DIR", log_dir)
    monkeypatch.setattr("muc.logging_config.LOG_FILE", log_dir / "muc.log")


@pytest.fixture(autouse=True)
def reset_loguru() -> Iterator[None]:
    """Reset loguru logging between tests to avoid handler conflicts."""
    yield
    reset_logging()


@pytest.fixture
def console() -> Console:
    """Create a console that captures output for testing."""
    return make_recording_console(force_terminal=True, width=120)


@pytest.fixture
def temp_dir(tmp_path: Path) -> Path:
    """Provide a temporary directory for test files."""
    return tmp_path


@pytest.fixture
def temp_config_file(temp_dir: Path) -> Path:
    """Create a temporary config file path."""
    config_dir = temp_dir / ".muc"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / "config.json"


@pytest.fixture
def sample_config_data() -> dict:
    """Sample configuration data for testing."""
    return {
        "output_device_id": 5,
        "sounds_dir": "/path/to/sounds",
        "volume": 0.75,
    }


@pytest.fixture
def temp_sounds_dir(temp_dir: Path) -> Path:
    """Create a temporary sounds directory with sample placeholder files."""
    return make_sound_dir(
        temp_dir,
        "sounds",
        ["sound1.wav", "sound2.mp3", "sound3.ogg", "subdir/sound4.flac"],
    )


@pytest.fixture
def mock_audio_validation() -> Iterator[None]:
    """Mock audio file validation to allow dummy files in tests."""

    def mock_validate(file_path: Path) -> AudioFileInfo:
        """Return mock validation info for any supported audio file."""
        return make_audio_file_info(file_path)

    with patch("muc.soundboard.validate_audio_file_safe", side_effect=mock_validate):
        yield


@pytest.fixture
def mock_device_validation(mock_device_list: list[dict[str, int | str]]) -> Iterator[None]:
    """Mock device validation for audio manager tests."""

    def mock_validate(device_id: int) -> DeviceInfo:
        """Return mock validation info for devices.

        Raises:
            DeviceNotFoundError: If device ID is out of range.
            DeviceNoOutputError: If device has no output channels.

        """
        if device_id < 0 or device_id >= len(mock_device_list):
            raise DeviceNotFoundError(
                message=f"Device ID {device_id} not found",
                details={"device_id": device_id},
            )

        device = mock_device_list[device_id]
        if device["max_output_channels"] == 0:
            raise DeviceNoOutputError(
                message=f"Device '{device['name']}' has no output channels",
                suggestion="Select a device with output capability",
                details={"device_name": str(device["name"])},
            )

        return make_device_info(
            device_id=device_id,
            name=str(device["name"]),
            input_channels=int(device["max_input_channels"]),
            output_channels=int(device["max_output_channels"]),
        )

    with patch("muc.audio_manager.validate_device", side_effect=mock_validate):
        yield


@pytest.fixture
def mock_device_list() -> list[dict[str, int | str]]:
    """Mock device list for testing."""
    return [
        {"name": "Speakers (Realtek)", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "Microphone (Realtek)", "max_input_channels": 2, "max_output_channels": 0},
        {"name": "CABLE Input (VB-Audio Virtual Cable)", "max_input_channels": 0, "max_output_channels": 8},
        {"name": "CABLE Output (VB-Audio Virtual Cable)", "max_input_channels": 8, "max_output_channels": 0},
        {"name": "Headphones (USB Audio)", "max_input_channels": 0, "max_output_channels": 2},
    ]


@pytest.fixture
def mock_sounddevice(mock_device_list: list[dict[str, int | str]]) -> Iterator[MagicMock]:
    """Mock sounddevice module for testing without audio hardware."""
    with patch("muc.audio_manager.sd") as mock_sd:
        mock_sd.PortAudioError = sd.PortAudioError
        mock_sd.query_devices = MagicMock(
            side_effect=make_query_devices_side_effect(mock_device_list, raise_value_error=True),
        )
        mock_sd.play = MagicMock()
        mock_sd.stop = MagicMock()
        mock_sd.get_stream = MagicMock(
            side_effect=RuntimeError("play()/rec()/playrec() was not called yet"),
        )

        yield mock_sd


@pytest.fixture
def mock_soundfile() -> Iterator[MagicMock]:
    """Mock soundfile module for testing without actual audio files."""
    with patch("muc.audio_manager.sf") as mock_sf:
        # Return stereo audio data by default (1 second at 44100Hz)
        rng = np.random.default_rng()
        mock_sf.read.return_value = (
            rng.random((44100, 2), dtype=np.float32),
            44100,
        )
        yield mock_sf


@pytest.fixture
def mock_pynput() -> Iterator[MagicMock]:
    """Mock pynput keyboard module for testing hotkey listeners and PTT controller."""
    with patch("muc.soundboard.keyboard") as mock_kb, patch("muc.push_to_talk.keyboard", mock_kb):
        mock_listener = MagicMock()
        mock_kb.GlobalHotKeys.return_value = mock_listener
        mock_kb.Controller.return_value = MagicMock()
        yield mock_kb


@pytest.fixture
def mock_audio_manager(console: Console) -> MagicMock:
    """Create a mock AudioManager for Soundboard tests."""
    mock_manager = MagicMock()
    mock_manager.console = console
    mock_manager.play_audio = MagicMock(return_value=True)
    mock_manager.stop_audio = MagicMock()
    mock_manager.output_device_id = 2
    mock_manager.volume = 1.0
    return mock_manager

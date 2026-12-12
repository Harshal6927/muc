# Copyright (c) 2025. All rights reserved.
"""Shared pure helper functions for MUC test suites."""

import json
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import numpy as np
from rich.console import Console

from muc.cache import CachedAudio
from muc.validators import AudioFileInfo, DeviceInfo


def make_audio_file_info(
    path: Path,
    *,
    duration: float = 1.0,
    sample_rate: int = 44100,
    channels: int = 2,
    fmt: str = "WAV",
    is_valid: bool = True,
    error: str | None = None,
) -> AudioFileInfo:
    """Create an AudioFileInfo instance with sensible defaults.

    Args:
        path: Path to the audio file.
        duration: Duration in seconds.
        sample_rate: Sample rate in Hz.
        channels: Number of audio channels.
        fmt: Audio format label.
        is_valid: Whether the file passed validation.
        error: Optional validation error message.

    Returns:
        Constructed AudioFileInfo instance.

    """
    return AudioFileInfo(
        path=path,
        duration=duration,
        sample_rate=sample_rate,
        channels=channels,
        format=fmt,
        is_valid=is_valid,
        error=error,
    )


def make_device_info(
    device_id: int = 0,
    name: str = "Speakers (Realtek)",
    *,
    input_channels: int = 0,
    output_channels: int = 2,
    is_valid_output: bool | None = None,
    hostapi: str | None = None,
) -> DeviceInfo:
    """Create a DeviceInfo instance with sensible defaults.

    Args:
        device_id: Device index.
        name: Device name.
        input_channels: Number of input channels.
        output_channels: Number of output channels.
        is_valid_output: Explicit output validity flag; defaults to ``output_channels > 0``.
        hostapi: Optional host API name.

    Returns:
        Constructed DeviceInfo instance.

    """
    valid_output = output_channels > 0 if is_valid_output is None else is_valid_output
    return DeviceInfo(
        id=device_id,
        name=name,
        input_channels=input_channels,
        output_channels=output_channels,
        is_valid_output=valid_output,
        hostapi=hostapi,
    )


def make_cached_audio(
    data: np.ndarray | None = None,
    path: str | Path = "test.wav",
    *,
    samplerate: int = 44100,
) -> CachedAudio:
    """Create a CachedAudio instance from an array or default sample.

    Args:
        data: Audio sample array; defaults to a single float32 sample.
        path: Path or filename associated with the cached entry.
        samplerate: Audio sample rate in Hz.

    Returns:
        Constructed CachedAudio instance.

    """
    audio_data = np.array([[0.1]], dtype=np.float32) if data is None else data
    return CachedAudio(
        data=audio_data,
        samplerate=samplerate,
        size_bytes=audio_data.nbytes,
        path=Path(path),
    )


def make_query_devices_side_effect(
    devices: list[dict[str, Any]],
    *,
    raise_value_error: bool = False,
) -> Callable[[int | None], Any]:
    """Build a side-effect callback mimicking ``sounddevice.query_devices``.

    Args:
        devices: List of device metadata dicts.
        raise_value_error: Raise ValueError on out-of-range indices instead of IndexError.

    Returns:
        Callable accepting an optional device index.

    """

    def query_devices(idx: int | None = None) -> Any:
        if idx is None:
            return devices
        if raise_value_error and not (0 <= idx < len(devices)):
            msg = f"Invalid device index: {idx}"
            raise ValueError(msg)
        return devices[idx]

    return query_devices


def touch_files(directory: Path, relative_paths: Iterable[str]) -> list[Path]:
    """Create empty files under ``directory``, creating parent directories as needed.

    Args:
        directory: Root directory for created files.
        relative_paths: Relative file paths to touch.

    Returns:
        List of created file paths.

    """
    created: list[Path] = []
    for rel_path in relative_paths:
        target = directory / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
        created.append(target)
    return created


def make_sound_dir(parent: Path, name: str = "sounds", filenames: Iterable[str] = ()) -> Path:
    """Create a directory under ``parent`` and optionally populate it with empty files.

    Args:
        parent: Parent directory.
        name: Subdirectory name to create.
        filenames: Optional relative filenames to touch inside the directory.

    Returns:
        Path to the created directory.

    """
    sound_dir = parent / name
    sound_dir.mkdir(parents=True, exist_ok=True)
    if filenames:
        touch_files(sound_dir, filenames)
    return sound_dir


def write_json(path: Path, data: Any) -> Path:
    """Write JSON-serializable data to ``path``, creating parent directories.

    Args:
        path: Target JSON file path.
        data: JSON-serializable payload.

    Returns:
        The written file path.

    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def read_json(path: Path) -> Any:
    """Read and parse UTF-8 JSON content from ``path``.

    Args:
        path: JSON file path to read.

    Returns:
        Parsed JSON value.

    """
    return json.loads(path.read_text(encoding="utf-8"))


def make_recording_console(*, force_terminal: bool = False, width: int = 120) -> Console:
    """Create a Rich Console configured for capturing rendered output in tests.

    Args:
        force_terminal: Whether to force ANSI terminal mode.
        width: Console width in columns.

    Returns:
        Recording Console instance.

    """
    return Console(force_terminal=force_terminal, width=width, record=True)

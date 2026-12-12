# Copyright (c) 2025. All rights reserved.
"""Unit tests for audio_tools module."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from muc.audio_tools import AudioNormalizer, AudioTrimmer
from tests.helpers import touch_files


def _make_stereo_audio(
    *,
    duration: int = 1,
    amplitude: float = 0.5,
    samplerate: int = 44100,
    seed: int = 42,
) -> tuple[np.ndarray, int]:
    """Create deterministic random stereo float32 audio data."""
    rng = np.random.default_rng(seed)
    data = rng.random((samplerate * duration, 2), dtype=np.float32) * amplitude
    return data, samplerate


def _run_trim(
    trimmer: AudioTrimmer,
    input_file: Path,
    audio_data: tuple[np.ndarray, int],
    **kwargs: Any,
) -> tuple[Path, MagicMock]:
    """Run ``trimmer.trim`` with ``soundfile.read`` and ``soundfile.write`` patched."""
    data, samplerate = audio_data
    with (
        patch("muc.audio_tools.sf.read", return_value=(data, samplerate)),
        patch("muc.audio_tools.sf.write") as mock_write,
    ):
        result = trimmer.trim(input_file, **kwargs)
    return result, mock_write


def _analyze_audio(
    temp_dir: Path,
    data: np.ndarray,
    *,
    filename: str = "test.wav",
    samplerate: int = 44100,
) -> dict[str, Any]:
    """Create a placeholder file and run ``AudioNormalizer.analyze`` with mocked ``sf.read``."""
    test_file = temp_dir / filename
    test_file.touch()
    with patch("muc.audio_tools.sf.read", return_value=(data, samplerate)):
        return AudioNormalizer.analyze(test_file)


def _run_normalize(
    normalizer: AudioNormalizer,
    input_file: Path,
    data: np.ndarray,
    *,
    samplerate: int = 44100,
    **kwargs: Any,
) -> tuple[Path, MagicMock]:
    """Run ``normalizer.normalize`` with ``soundfile.read`` and ``soundfile.write`` patched."""
    with (
        patch("muc.audio_tools.sf.read", return_value=(data, samplerate)),
        patch("muc.audio_tools.sf.write") as mock_write,
    ):
        result = normalizer.normalize(input_file, **kwargs)
    return result, mock_write


@pytest.fixture
def trimmer() -> AudioTrimmer:
    """Create an AudioTrimmer instance."""
    return AudioTrimmer()


@pytest.fixture
def normalizer() -> AudioNormalizer:
    """Create an AudioNormalizer instance."""
    return AudioNormalizer()


@pytest.fixture
def input_wav(temp_dir: Path) -> Path:
    """Create a placeholder ``input.wav`` file."""
    path = temp_dir / "input.wav"
    path.touch()
    return path


@pytest.fixture
def batch_wav_files(temp_dir: Path) -> list[Path]:
    """Create 3 placeholder WAV files for batch normalization tests."""
    return touch_files(temp_dir, [f"file{i}.wav" for i in range(3)])


class TestAudioTrimmerParseTimeToSeconds:
    """Tests for AudioTrimmer.parse_time_to_seconds method."""

    def test_parses_seconds_only(self) -> None:
        """Should parse seconds-only format."""
        assert AudioTrimmer.parse_time_to_seconds("30") == 30.0
        assert AudioTrimmer.parse_time_to_seconds("0") == 0.0
        assert AudioTrimmer.parse_time_to_seconds("120") == 120.0

    def test_parses_seconds_with_decimal(self) -> None:
        """Should parse seconds with decimal."""
        assert AudioTrimmer.parse_time_to_seconds("30.5") == 30.5
        assert AudioTrimmer.parse_time_to_seconds("0.25") == 0.25

    def test_parses_minutes_seconds(self) -> None:
        """Should parse MM:SS format."""
        assert AudioTrimmer.parse_time_to_seconds("1:30") == 90.0
        assert AudioTrimmer.parse_time_to_seconds("2:00") == 120.0
        assert AudioTrimmer.parse_time_to_seconds("0:45") == 45.0

    def test_parses_minutes_seconds_with_decimal(self) -> None:
        """Should parse MM:SS.ms format."""
        assert AudioTrimmer.parse_time_to_seconds("1:30.5") == 90.5
        assert AudioTrimmer.parse_time_to_seconds("0:00.25") == 0.25

    def test_parses_hours_minutes_seconds(self) -> None:
        """Should parse HH:MM:SS format."""
        assert AudioTrimmer.parse_time_to_seconds("1:00:00") == 3600.0
        assert AudioTrimmer.parse_time_to_seconds("0:01:30") == 90.0
        assert AudioTrimmer.parse_time_to_seconds("1:30:45") == 5445.0

    def test_handles_whitespace(self) -> None:
        """Should handle leading/trailing whitespace."""
        assert AudioTrimmer.parse_time_to_seconds("  30  ") == 30.0
        assert AudioTrimmer.parse_time_to_seconds("  1:30  ") == 90.0

    def test_raises_on_invalid_format(self) -> None:
        """Should raise ValueError for invalid format."""
        with pytest.raises(ValueError):
            AudioTrimmer.parse_time_to_seconds("1:2:3:4")


class TestAudioTrimmerFormatSeconds:
    """Tests for AudioTrimmer.format_seconds method."""

    def test_formats_seconds(self) -> None:
        """Should format seconds to M:SS.ms format."""
        assert AudioTrimmer.format_seconds(30) == "0:30.00"
        assert AudioTrimmer.format_seconds(90) == "1:30.00"
        assert AudioTrimmer.format_seconds(0) == "0:00.00"

    def test_formats_with_milliseconds(self) -> None:
        """Should include milliseconds."""
        assert AudioTrimmer.format_seconds(30.5) == "0:30.50"
        assert AudioTrimmer.format_seconds(90.25) == "1:30.25"

    def test_formats_large_values(self) -> None:
        """Should handle large values."""
        assert AudioTrimmer.format_seconds(3600) == "60:00.00"  # 1 hour


class TestAudioTrimmerGetDuration:
    """Tests for AudioTrimmer.get_duration method."""

    def test_returns_duration(self, trimmer: AudioTrimmer, temp_dir: Path) -> None:
        """Should return file duration."""
        test_file = temp_dir / "test.wav"
        test_file.touch()

        mock_info = MagicMock()
        mock_info.duration = 5.5

        with patch("muc.audio_tools.sf.info", return_value=mock_info):
            result = trimmer.get_duration(test_file)

        assert result == 5.5


class TestAudioTrimmerTrim:
    """Tests for AudioTrimmer.trim method."""

    @pytest.fixture
    def mock_audio_data(self) -> tuple[np.ndarray, int]:
        """Create mock stereo audio data (5 seconds at 44100Hz)."""
        return _make_stereo_audio(duration=5, amplitude=1.0)

    def test_trims_audio(
        self,
        trimmer: AudioTrimmer,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should trim audio to specified range."""
        result, mock_write = _run_trim(trimmer, input_wav, mock_audio_data, start=1.0, end=3.0)

        assert result.name == "input_trimmed.wav"
        mock_write.assert_called_once()
        written_data = mock_write.call_args[0][1]
        assert len(written_data) == 88200

    def test_trims_with_custom_output(
        self,
        trimmer: AudioTrimmer,
        temp_dir: Path,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should use custom output path when provided."""
        output_file = temp_dir / "output.wav"
        result, _ = _run_trim(trimmer, input_wav, mock_audio_data, output_path=output_file, start=0, end=1.0)

        assert result == output_file

    def test_trims_to_end_when_no_end_specified(
        self,
        trimmer: AudioTrimmer,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should trim to end of file when end is not specified."""
        _, mock_write = _run_trim(trimmer, input_wav, mock_audio_data, start=3.0)

        written_data = mock_write.call_args[0][1]
        assert len(written_data) == 88200

    def test_raises_on_start_exceeds_duration(
        self,
        trimmer: AudioTrimmer,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should raise ValueError when start exceeds duration."""
        with pytest.raises(ValueError, match="exceeds audio duration"):
            _run_trim(trimmer, input_wav, mock_audio_data, start=10.0)

    def test_raises_on_start_after_end(
        self,
        trimmer: AudioTrimmer,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should raise ValueError when start is after end."""
        with pytest.raises(ValueError, match="Start time must be before end time"):
            _run_trim(trimmer, input_wav, mock_audio_data, start=3.0, end=1.0)

    def test_raises_on_negative_start(self, trimmer: AudioTrimmer, input_wav: Path) -> None:
        """Should raise ValueError when start time is negative."""
        with pytest.raises(ValueError, match="Start time cannot be negative"):
            trimmer.trim(input_wav, start=-1.0)

    def test_raises_on_negative_end(self, trimmer: AudioTrimmer, input_wav: Path) -> None:
        """Should raise ValueError when end time is negative."""
        with pytest.raises(ValueError, match="End time cannot be negative"):
            trimmer.trim(input_wav, start=0, end=-0.5)

    def test_treats_zero_end_as_zero_not_none(
        self,
        trimmer: AudioTrimmer,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should not treat end=0 as None (end of file)."""
        with pytest.raises(ValueError, match="Start time must be before end time"):
            _run_trim(trimmer, input_wav, mock_audio_data, start=0, end=0.0)

    def test_applies_fade_in(
        self,
        trimmer: AudioTrimmer,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should apply fade in effect."""
        data, _ = mock_audio_data
        _, mock_write = _run_trim(trimmer, input_wav, mock_audio_data, start=0, end=2.0, fade_in=0.5)

        written_data = mock_write.call_args[0][1]
        assert abs(written_data[0, 0]) < abs(data[0, 0])

    def test_applies_fade_out(
        self,
        trimmer: AudioTrimmer,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should apply fade out effect."""
        _, mock_write = _run_trim(trimmer, input_wav, mock_audio_data, start=0, end=2.0, fade_out=0.5)

        written_data = mock_write.call_args[0][1]
        assert abs(written_data[-1, 0]) < 0.01


class TestAudioNormalizerAnalyze:
    """Tests for AudioNormalizer.analyze method."""

    def test_analyzes_stereo_audio(self, temp_dir: Path) -> None:
        """Should analyze stereo audio levels."""
        data, _ = _make_stereo_audio()
        result = _analyze_audio(temp_dir, data)

        for key in ("peak", "peak_db", "rms", "rms_db", "duration", "samplerate", "channels"):
            assert key in result

        assert result["channels"] == 2
        assert result["samplerate"] == 44100
        assert result["peak"] > 0
        assert result["rms"] > 0

    def test_analyzes_mono_audio(self, temp_dir: Path) -> None:
        """Should analyze mono audio levels."""
        data = np.random.default_rng(42).random(44100, dtype=np.float32) * 0.8
        result = _analyze_audio(temp_dir, data)

        assert result["channels"] == 1

    def test_handles_silent_audio(self, temp_dir: Path) -> None:
        """Should handle silent audio (all zeros)."""
        result = _analyze_audio(temp_dir, np.zeros((44100, 2), dtype=np.float32))

        assert result["peak"] == 0.0
        assert result["peak_db"] == float("-inf")

    def test_analyzes_panned_stereo_audio(self, temp_dir: Path) -> None:
        """Should report true channel peak and RMS for panned stereo audio."""
        data = np.array([[0.8, 0.0], [0.8, 0.0]], dtype=np.float32)
        result = _analyze_audio(temp_dir, data, filename="panned.wav")

        assert result["peak"] == pytest.approx(0.8)
        assert result["rms"] == pytest.approx(np.sqrt(0.32))

    def test_analyzes_antiphase_stereo_audio(self, temp_dir: Path) -> None:
        """Should not cancel out-of-phase stereo channels during analysis."""
        data = np.array([[0.8, -0.8], [-0.8, 0.8]], dtype=np.float32)
        result = _analyze_audio(temp_dir, data, filename="antiphase.wav")

        assert result["peak"] == pytest.approx(0.8)
        assert result["rms"] == pytest.approx(0.8)


class TestAudioNormalizerNormalize:
    """Tests for AudioNormalizer.normalize method."""

    @pytest.fixture
    def mock_audio_data(self) -> tuple[np.ndarray, int]:
        """Create mock audio data with peak at 0.5 (-6 dB)."""
        return _make_stereo_audio()

    def test_normalizes_to_target_peak(
        self,
        normalizer: AudioNormalizer,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should normalize to target peak level."""
        data, _ = mock_audio_data
        result, mock_write = _run_normalize(normalizer, input_wav, data, target_db=-3.0, mode="peak")

        assert result.name == "input_normalized.wav"
        mock_write.assert_called_once()

    def test_normalizes_with_rms_mode(
        self,
        normalizer: AudioNormalizer,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should normalize using RMS mode."""
        data, _ = mock_audio_data
        _, mock_write = _run_normalize(normalizer, input_wav, data, target_db=-12.0, mode="rms")

        mock_write.assert_called_once()

    def test_normalizes_in_place(
        self,
        normalizer: AudioNormalizer,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should overwrite original when in_place=True."""
        data, _ = mock_audio_data
        result, mock_write = _run_normalize(normalizer, input_wav, data, in_place=True)

        assert result == input_wav
        assert mock_write.call_args[0][0] == str(input_wav)

    def test_uses_custom_output_path(
        self,
        normalizer: AudioNormalizer,
        temp_dir: Path,
        input_wav: Path,
        mock_audio_data: tuple[np.ndarray, int],
    ) -> None:
        """Should use custom output path when provided."""
        output_file = temp_dir / "custom_output.wav"
        data, _ = mock_audio_data
        result, _ = _run_normalize(normalizer, input_wav, data, output_path=output_file)

        assert result == output_file

    def test_raises_on_silent_audio(self, normalizer: AudioNormalizer, temp_dir: Path) -> None:
        """Should raise ValueError for silent audio."""
        silent_file = temp_dir / "silent.wav"
        silent_file.touch()
        data = np.zeros((44100, 2), dtype=np.float32)

        with pytest.raises(ValueError, match="silent"):
            _run_normalize(normalizer, silent_file, data)

    def test_clips_to_prevent_distortion(self, normalizer: AudioNormalizer, input_wav: Path) -> None:
        """Should clip audio to prevent clipping distortion."""
        data, _ = _make_stereo_audio(amplitude=0.1)
        _, mock_write = _run_normalize(normalizer, input_wav, data, target_db=0.0)

        written_data = mock_write.call_args[0][1]
        assert np.all(written_data >= -1.0)
        assert np.all(written_data <= 1.0)

    def test_normalizes_panned_stereo_peak(self, normalizer: AudioNormalizer, temp_dir: Path) -> None:
        """Should normalize panned stereo based on true channel peak."""
        panned_file = temp_dir / "panned.wav"
        panned_file.touch()
        data = np.array([[0.8, 0.0], [0.8, 0.0]], dtype=np.float32)

        _, mock_write = _run_normalize(normalizer, panned_file, data, target_db=0.0, mode="peak")

        written_data = mock_write.call_args[0][1]
        assert np.max(np.abs(written_data)) == pytest.approx(1.0)
        assert written_data[0, 0] == pytest.approx(1.0)
        assert written_data[0, 1] == pytest.approx(0.0)

    @pytest.mark.parametrize("mode", ["peak", "rms"])
    def test_normalizes_antiphase_stereo(self, normalizer: AudioNormalizer, temp_dir: Path, mode: str) -> None:
        """Should normalize out-of-phase stereo without treating it as silent."""
        antiphase_file = temp_dir / "antiphase.wav"
        antiphase_file.touch()
        data = np.array([[0.8, -0.8], [-0.8, 0.8]], dtype=np.float32)

        _, mock_write = _run_normalize(normalizer, antiphase_file, data, target_db=0.0, mode=mode)

        written_data = mock_write.call_args[0][1]
        assert written_data[0, 0] == pytest.approx(1.0)
        assert written_data[0, 1] == pytest.approx(-1.0)


class TestAudioNormalizerNormalizeBatch:
    """Tests for AudioNormalizer.normalize_batch method."""

    def test_normalizes_multiple_files(self, normalizer: AudioNormalizer, batch_wav_files: list[Path]) -> None:
        """Should normalize multiple files."""
        data, samplerate = _make_stereo_audio()

        with (
            patch("muc.audio_tools.sf.read", return_value=(data, samplerate)),
            patch("muc.audio_tools.sf.write"),
        ):
            results = normalizer.normalize_batch(batch_wav_files)

        assert len(results) == 3

    def test_calls_progress_callback(self, normalizer: AudioNormalizer, batch_wav_files: list[Path]) -> None:
        """Should call progress callback for each file."""
        data, samplerate = _make_stereo_audio()
        callback = MagicMock()

        with (
            patch("muc.audio_tools.sf.read", return_value=(data, samplerate)),
            patch("muc.audio_tools.sf.write"),
        ):
            normalizer.normalize_batch(batch_wav_files, progress_callback=callback)

        assert callback.call_count == 3

    def test_continues_on_error(self, normalizer: AudioNormalizer, batch_wav_files: list[Path]) -> None:
        """Should continue processing after an error."""
        data, samplerate = _make_stereo_audio()
        silent_data = np.zeros((44100, 2), dtype=np.float32)

        call_count = [0]

        def mock_read(_path: str) -> tuple[np.ndarray, int]:
            call_count[0] += 1
            if call_count[0] == 1:
                return silent_data, samplerate
            return data, samplerate

        with (
            patch("muc.audio_tools.sf.read", side_effect=mock_read),
            patch("muc.audio_tools.sf.write"),
        ):
            results = normalizer.normalize_batch(batch_wav_files)

        # Should have 2 successful results (skipped the silent file)
        assert len(results) == 2

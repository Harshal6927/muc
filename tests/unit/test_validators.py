"""Unit tests for validators module."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from muc.exceptions import (
    AudioFileCorruptedError,
    AudioFileNotFoundError,
    AudioFileUnsupportedError,
    DeviceNoOutputError,
    DeviceNotFoundError,
)
from muc.validators import (
    SUPPORTED_FORMATS,
    AudioFileInfo,
    DeviceInfo,
    validate_audio_file,
    validate_audio_file_safe,
    validate_device,
    validate_device_safe,
)
from tests.helpers import make_query_devices_side_effect


def _make_sf_info(
    *,
    duration: float = 1.0,
    samplerate: int = 44100,
    channels: int = 2,
    fmt: str = "WAV",
) -> MagicMock:
    """Create a mock ``soundfile.info`` return object."""
    info = MagicMock()
    info.duration = duration
    info.samplerate = samplerate
    info.channels = channels
    info.format = fmt
    return info


class TestSupportedFormats:
    """Tests for supported format constants."""

    def test_supported_formats(self) -> None:
        """Supported formats should include common audio types and be lowercase dotted extensions."""
        for fmt in (".wav", ".mp3", ".ogg", ".flac"):
            assert fmt in SUPPORTED_FORMATS
        assert ".m4a" not in SUPPORTED_FORMATS

        for fmt in SUPPORTED_FORMATS:
            assert fmt == fmt.lower()
            assert fmt.startswith(".")


class TestValidateAudioFile:
    """Tests for validate_audio_file function."""

    def test_file_not_found(self, temp_dir: Path) -> None:
        """Should raise AudioFileNotFoundError for missing files."""
        missing_file = temp_dir / "nonexistent.wav"

        with pytest.raises(AudioFileNotFoundError) as exc_info:
            validate_audio_file(missing_file)

        assert "nonexistent.wav" in exc_info.value.message
        assert exc_info.value.details["path"] == str(missing_file)

    @pytest.mark.parametrize("ext", [".xyz", ".m4a"])
    def test_unsupported_format(self, temp_dir: Path, ext: str) -> None:
        """Should raise AudioFileUnsupportedError for unsupported formats."""
        unsupported_file = temp_dir / f"test{ext}"
        unsupported_file.touch()

        with pytest.raises(AudioFileUnsupportedError) as exc_info:
            validate_audio_file(unsupported_file)

        assert ext in exc_info.value.message
        assert ".wav" in exc_info.value.suggestion

    def test_corrupted_file(self, temp_dir: Path) -> None:
        """Should raise AudioFileCorruptedError for unreadable files."""
        corrupted_file = temp_dir / "corrupted.wav"
        corrupted_file.write_bytes(b"not a valid wav file")

        with pytest.raises(AudioFileCorruptedError) as exc_info:
            validate_audio_file(corrupted_file)

        assert "corrupted.wav" in exc_info.value.message

    def test_valid_file_mock(self, temp_dir: Path) -> None:
        """Should return AudioFileInfo for valid files (mocked)."""
        valid_file = temp_dir / "test.wav"
        valid_file.touch()
        mock_info = _make_sf_info(duration=2.5)

        with patch("muc.validators.sf.info", return_value=mock_info):
            result = validate_audio_file(valid_file)

        assert isinstance(result, AudioFileInfo)
        assert result.path == valid_file
        assert result.duration == 2.5
        assert result.sample_rate == 44100
        assert result.channels == 2
        assert result.is_valid is True


class TestValidateAudioFileSafe:
    """Tests for validate_audio_file_safe function."""

    @pytest.mark.parametrize("case", ["missing", "corrupted", "valid"])
    def test_validate_audio_file_safe(self, temp_dir: Path, case: str) -> None:
        """Should return AudioFileInfo with expected validity without raising."""
        if case == "missing":
            target = temp_dir / "missing.wav"
            result = validate_audio_file_safe(target)
            assert result.is_valid is False
            assert result.error is not None
            assert result.path == target
        elif case == "corrupted":
            target = temp_dir / "bad.wav"
            target.write_bytes(b"invalid")
            result = validate_audio_file_safe(target)
            assert result.is_valid is False
            assert result.error is not None
        else:
            target = temp_dir / "good.wav"
            target.touch()
            mock_info = _make_sf_info(duration=1.0, samplerate=48000, channels=1)
            with patch("muc.validators.sf.info", return_value=mock_info):
                result = validate_audio_file_safe(target)
            assert result.is_valid is True
            assert result.error is None


class TestValidateDevice:
    """Tests for validate_device function."""

    @pytest.mark.parametrize(
        ("devices", "device_id", "expect_id_in_error"),
        [
            ([], -1, False),
            ([{"name": "Device 1", "max_input_channels": 0, "max_output_channels": 2}], 10, True),
        ],
    )
    def test_device_not_found(
        self,
        devices: list[dict[str, object]],
        device_id: int,
        expect_id_in_error: bool,
    ) -> None:
        """Should raise DeviceNotFoundError for negative or out-of-range device IDs."""
        with patch("muc.validators.sd.query_devices", return_value=devices):
            with pytest.raises(DeviceNotFoundError) as exc_info:
                validate_device(device_id)

            if expect_id_in_error:
                assert str(device_id) in exc_info.value.message or str(device_id) in str(exc_info.value.details)

    def test_device_no_output(self) -> None:
        """Should raise DeviceNoOutputError for input-only device."""
        mock_devices = [
            {"name": "Microphone", "max_input_channels": 2, "max_output_channels": 0},
        ]

        with patch("muc.validators.sd.query_devices", side_effect=make_query_devices_side_effect(mock_devices)):
            with pytest.raises(DeviceNoOutputError) as exc_info:
                validate_device(0)

            assert "Microphone" in exc_info.value.message

    def test_valid_device(self) -> None:
        """Should return DeviceInfo for valid output device."""
        mock_devices = [
            {"name": "Speakers", "max_input_channels": 0, "max_output_channels": 2},
        ]

        with patch("muc.validators.sd.query_devices", side_effect=make_query_devices_side_effect(mock_devices)):
            result = validate_device(0)

        assert isinstance(result, DeviceInfo)
        assert result.id == 0
        assert result.name == "Speakers"
        assert result.output_channels == 2
        assert result.is_valid_output is True
        assert result.hostapi is None

    def test_valid_device_with_hostapi(self) -> None:
        """Should populate hostapi when device dict and query_hostapis provide it."""
        mock_devices = [
            {"name": "Speakers", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 1},
        ]
        mock_hostapis = [
            {"name": "MME"},
            {"name": "Windows WASAPI"},
        ]

        with (
            patch("muc.validators.sd.query_devices", return_value=mock_devices),
            patch("muc.validators.sd.query_hostapis", return_value=mock_hostapis),
        ):
            result = validate_device(0)

        assert result.hostapi == "Windows WASAPI"

    def test_valid_device_hostapi_error_graceful(self) -> None:
        """Should fall back to hostapi=None when query_hostapis raises."""
        mock_devices = [
            {"name": "Speakers", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 0},
        ]

        with (
            patch("muc.validators.sd.query_devices", return_value=mock_devices),
            patch("muc.validators.sd.query_hostapis", side_effect=RuntimeError("PortAudio failure")),
        ):
            result = validate_device(0)

        assert result.hostapi is None


class TestValidateDeviceSafe:
    """Tests for validate_device_safe function."""

    @pytest.mark.parametrize(
        ("devices", "device_id", "expected_name"),
        [
            ([], 99, None),
            ([{"name": "Headphones", "max_input_channels": 0, "max_output_channels": 2}], 0, "Headphones"),
        ],
    )
    def test_validate_device_safe(
        self,
        devices: list[dict[str, object]],
        device_id: int,
        expected_name: str | None,
    ) -> None:
        """Should return DeviceInfo for valid devices and None for invalid ones."""
        with patch("muc.validators.sd.query_devices", side_effect=make_query_devices_side_effect(devices)):
            result = validate_device_safe(device_id)

        if expected_name is None:
            assert result is None
        else:
            assert result is not None
            assert result.name == expected_name

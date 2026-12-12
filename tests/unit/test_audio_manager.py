# Copyright (c) 2025. All rights reserved.
# ruff: noqa: ARG002
"""Unit tests for AudioManager class."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import sounddevice as sd
from rich.console import Console

from muc.audio_manager import AudioManager
from muc.cache import CachedAudio
from muc.validators import DeviceInfo


class TestAudioManagerDevices:
    """Tests for device listing and management."""

    def test_list_devices_returns_all_devices(self, console: Console, mock_sounddevice: MagicMock) -> None:
        """Should return list of all audio devices."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            devices = manager.list_devices()

            assert len(devices) == 5
            assert devices[0]["name"] == "Speakers (Realtek)"  # pyright: ignore[reportArgumentType]

    def test_find_virtual_cable_found(self, console: Console, mock_sounddevice: MagicMock) -> None:
        """Should find VB-Cable device when present."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            cable_id = manager.find_virtual_cable()

            # CABLE Input (VB-Audio) is at index 2
            assert cable_id == 2

    def test_find_virtual_cable_not_found(self, console: Console) -> None:
        """Should return None when no virtual cable exists."""
        # Device list without virtual cables
        non_virtual_devices = [
            {"name": "Speakers", "max_input_channels": 0, "max_output_channels": 2},
            {"name": "Microphone", "max_input_channels": 2, "max_output_channels": 0},
        ]

        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.query_devices.return_value = non_virtual_devices
            mock_sd.query_devices.side_effect = lambda idx=None: (
                non_virtual_devices if idx is None else non_virtual_devices[idx]
            )

            manager = AudioManager(console)
            cable_id = manager.find_virtual_cable()

            assert cable_id is None

    def test_find_virtual_cable_detects_voicemeeter(self, console: Console) -> None:
        """Should detect Voicemeeter as virtual cable."""
        voicemeeter_devices = [
            {"name": "Speakers", "max_input_channels": 0, "max_output_channels": 2},
            {"name": "VoiceMeeter Input", "max_input_channels": 0, "max_output_channels": 8},
        ]

        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.query_devices.return_value = voicemeeter_devices
            mock_sd.query_devices.side_effect = lambda idx=None: (
                voicemeeter_devices if idx is None else voicemeeter_devices[idx]
            )

            manager = AudioManager(console)
            cable_id = manager.find_virtual_cable()

            assert cable_id == 1

    def test_find_virtual_cable_queries_devices_once(self, console: Console, mock_sounddevice: MagicMock) -> None:
        """Should iterate devices directly without per-index query_devices calls."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            cable_id = manager.find_virtual_cable()

            assert cable_id == 2
            mock_sounddevice.query_devices.assert_called_once_with()

    def test_init_zero_cache_size_mb(self, console: Console) -> None:
        """Should preserve explicit zero cache size instead of falling back to default."""
        manager = AudioManager(console, cache_size_mb=0)
        assert manager._cache.max_size_bytes == 0


class TestAudioManagerDeviceIdentityAndResolution:
    """Tests for get_device_identity and resolve_output_device."""

    def test_get_device_identity_with_hostapi(self, console: Console) -> None:
        """Should return device name and host API name when available."""
        devices = [
            {"name": "Headphones (USB Audio)", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 1},
        ]
        hostapis = [{"name": "MME"}, {"name": "Windows WASAPI"}]

        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.query_devices.side_effect = lambda idx=None: devices if idx is None else devices[idx]
            mock_sd.query_hostapis.return_value = hostapis

            manager = AudioManager(console)
            assert manager.get_device_identity(0) == ("Headphones (USB Audio)", "Windows WASAPI")

    def test_get_device_identity_without_hostapi(self, console: Console, mock_sounddevice: MagicMock) -> None:
        """Should return (name, None) when device dict lacks hostapi."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            assert manager.get_device_identity(4) == ("Headphones (USB Audio)", None)

    def test_get_device_identity_falls_back_to_cached_device_info(self, console: Console) -> None:
        """Should fall back to cached _device_info name if querying device fails."""
        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.query_devices.side_effect = sd.PortAudioError("Unavailable")
            manager = AudioManager(console)
            manager._device_info = DeviceInfo(
                id=2,
                name="CABLE Input",
                input_channels=0,
                output_channels=8,
                is_valid_output=True,
            )

            assert manager.get_device_identity(2) == ("CABLE Input", None)

    def test_resolve_output_device_returns_none_when_unset(self, console: Console) -> None:
        """Should return None without querying devices when both ID and name are None."""
        with patch("muc.audio_manager.sd") as mock_sd:
            manager = AudioManager(console)
            assert manager.resolve_output_device(None, None) is None
            mock_sd.query_devices.assert_not_called()

    def test_resolve_output_device_shifted_usb_index_by_name_and_hostapi(self, console: Console) -> None:
        """Should find moved USB device by exact (name, hostapi) when stored index now points elsewhere."""
        devices = [
            {"name": "Speakers (Realtek)", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 0},
            {"name": "New Webcam Audio", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 0},
            {"name": "Headphones (USB Audio)", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 0},
            {"name": "Headphones (USB Audio)", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 1},
        ]
        hostapis = [{"name": "MME"}, {"name": "Windows WASAPI"}]

        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.query_devices.return_value = devices
            mock_sd.query_hostapis.return_value = hostapis

            manager = AudioManager(console)
            # Stored ID 1 now belongs to "New Webcam Audio"; USB device shifted to 2 (MME) and 3 (WASAPI)
            resolved = manager.resolve_output_device(1, "Headphones (USB Audio)", "Windows WASAPI")
            assert resolved == 3
            mock_sd.query_devices.assert_called_once_with()

    def test_resolve_output_device_falls_back_to_name_when_hostapi_missing(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should fall back to exact name match when hostapi info is unavailable."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            # Stored index 0 is Speakers, but stored name is Headphones (at index 4)
            resolved = manager.resolve_output_device(0, "Headphones (USB Audio)", "Windows WASAPI")
            assert resolved == 4

    def test_resolve_output_device_returns_none_when_named_device_unplugged(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should return None rather than a wrong device when named device is not present."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            assert manager.resolve_output_device(0, "Missing USB Device") is None

    def test_resolve_output_device_legacy_without_name_returns_id(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should return stored device_id when no device_name was stored."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            assert manager.resolve_output_device(0) == 0
            assert manager.resolve_output_device(99) == 99


class TestAudioManagerSetOutputDevice:
    """Tests for set_output_device method."""

    def test_set_output_device_valid(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_device_validation: MagicMock,
    ) -> None:
        """Should set valid output device successfully."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            result = manager.set_output_device(0)

            assert result is True
            assert manager.output_device_id == 0

    def test_set_output_device_no_output_channels(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_device_validation: MagicMock,
    ) -> None:
        """Should reject device with no output channels."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            # Device 1 is Microphone (input only)
            result = manager.set_output_device(1)

            assert result is False
            assert manager.output_device_id is None

    def test_set_output_device_invalid_id(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_device_validation: MagicMock,
    ) -> None:
        """Should reject invalid device ID."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            result = manager.set_output_device(999)

            assert result is False
            assert manager.output_device_id is None

    def test_set_output_device_negative_id(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_device_validation: MagicMock,
    ) -> None:
        """Should reject negative device ID."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            result = manager.set_output_device(-1)

            assert result is False
            assert manager.output_device_id is None

    def test_set_output_device_caches_device_info_and_clears_on_channel_change(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_device_validation: MagicMock,
    ) -> None:
        """Should cache DeviceInfo and clear audio cache when output channel count changes."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            assert manager.device_info is None

            assert manager.set_output_device(0) is True  # 2 channels
            assert manager.device_info == DeviceInfo(
                id=0,
                name="Speakers (Realtek)",
                input_channels=0,
                output_channels=2,
                is_valid_output=True,
            )

            dummy = np.zeros((4, 2), dtype=np.float32)
            manager._cache.put("sound.wav", CachedAudio(dummy, 44100, dummy.nbytes, Path("sound.wav")))
            assert len(manager._cache) == 1

            # Same channel count (2 channels) keeps cache
            assert manager.set_output_device(4) is True
            assert len(manager._cache) == 1

            # Different channel count (8 channels) clears cache
            assert manager.set_output_device(2) is True
            assert manager.device_info is not None
            assert manager.device_info.output_channels == 8
            assert len(manager._cache) == 0


class TestAudioManagerVolume:
    """Tests for volume control."""

    def test_set_volume_valid_range(self, console: Console) -> None:
        """Should set volume within valid range."""
        manager = AudioManager(console)

        manager.set_volume(0.5)
        assert manager.volume == 0.5

        manager.set_volume(0.0)
        assert manager.volume == 0.0

        manager.set_volume(1.0)
        assert manager.volume == 1.0

    def test_set_volume_clamps_high(self, console: Console) -> None:
        """Should clamp volume above 1.0 to 1.0."""
        manager = AudioManager(console)

        manager.set_volume(1.5)
        assert manager.volume == 1.0

        manager.set_volume(10.0)
        assert manager.volume == 1.0

    def test_set_volume_clamps_low(self, console: Console) -> None:
        """Should clamp volume below 0.0 to 0.0."""
        manager = AudioManager(console)

        manager.set_volume(-0.5)
        assert manager.volume == 0.0

        manager.set_volume(-10.0)
        assert manager.volume == 0.0


class TestAudioManagerChannelAdjustment:
    """Tests for channel adjustment logic."""

    def test_upmix_mono_to_stereo(self, console: Console) -> None:
        """Should upmix mono audio to stereo by duplicating channel."""
        manager = AudioManager(console)
        mono_data = np.array([[0.5], [0.3], [0.1]], dtype=np.float32)

        result = manager._adjust_channels(mono_data, 2)

        assert result.shape == (3, 2)
        # Both channels should have same values as original mono
        np.testing.assert_array_equal(result[:, 0], result[:, 1])
        np.testing.assert_array_almost_equal(result[:, 0], [0.5, 0.3, 0.1])

    def test_downmix_stereo_to_mono(self, console: Console) -> None:
        """Should downmix stereo to mono by taking first channel."""
        manager = AudioManager(console)
        stereo_data = np.array([[0.5, 0.3], [0.2, 0.1]], dtype=np.float32)

        result = manager._adjust_channels(stereo_data, 1)

        assert result.shape == (2, 1)
        np.testing.assert_array_almost_equal(result[:, 0], [0.5, 0.2])

    def test_upmix_stereo_to_surround(self, console: Console) -> None:
        """Should upmix stereo to surround with padding."""
        manager = AudioManager(console)
        stereo_data = np.array([[0.5, 0.3], [0.2, 0.1]], dtype=np.float32)

        result = manager._adjust_channels(stereo_data, 6)  # 5.1 surround

        assert result.shape == (2, 6)
        # First two channels should be stereo duplicated
        np.testing.assert_array_almost_equal(result[:, 0], [0.5, 0.2])
        np.testing.assert_array_almost_equal(result[:, 1], [0.3, 0.1])

    def test_preserve_channels_when_matching(self, console: Console) -> None:
        """Should preserve audio when channels already match."""
        manager = AudioManager(console)
        stereo_data = np.array([[0.5, 0.3], [0.2, 0.1]], dtype=np.float32)

        result = manager._adjust_channels(stereo_data, 2)

        assert result.shape == (2, 2)
        np.testing.assert_array_almost_equal(result, stereo_data)

    def test_downmix_surround_to_stereo(self, console: Console) -> None:
        """Should downmix surround to stereo by taking first channels."""
        manager = AudioManager(console)
        surround_data = np.array(
            [[0.1, 0.2, 0.3, 0.4, 0.5, 0.6], [0.6, 0.5, 0.4, 0.3, 0.2, 0.1]],
            dtype=np.float32,
        )

        result = manager._adjust_channels(surround_data, 2)

        assert result.shape == (2, 2)
        np.testing.assert_array_almost_equal(result[:, 0], [0.1, 0.6])
        np.testing.assert_array_almost_equal(result[:, 1], [0.2, 0.5])

    def test_upmix_odd_channels_preserves_float32(self, console: Console) -> None:
        """Should preserve float32 dtype when padding silence channels."""
        manager = AudioManager(console)
        stereo_data = np.array([[0.5, 0.3], [0.2, 0.1]], dtype=np.float32)

        result = manager._adjust_channels(stereo_data, 5)

        assert result.shape == (2, 5)
        assert result.dtype == np.float32
        np.testing.assert_array_equal(result[:, 4], np.array([0.0, 0.0], dtype=np.float32))


class TestAudioManagerPlayback:
    """Tests for audio playback functionality."""

    def test_play_audio_without_output_device(self, console: Console, temp_sounds_dir: Path) -> None:
        """Should fail gracefully when no output device is set."""
        manager = AudioManager(console)
        audio_file = temp_sounds_dir / "sound1.wav"

        result = manager.play_audio(audio_file)

        assert result is False

    def test_play_audio_file_not_found(self, console: Console, mock_sounddevice: MagicMock, temp_dir: Path) -> None:
        """Should fail gracefully when audio file doesn't exist."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            manager.output_device_id = 0
            nonexistent_file = temp_dir / "nonexistent.wav"

            result = manager.play_audio(nonexistent_file)

            assert result is False

    def test_play_audio_success(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        mock_device_validation: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should play audio file successfully."""
        with patch("muc.audio_manager.sd", mock_sounddevice), patch("muc.audio_manager.sf", mock_soundfile):
            manager = AudioManager(console)
            manager.set_output_device(0)  # Use the validation-enabled method
            audio_file = temp_sounds_dir / "sound1.wav"

            result = manager.play_audio(audio_file)

            assert result is True
            mock_sounddevice.play.assert_called_once()

    def test_play_audio_applies_volume(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        mock_device_validation: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should apply volume scaling to audio data."""
        with patch("muc.audio_manager.sd", mock_sounddevice), patch("muc.audio_manager.sf", mock_soundfile):
            # Return predictable audio data
            original_data = np.ones((100, 2), dtype=np.float32)
            mock_soundfile.read.return_value = (original_data.copy(), 44100)

            manager = AudioManager(console)
            manager.set_output_device(0)  # Use the validation-enabled method
            manager.volume = 0.5
            audio_file = temp_sounds_dir / "sound1.wav"

            manager.play_audio(audio_file)

            # Check the data passed to sd.play has been scaled
            call_args = mock_sounddevice.play.call_args
            played_data = call_args[0][0]
            # Volume 0.5 should scale down the data
            assert np.max(played_data) <= 0.5

    def test_load_and_prepare_audio_preserves_float32(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        mock_device_validation: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should request float32 2D audio and preserve float32 across cache miss and hit."""
        with patch("muc.audio_manager.sd", mock_sounddevice), patch("muc.audio_manager.sf", mock_soundfile):
            mono_data = np.array([[0.25], [-0.5], [0.75]], dtype=np.float32)
            mock_soundfile.read.return_value = (mono_data, 44100)

            manager = AudioManager(console)
            manager.set_output_device(0)  # 2 channels
            audio_file = temp_sounds_dir / "sound1.wav"

            # Cache miss
            prepared_miss = manager._load_and_prepare_audio(audio_file, 1.0)
            assert prepared_miss is not None
            data_miss, rate_miss = prepared_miss
            assert rate_miss == 44100
            assert data_miss.shape == (3, 2)
            assert data_miss.dtype == np.float32
            mock_soundfile.read.assert_called_once_with(str(audio_file), dtype="float32", always_2d=True)

            # Cache hit
            prepared_hit = manager._load_and_prepare_audio(audio_file, 0.5)
            assert prepared_hit is not None
            data_hit, rate_hit = prepared_hit
            assert rate_hit == 44100
            assert data_hit.shape == (3, 2)
            assert data_hit.dtype == np.float32
            assert mock_soundfile.read.call_count == 1

    def test_play_audio_clips_and_preserves_cached_buffer(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        mock_device_validation: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should clip scaled audio to [-1.0, 1.0] without mutating cached buffer."""
        with patch("muc.audio_manager.sd", mock_sounddevice), patch("muc.audio_manager.sf", mock_soundfile):
            original_data = np.full((8, 2), 0.8, dtype=np.float32)
            mock_soundfile.read.return_value = (original_data, 44100)

            manager = AudioManager(console)
            manager.set_output_device(0)
            manager.volume = 1.0
            audio_file = temp_sounds_dir / "sound1.wav"

            # First play boosts above 1.0 -> should clip to 1.0
            assert manager.play_audio(audio_file, sound_volume=2.0) is True
            played_boosted = mock_sounddevice.play.call_args[0][0]
            assert played_boosted.dtype == np.float32
            np.testing.assert_allclose(played_boosted, 1.0)

            # Second play at half volume -> cached data must still be 0.8, producing 0.4
            assert manager.play_audio(audio_file, sound_volume=0.5) is True
            played_quiet = mock_sounddevice.play.call_args[0][0]
            assert played_quiet.dtype == np.float32
            np.testing.assert_allclose(played_quiet, 0.4)

            # Third play at unity volume -> cached data must still be 0.8
            assert manager.play_audio(audio_file, sound_volume=1.0) is True
            played_unity = mock_sounddevice.play.call_args[0][0]
            assert played_unity.dtype == np.float32
            np.testing.assert_allclose(played_unity, 0.8)
            assert mock_soundfile.read.call_count == 1

    def test_play_audio_caches_device_info_and_resets_on_portaudio_error(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should avoid redundant device queries and reset cached DeviceInfo on PortAudioError."""
        device_info = DeviceInfo(
            id=0,
            name="Speakers (Realtek)",
            input_channels=0,
            output_channels=2,
            is_valid_output=True,
        )
        with (
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.audio_manager.sf", mock_soundfile),
            patch("muc.audio_manager.validate_device", return_value=device_info) as mock_validate,
        ):
            mock_sounddevice.PortAudioError = sd.PortAudioError
            manager = AudioManager(console)
            audio_file = temp_sounds_dir / "sound1.wav"

            assert manager.set_output_device(0) is True
            assert mock_validate.call_count == 1

            # Subsequent play_audio calls reuse cached DeviceInfo without querying PortAudio
            assert manager.play_audio(audio_file) is True
            assert manager.play_audio(audio_file) is True
            assert mock_validate.call_count == 1
            assert mock_sounddevice.query_devices.call_count == 0

            # PortAudioError resets cached DeviceInfo so next play re-validates
            mock_sounddevice.play.side_effect = sd.PortAudioError("Device disconnected")
            assert manager.play_audio(audio_file) is False
            assert manager.device_info is None

            mock_sounddevice.play.side_effect = None
            assert manager.play_audio(audio_file) is True
            assert mock_validate.call_count == 2
            assert manager.device_info == device_info

    def test_play_audio_validates_when_output_device_id_set_directly(
        self,
        console: Console,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should validate once if output_device_id was set directly without set_output_device."""
        device_info = DeviceInfo(
            id=0,
            name="Speakers (Realtek)",
            input_channels=0,
            output_channels=2,
            is_valid_output=True,
        )
        with (
            patch("muc.audio_manager.sd", mock_sounddevice),
            patch("muc.audio_manager.sf", mock_soundfile),
            patch("muc.audio_manager.validate_device", return_value=device_info) as mock_validate,
        ):
            manager = AudioManager(console)
            manager.output_device_id = 0
            audio_file = temp_sounds_dir / "sound1.wav"

            assert manager.play_audio(audio_file) is True
            assert manager.play_audio(audio_file) is True
            assert mock_validate.call_count == 1
            assert manager.device_info == device_info

    def test_stop_audio(self, console: Console, mock_sounddevice: MagicMock) -> None:
        """Should stop audio playback."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            manager.stop_audio()

            mock_sounddevice.stop.assert_called_once()


class TestAudioManagerPrintDevices:
    """Tests for print_devices method."""

    def test_print_devices_shows_all_devices(self, console: Console, mock_sounddevice: MagicMock) -> None:
        """Should display all devices in formatted table."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            manager.print_devices()

            output = console.export_text()
            assert "Speakers" in output
            assert "CABLE Input" in output

    def test_print_devices_shows_selected_device(self, console: Console, mock_sounddevice: MagicMock) -> None:
        """Should indicate which device is currently selected."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            manager.output_device_id = 2
            manager.print_devices()

            output = console.export_text()
            assert "SELECTED" in output

    def test_print_devices_queries_devices_once(self, console: Console, mock_sounddevice: MagicMock) -> None:
        """Should iterate devices directly without per-index query_devices calls."""
        with patch("muc.audio_manager.sd", mock_sounddevice):
            manager = AudioManager(console)
            manager.print_devices()

            mock_sounddevice.query_devices.assert_called_once_with()


class TestAudioManagerIsPlaying:
    """Tests for is_playing method."""

    def test_is_playing_when_active(self, console: Console) -> None:
        """Should return True when audio stream is active."""
        mock_stream = MagicMock()
        mock_stream.active = True

        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.get_stream.return_value = mock_stream
            manager = AudioManager(console)

            assert manager.is_playing() is True

    def test_is_playing_when_not_active(self, console: Console) -> None:
        """Should return False when audio stream is not active."""
        mock_stream = MagicMock()
        mock_stream.active = False

        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.get_stream.return_value = mock_stream
            manager = AudioManager(console)

            assert manager.is_playing() is False

    def test_is_playing_when_no_stream(self, console: Console) -> None:
        """Should return False when there is no audio stream."""
        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.get_stream.return_value = None
            manager = AudioManager(console)

            assert manager.is_playing() is False

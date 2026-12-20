"""Unit tests for AudioManager class."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, PropertyMock, patch

import numpy as np
import pytest
import sounddevice as sd
from rich.console import Console

from muc.audio_manager import AudioManager
from tests.helpers import make_cached_audio, make_device_info, make_query_devices_side_effect


@pytest.fixture
def audio_manager(console: Console) -> AudioManager:
    """Create an AudioManager instance with a recording console."""
    return AudioManager(console)


@pytest.fixture
def ready_audio_manager(
    audio_manager: AudioManager,
    mock_sounddevice: MagicMock,
    mock_device_validation: None,
) -> AudioManager:
    """Create an AudioManager with output device 0 validated and selected."""
    audio_manager.set_output_device(0)
    return audio_manager


@contextmanager
def _patch_sd_devices(
    devices: list[dict[str, Any]],
    *,
    hostapis: list[dict[str, Any]] | None = None,
) -> Iterator[MagicMock]:
    """Patch ``muc.audio_manager.sd`` with custom device and hostapi lists."""
    with patch("muc.audio_manager.sd") as mock_sd:
        mock_sd.query_devices.return_value = devices
        mock_sd.query_devices.side_effect = make_query_devices_side_effect(devices)
        if hostapis is not None:
            mock_sd.query_hostapis.return_value = hostapis
        yield mock_sd


def _stereo_sample() -> np.ndarray:
    """Return a 2-frame stereo float32 test array."""
    return np.array([[0.5, 0.3], [0.2, 0.1]], dtype=np.float32)


def _check_is_playing(audio_manager: AudioManager, *, active: bool | None) -> bool:
    """Evaluate ``audio_manager.is_playing()`` with a mocked stream state."""
    stream = None if active is None else MagicMock(active=active)
    with patch("muc.audio_manager.sd") as mock_sd:
        mock_sd.get_stream.return_value = stream
        return audio_manager.is_playing()


class TestAudioManagerDevices:
    """Tests for device listing and management."""

    def test_list_devices_returns_all_devices(self, audio_manager: AudioManager, mock_sounddevice: MagicMock) -> None:
        """Should return list of all audio devices."""
        devices = audio_manager.list_devices()

        assert len(devices) == 5
        assert devices[0]["name"] == "Speakers (Realtek)"  # pyright: ignore[reportArgumentType]

    def test_find_virtual_cable_not_found(self, audio_manager: AudioManager) -> None:
        """Should return None when no virtual cable exists."""
        non_virtual_devices = [
            {"name": "Speakers", "max_input_channels": 0, "max_output_channels": 2},
            {"name": "Microphone", "max_input_channels": 2, "max_output_channels": 0},
        ]

        with _patch_sd_devices(non_virtual_devices):
            assert audio_manager.find_virtual_cable() is None

    def test_find_virtual_cable_detects_voicemeeter(self, audio_manager: AudioManager) -> None:
        """Should detect Voicemeeter as virtual cable."""
        voicemeeter_devices = [
            {"name": "Speakers", "max_input_channels": 0, "max_output_channels": 2},
            {"name": "VoiceMeeter Input", "max_input_channels": 0, "max_output_channels": 8},
        ]

        with _patch_sd_devices(voicemeeter_devices):
            assert audio_manager.find_virtual_cable() == 1

    def test_find_virtual_cable_queries_devices_once(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should iterate devices directly without per-index query_devices calls."""
        cable_id = audio_manager.find_virtual_cable()

        assert cable_id == 2
        mock_sounddevice.query_devices.assert_called_once_with()

    def test_init_zero_cache_size_mb(self, console: Console) -> None:
        """Should preserve explicit zero cache size instead of falling back to default."""
        manager = AudioManager(console, cache_size_mb=0)
        assert manager._cache.max_size_bytes == 0


class TestAudioManagerDeviceIdentityAndResolution:
    """Tests for get_device_identity and resolve_output_device."""

    def test_get_device_identity_with_hostapi(self, audio_manager: AudioManager) -> None:
        """Should return device name and host API name when available."""
        devices = [
            {"name": "Headphones (USB Audio)", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 1},
        ]
        hostapis = [{"name": "MME"}, {"name": "Windows WASAPI"}]

        with _patch_sd_devices(devices, hostapis=hostapis):
            assert audio_manager.get_device_identity(0) == ("Headphones (USB Audio)", "Windows WASAPI")

    def test_get_device_identity_without_hostapi(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should return (name, None) when device dict lacks hostapi."""
        assert audio_manager.get_device_identity(4) == ("Headphones (USB Audio)", None)

    def test_get_device_identity_falls_back_to_cached_device_info(self, audio_manager: AudioManager) -> None:
        """Should fall back to cached _device_info name if querying device fails."""
        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.query_devices.side_effect = sd.PortAudioError("Unavailable")
            audio_manager._device_info = make_device_info(device_id=2, name="CABLE Input", output_channels=8)

            assert audio_manager.get_device_identity(2) == ("CABLE Input", None)

    def test_resolve_output_device_returns_none_when_unset(self, audio_manager: AudioManager) -> None:
        """Should return None without querying devices when both ID and name are None."""
        with patch("muc.audio_manager.sd") as mock_sd:
            assert audio_manager.resolve_output_device(None, None) is None
            mock_sd.query_devices.assert_not_called()

    def test_resolve_output_device_shifted_usb_index_by_name_and_hostapi(self, audio_manager: AudioManager) -> None:
        """Should find moved USB device by exact (name, hostapi) when stored index now points elsewhere."""
        devices = [
            {"name": "Speakers (Realtek)", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 0},
            {"name": "New Webcam Audio", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 0},
            {"name": "Headphones (USB Audio)", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 0},
            {"name": "Headphones (USB Audio)", "max_input_channels": 0, "max_output_channels": 2, "hostapi": 1},
        ]
        hostapis = [{"name": "MME"}, {"name": "Windows WASAPI"}]

        with _patch_sd_devices(devices, hostapis=hostapis) as mock_sd:
            # Stored ID 1 now belongs to "New Webcam Audio"; USB device shifted to 2 (MME) and 3 (WASAPI)
            resolved = audio_manager.resolve_output_device(1, "Headphones (USB Audio)", "Windows WASAPI")
            assert resolved == 3
            mock_sd.query_devices.assert_called_once_with()

    def test_resolve_output_device_falls_back_to_name_when_hostapi_missing(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should fall back to exact name match when hostapi info is unavailable."""
        # Stored index 0 is Speakers, but stored name is Headphones (at index 4)
        resolved = audio_manager.resolve_output_device(0, "Headphones (USB Audio)", "Windows WASAPI")
        assert resolved == 4

    def test_resolve_output_device_returns_none_when_named_device_unplugged(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should return None rather than a wrong device when named device is not present."""
        assert audio_manager.resolve_output_device(0, "Missing USB Device") is None

    def test_resolve_output_device_legacy_without_name_returns_id(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should return stored device_id when no device_name was stored."""
        assert audio_manager.resolve_output_device(0) == 0
        assert audio_manager.resolve_output_device(99) == 99


class TestAudioManagerSetOutputDevice:
    """Tests for set_output_device method."""

    def test_set_output_device_valid(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
        mock_device_validation: None,
    ) -> None:
        """Should set valid output device successfully."""
        result = audio_manager.set_output_device(0)

        assert result is True
        assert audio_manager.output_device_id == 0

    @pytest.mark.parametrize("device_id", [1, 999, -1])
    def test_set_output_device_rejects_invalid_devices(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
        mock_device_validation: None,
        device_id: int,
    ) -> None:
        """Should reject input-only, out-of-range, and negative device IDs."""
        assert audio_manager.set_output_device(device_id) is False
        assert audio_manager.output_device_id is None

    def test_set_output_device_caches_device_info_and_clears_on_channel_change(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
        mock_device_validation: None,
    ) -> None:
        """Should cache DeviceInfo and clear audio cache when output channel count changes."""
        assert audio_manager.device_info is None

        assert audio_manager.set_output_device(0) is True  # 2 channels
        assert audio_manager.device_info == make_device_info()

        dummy = np.zeros((4, 2), dtype=np.float32)
        audio_manager._cache.put("sound.wav", make_cached_audio(dummy, "sound.wav"))
        assert len(audio_manager._cache) == 1

        # Same channel count (2 channels) keeps cache
        assert audio_manager.set_output_device(4) is True
        assert len(audio_manager._cache) == 1

        # Different channel count (8 channels) clears cache
        assert audio_manager.set_output_device(2) is True
        assert audio_manager.device_info is not None
        assert audio_manager.device_info.output_channels == 8
        assert len(audio_manager._cache) == 0


class TestAudioManagerVolume:
    """Tests for volume control."""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (0.5, 0.5),
            (0.0, 0.0),
            (1.0, 1.0),
            (1.5, 1.0),
            (10.0, 1.0),
            (-0.5, 0.0),
            (-10.0, 0.0),
        ],
    )
    def test_set_volume(self, audio_manager: AudioManager, value: float, expected: float) -> None:
        """Should accept valid volumes and clamp values outside [0.0, 1.0]."""
        audio_manager.set_volume(value)
        assert audio_manager.volume == expected


class TestAudioManagerChannelAdjustment:
    """Tests for channel adjustment logic."""

    @pytest.mark.parametrize(
        ("source", "target_channels", "expected"),
        [
            (
                np.array([[0.5], [0.3], [0.1]], dtype=np.float32),
                2,
                np.array([[0.5, 0.5], [0.3, 0.3], [0.1, 0.1]], dtype=np.float32),
            ),
            (
                _stereo_sample(),
                1,
                np.array([[0.5], [0.2]], dtype=np.float32),
            ),
            (
                _stereo_sample(),
                2,
                _stereo_sample(),
            ),
            (
                np.array(
                    [[0.1, 0.2, 0.3, 0.4, 0.5, 0.6], [0.6, 0.5, 0.4, 0.3, 0.2, 0.1]],
                    dtype=np.float32,
                ),
                2,
                np.array([[0.1, 0.2], [0.6, 0.5]], dtype=np.float32),
            ),
        ],
    )
    def test_adjust_channels_conversions(
        self,
        audio_manager: AudioManager,
        source: np.ndarray,
        target_channels: int,
        expected: np.ndarray,
    ) -> None:
        """Should upmix mono, downmix stereo/surround, and preserve matching channels."""
        result = audio_manager._adjust_channels(source, target_channels)
        assert result.shape == expected.shape
        np.testing.assert_array_almost_equal(result, expected)

    @pytest.mark.parametrize("target_channels", [6, 5])
    def test_adjust_channels_upmix_pads_silence(
        self,
        audio_manager: AudioManager,
        target_channels: int,
    ) -> None:
        """Should pad extra channels with float32 silence when upmixing stereo."""
        result = audio_manager._adjust_channels(_stereo_sample(), target_channels)

        assert result.shape == (2, target_channels)
        assert result.dtype == np.float32
        np.testing.assert_array_almost_equal(result[:, 0], [0.5, 0.2])
        np.testing.assert_array_almost_equal(result[:, 1], [0.3, 0.1])
        if target_channels == 5:
            np.testing.assert_array_equal(result[:, 4], np.array([0.0, 0.0], dtype=np.float32))


class TestAudioManagerPlayback:
    """Tests for audio playback functionality."""

    def test_play_audio_without_output_device(self, audio_manager: AudioManager, temp_sounds_dir: Path) -> None:
        """Should fail gracefully when no output device is set."""
        result = audio_manager.play_audio(temp_sounds_dir / "sound1.wav")
        assert result is False

    def test_play_audio_file_not_found(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
        temp_dir: Path,
    ) -> None:
        """Should fail gracefully when audio file doesn't exist."""
        audio_manager.output_device_id = 0
        result = audio_manager.play_audio(temp_dir / "nonexistent.wav")
        assert result is False

    def test_play_audio_applies_volume(
        self,
        ready_audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should apply volume scaling to audio data."""
        mock_soundfile.read.return_value = (np.ones((100, 2), dtype=np.float32), 44100)
        ready_audio_manager.volume = 0.5

        ready_audio_manager.play_audio(temp_sounds_dir / "sound1.wav")

        played_data = mock_sounddevice.play.call_args[0][0]
        assert np.max(played_data) <= 0.5

    def test_load_and_prepare_audio_preserves_float32(
        self,
        ready_audio_manager: AudioManager,
        mock_soundfile: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should request float32 2D audio and preserve float32 across cache miss and hit."""
        mono_data = np.array([[0.25], [-0.5], [0.75]], dtype=np.float32)
        mock_soundfile.read.return_value = (mono_data, 44100)
        audio_file = temp_sounds_dir / "sound1.wav"

        # Cache miss
        prepared_miss = ready_audio_manager._load_and_prepare_audio(audio_file, 1.0)
        assert prepared_miss is not None
        data_miss, rate_miss = prepared_miss
        assert rate_miss == 44100
        assert data_miss.shape == (3, 2)
        assert data_miss.dtype == np.float32
        mock_soundfile.read.assert_called_once_with(str(audio_file), dtype="float32", always_2d=True)

        # Cache hit
        prepared_hit = ready_audio_manager._load_and_prepare_audio(audio_file, 0.5)
        assert prepared_hit is not None
        data_hit, rate_hit = prepared_hit
        assert rate_hit == 44100
        assert data_hit.shape == (3, 2)
        assert data_hit.dtype == np.float32
        assert mock_soundfile.read.call_count == 1

    def test_play_audio_clips_and_preserves_cached_buffer(
        self,
        ready_audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should clip scaled audio to [-1.0, 1.0] without mutating cached buffer."""
        mock_soundfile.read.return_value = (np.full((8, 2), 0.8, dtype=np.float32), 44100)
        ready_audio_manager.volume = 1.0
        audio_file = temp_sounds_dir / "sound1.wav"

        for sound_vol, expected_val in ((2.0, 1.0), (0.5, 0.4), (1.0, 0.8)):
            assert ready_audio_manager.play_audio(audio_file, sound_volume=sound_vol) is True
            played = mock_sounddevice.play.call_args[0][0]
            assert played.dtype == np.float32
            np.testing.assert_allclose(played, expected_val)

        assert mock_soundfile.read.call_count == 1

    def test_play_audio_caches_device_info_and_resets_on_portaudio_error(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should avoid redundant device queries and reset cached DeviceInfo on PortAudioError."""
        device_info = make_device_info()
        with patch("muc.audio_manager.validate_device", return_value=device_info) as mock_validate:
            mock_sounddevice.PortAudioError = sd.PortAudioError
            audio_file = temp_sounds_dir / "sound1.wav"

            assert audio_manager.set_output_device(0) is True
            assert mock_validate.call_count == 1

            # Subsequent play_audio calls reuse cached DeviceInfo without querying PortAudio
            assert audio_manager.play_audio(audio_file) is True
            assert audio_manager.play_audio(audio_file) is True
            assert mock_validate.call_count == 1
            assert mock_sounddevice.query_devices.call_count == 0

            # PortAudioError resets cached DeviceInfo so next play re-validates
            mock_sounddevice.play.side_effect = sd.PortAudioError("Device disconnected")
            assert audio_manager.play_audio(audio_file) is False
            assert audio_manager.device_info is None

            mock_sounddevice.play.side_effect = None
            assert audio_manager.play_audio(audio_file) is True
            assert mock_validate.call_count == 2
            assert audio_manager.device_info == device_info

    def test_play_audio_validates_when_output_device_id_set_directly(
        self,
        audio_manager: AudioManager,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
        temp_sounds_dir: Path,
    ) -> None:
        """Should validate once if output_device_id was set directly without set_output_device."""
        device_info = make_device_info()
        with patch("muc.audio_manager.validate_device", return_value=device_info) as mock_validate:
            audio_manager.output_device_id = 0
            audio_file = temp_sounds_dir / "sound1.wav"

            assert audio_manager.play_audio(audio_file) is True
            assert audio_manager.play_audio(audio_file) is True
            assert mock_validate.call_count == 1
            assert audio_manager.device_info == device_info

    def test_stop_audio(self, audio_manager: AudioManager, mock_sounddevice: MagicMock) -> None:
        """Should stop audio playback."""
        audio_manager.stop_audio()
        mock_sounddevice.stop.assert_called_once()


class TestAudioManagerPrintDevices:
    """Tests for print_devices method."""

    def test_print_devices_shows_all_devices(
        self,
        audio_manager: AudioManager,
        console: Console,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should display all devices in formatted table with a single device query."""
        audio_manager.print_devices()

        output = console.export_text()
        assert "Speakers" in output
        assert "CABLE Input" in output
        mock_sounddevice.query_devices.assert_called_once_with()

    def test_print_devices_shows_selected_device(
        self,
        audio_manager: AudioManager,
        console: Console,
        mock_sounddevice: MagicMock,
    ) -> None:
        """Should indicate which device is currently selected."""
        audio_manager.output_device_id = 2
        audio_manager.print_devices()

        assert "SELECTED" in console.export_text()


class TestAudioManagerIsPlaying:
    """Tests for is_playing method."""

    @pytest.mark.parametrize(
        ("active", "expected"),
        [
            (True, True),
            (False, False),
            (None, False),
        ],
    )
    def test_is_playing(self, audio_manager: AudioManager, active: bool | None, expected: bool) -> None:
        """Should reflect whether the audio stream is active."""
        assert _check_is_playing(audio_manager, active=active) is expected

    def test_is_playing_returns_false_when_no_stream_yet(self, audio_manager: AudioManager) -> None:
        """Should return False when sounddevice.get_stream raises RuntimeError."""
        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.PortAudioError = sd.PortAudioError
            mock_sd.get_stream.side_effect = RuntimeError("play()/rec()/playrec() was not called yet")
            assert audio_manager.is_playing() is False

    def test_is_playing_returns_false_on_portaudio_error(self, audio_manager: AudioManager) -> None:
        """Should return False when checking stream.active raises PortAudioError."""
        stream = MagicMock()
        type(stream).active = PropertyMock(side_effect=sd.PortAudioError("Stream closed"))
        with patch("muc.audio_manager.sd") as mock_sd:
            mock_sd.PortAudioError = sd.PortAudioError
            mock_sd.get_stream.return_value = stream
            assert audio_manager.is_playing() is False


class TestAudioManagerPushToTalk:
    """Tests for Push-to-Talk integration during AudioManager playback."""

    def test_blocking_playback_presses_and_releases_ptt(
        self,
        ready_audio_manager: AudioManager,
        temp_sounds_dir: Path,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
    ) -> None:
        """Should press PTT before sd.play() and release on completion."""
        ptt = MagicMock()
        ptt.press.return_value = True
        ready_audio_manager.ptt_manager = ptt

        sound_file = temp_sounds_dir / "sound1.wav"
        mock_sounddevice.get_stream.return_value = None

        assert ready_audio_manager.play_audio(sound_file, blocking=True, show_progress=False) is True
        ptt.press.assert_called_once()
        ptt.release.assert_called()

    def test_blocking_playback_releases_ptt_on_portaudio_error(
        self,
        ready_audio_manager: AudioManager,
        temp_sounds_dir: Path,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
    ) -> None:
        """Should release PTT when sd.play() raises PortAudioError."""
        ptt = MagicMock()
        ptt.press.return_value = True
        ready_audio_manager.ptt_manager = ptt
        mock_sounddevice.play.side_effect = sd.PortAudioError("Device failed")

        sound_file = temp_sounds_dir / "sound1.wav"
        assert ready_audio_manager.play_audio(sound_file, blocking=True, show_progress=False) is False
        ptt.press.assert_called_once()
        ptt.release.assert_called()

    def test_blocking_playback_releases_ptt_on_keyboard_interrupt(
        self,
        ready_audio_manager: AudioManager,
        temp_sounds_dir: Path,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
    ) -> None:
        """Should release PTT when blocking playback is interrupted."""
        ptt = MagicMock()
        ptt.press.return_value = True
        ready_audio_manager.ptt_manager = ptt

        active_stream = MagicMock(active=True)
        mock_sounddevice.get_stream.side_effect = None
        mock_sounddevice.get_stream.return_value = active_stream

        sound_file = temp_sounds_dir / "sound1.wav"
        with (
            patch("muc.audio_manager.time.sleep", side_effect=KeyboardInterrupt),
            pytest.raises(KeyboardInterrupt),
        ):
            ready_audio_manager.play_audio(sound_file, blocking=True, show_progress=False)

        ptt.press.assert_called_once()
        ptt.release.assert_called()

    def test_non_blocking_playback_watcher_releases_when_stream_stops(
        self,
        ready_audio_manager: AudioManager,
        temp_sounds_dir: Path,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
    ) -> None:
        """Should keep PTT held while playing and release once stream stops."""
        import time

        ptt = MagicMock()
        ptt.press.return_value = True
        ready_audio_manager.ptt_manager = ptt
        ready_audio_manager._ptt_poll_interval = 0.01

        stream = MagicMock(active=True)
        mock_sounddevice.get_stream.side_effect = None
        mock_sounddevice.get_stream.return_value = stream

        sound_file = temp_sounds_dir / "sound1.wav"
        assert ready_audio_manager.play_audio(sound_file, blocking=False) is True
        ptt.press.assert_called_once()
        ptt.release.reset_mock()

        time.sleep(0.03)
        ptt.release.assert_not_called()

        stream.active = False
        deadline = time.monotonic() + 1.0
        while ptt.release.call_count == 0 and time.monotonic() < deadline:
            time.sleep(0.01)

        ptt.release.assert_called_once()

    def test_stop_audio_cancels_watcher_and_releases_ptt(
        self,
        ready_audio_manager: AudioManager,
        temp_sounds_dir: Path,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
    ) -> None:
        """Should cancel watcher and release PTT immediately on stop_audio()."""
        ptt = MagicMock()
        ptt.press.return_value = True
        ready_audio_manager.ptt_manager = ptt
        ready_audio_manager._ptt_poll_interval = 0.01

        stream = MagicMock(active=True)
        mock_sounddevice.get_stream.side_effect = None
        mock_sounddevice.get_stream.return_value = stream

        sound_file = temp_sounds_dir / "sound1.wav"
        assert ready_audio_manager.play_audio(sound_file, blocking=False) is True
        ptt.release.reset_mock()

        ready_audio_manager.stop_audio()
        ptt.release.assert_called_once()

    def test_ptt_disabled_does_not_spawn_watcher(
        self,
        ready_audio_manager: AudioManager,
        temp_sounds_dir: Path,
        mock_sounddevice: MagicMock,
        mock_soundfile: MagicMock,
    ) -> None:
        """Should not spawn a watcher thread when ptt.press() returns False."""
        ptt = MagicMock()
        ptt.press.return_value = False
        ready_audio_manager.ptt_manager = ptt

        sound_file = temp_sounds_dir / "sound1.wav"
        with patch.object(ready_audio_manager, "_start_ptt_watcher") as mock_watch:
            assert ready_audio_manager.play_audio(sound_file, blocking=False) is True
            mock_watch.assert_not_called()

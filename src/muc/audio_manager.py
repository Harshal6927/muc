"""Audio device management and playback functionality."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import sounddevice as sd
import soundfile as sf
from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    TaskProgressColumn,
    TextColumn,
)
from rich.table import Table

from muc.cache import CachedAudio, LRUAudioCache
from muc.exceptions import (
    AudioFileCorruptedError,
    DeviceDisconnectedError,
    DeviceNoOutputError,
    DeviceNotFoundError,
)
from muc.logging_config import get_logger
from muc.validators import DeviceInfo, validate_device

if TYPE_CHECKING:
    from muc.push_to_talk import PushToTalkManager

logger = get_logger(__name__)


class AudioManager:
    """Manages audio devices and playback operations."""

    DEFAULT_CACHE_SIZE_MB = 100

    def __init__(
        self,
        console: Console | None = None,
        cache_enabled: bool = True,
        cache_size_mb: int | None = None,
        ptt_manager: PushToTalkManager | None = None,
    ) -> None:
        """Initialize the AudioManager.

        Args:
            console: Rich console for output (creates new if None)
            cache_enabled: Whether to enable audio caching (default: True)
            cache_size_mb: Maximum cache size in MB (default: 100)
            ptt_manager: Optional PushToTalkManager to hold a key during playback

        """
        self.console = console or Console()
        self.output_device_id: int | None = None
        self._device_info: DeviceInfo | None = None
        self.volume: float = 1.0
        self.ptt_manager = ptt_manager
        self._ptt_lock = threading.Lock()
        self._ptt_watch_gen = 0
        self._ptt_watch_stop: threading.Event | None = None
        self._ptt_poll_interval = 0.05

        # Caching setup
        self.cache_enabled = cache_enabled
        resolved_cache_size_mb = cache_size_mb if cache_size_mb is not None else self.DEFAULT_CACHE_SIZE_MB
        cache_size = resolved_cache_size_mb * 1024 * 1024
        self._cache = LRUAudioCache(max_size_bytes=cache_size)

        logger.debug(f"AudioManager initialized (cache_enabled={cache_enabled})")

    @property
    def device_info(self) -> DeviceInfo | None:
        """Get cached device information for the currently selected output device.

        Returns:
            Cached DeviceInfo if an output device has been validated, None otherwise.

        """
        return self._device_info

    def list_devices(self):  # noqa: ANN201
        """List all available audio devices.

        Returns:
            Device list from sounddevice query.

        """
        return sd.query_devices()

    @staticmethod
    def _get_hostapis_safe() -> list[Any]:
        """Query available host APIs without raising on mocked or unsupported backends.

        Returns:
            List of host API info dictionaries, or empty list on failure.

        """
        try:
            hostapis: Any = sd.query_hostapis()
            return list(hostapis)
        except Exception:  # noqa: BLE001
            return []

    @staticmethod
    def _extract_hostapi_name(device: Any, hostapis: list[Any]) -> str | None:
        """Extract host API name from a device mapping using a pre-queried host API list."""
        hostapi_idx = device.get("hostapi") if hasattr(device, "get") else None
        if isinstance(hostapi_idx, int) and not isinstance(hostapi_idx, bool) and 0 <= hostapi_idx < len(hostapis):
            entry = hostapis[hostapi_idx]
            raw_name = entry.get("name") if hasattr(entry, "get") else entry["name"]
            return str(raw_name) if raw_name is not None else None
        return None

    def get_device_identity(self, device_id: int) -> tuple[str | None, str | None]:
        """Get the device name and host API name for an audio device.

        Args:
            device_id: Audio device index.

        Returns:
            Tuple of (device_name, hostapi_name), with None for unavailable fields.

        """
        name = self._device_info.name if self._device_info is not None and self._device_info.id == device_id else None
        try:
            device: Any = sd.query_devices(device_id)
            raw_name = device.get("name") if hasattr(device, "get") else device["name"]
            if raw_name is not None:
                name = str(raw_name)
            hostapi_idx = device.get("hostapi") if hasattr(device, "get") else None
        except Exception:  # noqa: BLE001
            logger.debug(f"Could not query device identity for device {device_id}")
            return name, None

        if not isinstance(hostapi_idx, int) or isinstance(hostapi_idx, bool):
            return name, None

        hostapis = self._get_hostapis_safe()
        if 0 <= hostapi_idx < len(hostapis):
            entry = hostapis[hostapi_idx]
            raw_hostapi = entry.get("name") if hasattr(entry, "get") else entry["name"]
            return name, str(raw_hostapi) if raw_hostapi is not None else None
        return name, None

    def resolve_output_device(
        self,
        device_id: int | None,
        device_name: str | None = None,
        hostapi: str | None = None,
    ) -> int | None:
        """Resolve an output device ID, matching by name and host API if indices shifted.

        Args:
            device_id: Stored output device ID.
            device_name: Stored output device name.
            hostapi: Stored host API name.

        Returns:
            Resolved output device ID, or None if no matching device was found.

        """
        if device_id is None and device_name is None:
            return None

        try:
            devices: Any = list(sd.query_devices())
        except Exception:  # noqa: BLE001
            logger.debug("Could not query audio devices while resolving output device")
            return device_id if device_name is None else None

        hostapis = self._get_hostapis_safe() if hostapi is not None else []

        if device_id is not None and 0 <= device_id < len(devices):
            dev = devices[device_id]
            if int(dev["max_output_channels"]) > 0:
                name_matches = device_name is None or str(dev["name"]) == device_name
                dev_hostapi = self._extract_hostapi_name(dev, hostapis) if hostapi is not None else None
                hostapi_matches = hostapi is None or dev_hostapi is None or dev_hostapi == hostapi
                if name_matches and hostapi_matches:
                    return device_id

        if device_name is not None:
            name_fallback_idx: int | None = None
            for idx, dev in enumerate(devices):
                if int(dev["max_output_channels"]) <= 0 or str(dev["name"]) != device_name:
                    continue
                if hostapi is not None:
                    dev_hostapi = self._extract_hostapi_name(dev, hostapis)
                    if dev_hostapi is not None and dev_hostapi == hostapi:
                        return idx
                if name_fallback_idx is None:
                    name_fallback_idx = idx
            return name_fallback_idx

        return device_id

    def find_virtual_cable(self) -> int | None:
        """Find VB-Cable or similar virtual audio device.

        Returns:
            The device ID if found, None otherwise.

        """
        devices: Any = self.list_devices()
        keywords = ["cable", "virtual", "vb-audio", "voicemeeter"]

        for idx, device in enumerate(devices):
            device_name = str(device["name"]).lower()
            if any(keyword in device_name for keyword in keywords) and int(device["max_output_channels"]) > 0:
                return idx
        return None

    def print_devices(self) -> None:
        """Print all audio devices with their IDs in a formatted table."""
        table = Table(
            title="Available Audio Devices",
            show_header=True,
            header_style="bold cyan",
        )
        table.add_column("ID", style="dim", width=4, justify="right")
        table.add_column("Device Name", style="white")
        table.add_column("Inputs", justify="center", width=8)
        table.add_column("Outputs", justify="center", width=8)
        table.add_column("Status", justify="center", width=10)

        devices: Any = self.list_devices()
        for idx, device in enumerate(devices):
            status = "[green]SELECTED[/green]" if self.output_device_id == idx else ""

            table.add_row(
                str(idx),
                str(device["name"]),
                str(device["max_input_channels"]),
                str(device["max_output_channels"]),
                status,
            )

        self.console.print(table)

    def set_output_device(self, device_id: int) -> bool:
        """Set the output device for audio playback.

        Args:
            device_id: ID of the device to set as output

        Returns:
            True if device was set successfully, False otherwise.

        """
        try:
            device_info = validate_device(device_id)
            if self._device_info is not None and self._device_info.output_channels != device_info.output_channels:
                self._cache.clear()
            self.output_device_id = device_id
            self._device_info = device_info
        except DeviceNotFoundError as e:
            logger.warning(f"Device not found: {e}")
            self.console.print(f"[red]✗[/red] {e.message}")
            self.console.print(f"[dim]💡 {e.suggestion}[/dim]")
            return False
        except DeviceNoOutputError as e:
            logger.warning(f"Device has no output: {e}")
            self.console.print(f"[red]✗[/red] {e.message}")
            self.console.print(f"[dim]💡 {e.suggestion}[/dim]")
            return False
        else:
            self.console.print(
                f"Output device set to: [bold]{device_info.name} (ID: {device_id})[/bold]",
            )
            return True

    def set_volume(self, volume: float) -> None:
        """Set the playback volume level.

        Args:
            volume: Volume level from 0.0 (mute) to 1.0 (full volume)

        """
        self.volume = max(0.0, min(1.0, volume))  # Clamp between 0 and 1
        percentage = int(self.volume * 100)
        logger.debug(f"Volume set to {percentage}%")
        self.console.print(f"[cyan]♪[/cyan] Volume set to {percentage}%")

    @staticmethod
    def _adjust_channels(data: np.ndarray, max_channels: int) -> np.ndarray:
        """Adjust audio channels to match the output device.

        Args:
            data: Audio data array
            max_channels: Target number of channels

        Returns:
            Adjusted audio data array

        """
        if data.shape[1] < max_channels:
            # Duplicate channels to fill as much as possible
            tile_count = max_channels // data.shape[1]
            data = np.tile(data, (1, tile_count))

            # If we still don't have enough channels (e.g. 2 -> 5), pad with silence
            current_channels = data.shape[1]
            if current_channels < max_channels:
                padding = np.zeros((data.shape[0], max_channels - current_channels), dtype=data.dtype)
                data = np.hstack((data, padding))

        elif data.shape[1] > max_channels:
            # Take only the channels we need
            data = data[:, :max_channels]

        return data

    def _read_audio_file(self, audio_file: Path) -> tuple[np.ndarray, int] | None:
        """Read an audio file as a 2D float32 numpy array.

        Args:
            audio_file: Path to the audio file

        Returns:
            Tuple of (data, samplerate) or None if reading failed

        """
        try:
            data, samplerate = sf.read(str(audio_file), dtype="float32", always_2d=True)  # pyright: ignore[reportGeneralTypeIssues]
        except sf.LibsndfileError as e:
            logger.exception("Failed to read audio file")
            error = AudioFileCorruptedError(
                f"Cannot read audio file: {audio_file.name}",
                details={"path": str(audio_file), "error": str(e)},
            )
            self.console.print(f"[red]✗[/red] {error.message}")
            self.console.print(f"[dim]💡 {error.suggestion}[/dim]")
            return None

        if not isinstance(data, np.ndarray):
            data = np.asarray(data, dtype=np.float32)
        if data.ndim == 1:
            data = data.reshape(-1, 1)
        if data.dtype != np.float32:
            data = data.astype(np.float32, copy=False)
        return data, samplerate

    def _load_and_prepare_audio(
        self,
        audio_file: Path,
        sound_volume: float,
    ) -> tuple[np.ndarray, int] | None:
        """Load and prepare audio data for playback.

        Args:
            audio_file: Path to the audio file
            sound_volume: Per-sound volume multiplier

        Returns:
            Tuple of (data, samplerate) or None if loading failed

        """
        if self._device_info is None or self._device_info.id != self.output_device_id:
            if self.output_device_id is None:
                logger.warning("No output device selected")
                return None
            self._device_info = validate_device(self.output_device_id)
        max_channels = self._device_info.output_channels

        cache_key = str(audio_file)
        from_cache = False

        if self.cache_enabled:
            cached = self._cache.get(cache_key)
            if cached:
                data = cached.data
                samplerate = cached.samplerate
                from_cache = True
                logger.debug(f"Cache hit for {audio_file.name}")

                if data.ndim == 1:
                    data = data.reshape(-1, 1)
                if data.dtype != np.float32:
                    data = data.astype(np.float32, copy=False)

                if data.shape[1] != max_channels:
                    data = self._adjust_channels(data, max_channels)
                    self._cache.put(
                        cache_key,
                        CachedAudio(
                            data=data,
                            samplerate=samplerate,
                            size_bytes=data.nbytes,
                            path=audio_file,
                        ),
                    )
            else:
                loaded = self._read_audio_file(audio_file)
                if loaded is None:
                    return None
                data, samplerate = loaded

                logger.debug(
                    f"Audio info: duration={len(data) / samplerate:.2f}s, rate={samplerate}, channels={data.shape[1]}",
                )
                data = self._adjust_channels(data, max_channels)

                cached_audio = CachedAudio(
                    data=data,
                    samplerate=samplerate,
                    size_bytes=data.nbytes,
                    path=audio_file,
                )
                if self._cache.put(cache_key, cached_audio):
                    from_cache = True
                    logger.debug(f"Cached {audio_file.name}")
        else:
            loaded = self._read_audio_file(audio_file)
            if loaded is None:
                return None
            data, samplerate = loaded

            logger.debug(
                f"Audio info: duration={len(data) / samplerate:.2f}s, rate={samplerate}, channels={data.shape[1]}",
            )
            data = self._adjust_channels(data, max_channels)

        # Apply combined volume scaling: global x sound-specific (never mutate cached buffer)
        final_volume = np.float32(self.volume * sound_volume)
        if final_volume != 1.0:
            data = data * final_volume
            np.clip(data, -1.0, 1.0, out=data)
        elif from_cache:
            data = np.clip(data, -1.0, 1.0)
        else:
            np.clip(data, -1.0, 1.0, out=data)

        if data.dtype != np.float32:
            data = data.astype(np.float32, copy=False)

        return data, samplerate

    def play_audio(
        self,
        audio_file: Path,
        *,
        blocking: bool = False,
        sound_volume: float = 1.0,
        show_progress: bool = True,
        max_duration: float | None = None,
    ) -> bool:
        """Play an audio file through the selected output device.

        Args:
            audio_file: Path to the audio file
            blocking: If True, wait for playback to finish
            sound_volume: Per-sound volume multiplier (0.0 to 2.0), combined with global volume
            show_progress: If True and blocking, show a progress bar
            max_duration: Optional maximum playback duration in seconds

        Returns:
            True if playback started successfully, False otherwise.

        """
        if self.output_device_id is None:
            logger.warning("No output device selected")
            self.console.print(
                "[yellow]⚠[/yellow] No output device selected. Use 'muc setup' first.",
            )
            return False

        if not audio_file.exists():
            logger.warning(f"Audio file not found: {audio_file}")
            self.console.print(f"[red]✗[/red] Audio file not found: {audio_file}")
            return False

        # Verify device is still available before playback
        if self._device_info is None or self._device_info.id != self.output_device_id:
            try:
                self._device_info = validate_device(self.output_device_id)
            except (DeviceNotFoundError, DeviceNoOutputError) as e:
                logger.exception("Device validation failed")
                self.console.print(f"[red]✗[/red] {e.message}")
                self.console.print(f"[dim]💡 {e.suggestion}[/dim]")
                return False

        # Stop any currently playing audio
        self.stop_audio()

        logger.debug(f"Loading audio file: {audio_file}")

        # Load and prepare audio
        result = self._load_and_prepare_audio(audio_file, sound_volume)
        if result is None:
            return False
        data, samplerate = result
        if max_duration is not None and max_duration > 0:
            max_samples = int(samplerate * max_duration)
            if max_samples > 0:
                data = data[:max_samples]

        ptt_acquired = False
        try:
            logger.debug(f"Starting playback to device {self.output_device_id}")
            ptt_acquired = self._acquire_ptt()
            sd.play(data, samplerate, device=self.output_device_id)

            if blocking:
                try:
                    # Calculate duration for progress bar
                    duration_seconds = len(data) / samplerate

                    if show_progress and self.console.is_terminal:
                        return self._show_progress(audio_file.name, duration_seconds)

                    # Use polling loop instead of sd.wait() to allow KeyboardInterrupt
                    while (stream := self._get_stream()) is not None and stream.active:
                        time.sleep(0.1)
                finally:
                    if ptt_acquired:
                        self.release_ptt()
            elif ptt_acquired:
                self._start_ptt_watcher()

        except sd.PortAudioError as e:
            if ptt_acquired:
                self.release_ptt()
            self._device_info = None
            # Device disconnection or error during playback
            if "device" in str(e).lower() or "stream" in str(e).lower():
                logger.exception("Device error during playback")
                error = DeviceDisconnectedError(
                    details={"device_id": self.output_device_id, "error": str(e)},
                )
                self.console.print(f"[red]✗[/red] {error.message}")
                self.console.print(f"[dim]💡 {error.suggestion}[/dim]")
            else:
                self.console.print(f"[red]Error:[/red] {e}")
            return False
        except (OSError, RuntimeError) as e:
            if ptt_acquired:
                self.release_ptt()
            logger.exception("Playback error")
            self.console.print(f"[red]Error:[/red] {e}")
            return False
        else:
            self.console.print(
                f"[green]▶[/green] Playing: [bold]{audio_file.name}[/bold]",
            )
            return True

    def _format_time(self, seconds: float) -> str:
        """Format seconds as M:SS.

        Args:
            seconds: Number of seconds

        Returns:
            Formatted time string

        """
        mins = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{mins}:{secs:02d}"

    def _show_progress(self, filename: str, duration: float) -> bool:
        """Display progress bar during playback.

        Args:
            filename: Name of the audio file
            duration: Total duration in seconds

        Returns:
            True if completed, False if interrupted

        """
        with Progress(
            TextColumn("[bold cyan]▶[/bold cyan]"),
            TextColumn("[white]{task.fields[filename]}[/white]"),
            BarColumn(bar_width=30, style="cyan", complete_style="green"),
            TaskProgressColumn(),
            TextColumn("•"),
            TextColumn("[cyan]{task.fields[elapsed]}[/cyan]"),
            TextColumn("/"),
            TextColumn("[dim]{task.fields[total_time]}[/dim]"),
            TextColumn("•"),
            TextColumn("[dim]Ctrl+C to stop[/dim]"),
            console=self.console,
            transient=True,
        ) as progress:
            task = progress.add_task(
                "Playing",
                total=duration,
                filename=filename,
                elapsed="0:00",
                total_time=self._format_time(duration),
            )

            start_time = time.time()

            try:
                while (stream := self._get_stream()) is not None and stream.active:
                    elapsed = time.time() - start_time
                    progress.update(
                        task,
                        completed=min(elapsed, duration),
                        elapsed=self._format_time(elapsed),
                    )
                    time.sleep(0.1)  # 10 FPS update rate

            except KeyboardInterrupt:
                self.stop_audio()
                self.console.print("\n[yellow]⏹[/yellow] Playback stopped")
                return False
            else:
                # Ensure 100% on completion
                progress.update(
                    task,
                    completed=duration,
                    elapsed=self._format_time(duration),
                )
                return True

    def _cancel_ptt_watcher(self) -> None:
        """Cancel any active non-blocking PTT watcher thread."""
        with self._ptt_lock:
            self._ptt_watch_gen += 1
            if self._ptt_watch_stop is not None:
                self._ptt_watch_stop.set()
                self._ptt_watch_stop = None

    def _acquire_ptt(self) -> bool:
        """Press PTT key if a PushToTalkManager is configured and active."""
        self._cancel_ptt_watcher()
        if self.ptt_manager is None:
            return False
        return self.ptt_manager.press()

    def release_ptt(self) -> None:
        """Cancel any active PTT watcher and release any held PTT key."""
        self._cancel_ptt_watcher()
        if self.ptt_manager is not None:
            self.ptt_manager.release()

    def _start_ptt_watcher(self) -> None:
        """Start a daemon watcher thread to release PTT when non-blocking playback ends."""
        with self._ptt_lock:
            self._ptt_watch_gen += 1
            gen = self._ptt_watch_gen
            if self._ptt_watch_stop is not None:
                self._ptt_watch_stop.set()
            stop_event = threading.Event()
            self._ptt_watch_stop = stop_event

        def _watch() -> None:
            while not stop_event.wait(self._ptt_poll_interval):
                if not self.is_playing():
                    with self._ptt_lock:
                        if self._ptt_watch_gen != gen:
                            return
                        self._ptt_watch_stop = None
                    if self.ptt_manager is not None:
                        self.ptt_manager.release()
                    return

        thread = threading.Thread(target=_watch, daemon=True)
        thread.start()

    def stop_audio(self) -> None:
        """Stop any currently playing audio."""
        try:
            sd.stop()
            logger.debug("Audio playback stopped")
        except (OSError, RuntimeError) as e:
            logger.exception("Error stopping audio")
            self.console.print(f"[red]Error stopping audio:[/red] {e}")
        finally:
            self.release_ptt()

    @staticmethod
    def _get_stream() -> Any | None:
        """Return the current sounddevice stream, or None if playback has not started yet.

        Returns:
            Current sounddevice stream object, or None if no stream exists.

        """
        try:
            return sd.get_stream()
        except RuntimeError:
            return None

    def is_playing(self) -> bool:
        """Check if audio is currently playing.

        Returns:
            True if audio is currently playing, False otherwise.

        """
        stream = self._get_stream()
        if stream is None:
            return False
        try:
            return bool(stream.active)
        except sd.PortAudioError:
            return False

    # ─────────────────────────────────────────────────────────────────────────
    # Cache Management Methods
    # ─────────────────────────────────────────────────────────────────────────

    def preload_sounds(self, paths: list[Path]) -> int:
        """Pre-load sounds into cache.

        Args:
            paths: List of paths to audio files

        Returns:
            Number of sounds successfully preloaded

        """
        if not self.cache_enabled:
            logger.warning("Cache is disabled, skipping preload")
            return 0
        return self._cache.preload(paths)

    def clear_cache(self) -> None:
        """Clear the audio cache."""
        self._cache.clear()
        self.console.print("[green]✓[/green] Audio cache cleared")

    @property
    def cache_stats(self) -> dict[str, Any]:
        """Get cache statistics.

        Returns:
            Dictionary with cache statistics

        """
        return self._cache.stats

    def set_cache_enabled(self, enabled: bool) -> None:
        """Enable or disable caching.

        Args:
            enabled: Whether to enable caching

        """
        self.cache_enabled = enabled
        if not enabled:
            self._cache.clear()
        logger.info(f"Cache {'enabled' if enabled else 'disabled'}")

    def set_cache_size(self, size_mb: int) -> None:
        """Set the cache size limit.

        Args:
            size_mb: Maximum cache size in megabytes

        """
        # Create new cache with new size (clears existing cache)
        self._cache = LRUAudioCache(max_size_bytes=size_mb * 1024 * 1024)
        logger.info(f"Cache size set to {size_mb} MB")

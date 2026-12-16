"""Benchmark tests for performance optimizations (PRD-009)."""

import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from muc.scan_cache import ScanCache
from muc.soundboard import Soundboard
from muc.validators import AudioFileInfo
from tests.helpers import make_audio_file_info, touch_files


class TestStartupPerformance:
    """Benchmark tests for startup time."""

    @pytest.fixture
    def large_sound_library(self, tmp_path: Path) -> Path:
        """Create a library with 100 test sound files.

        Returns:
            Path to the temporary directory containing test sound files

        """
        touch_files(tmp_path, [f"sound_{i:03d}.wav" for i in range(100)])
        return tmp_path

    def test_cli_lazy_import_startup(self) -> None:
        """Running 'muc cli --help' in a fresh process should be fast and avoid heavy imports."""
        script = "\n".join(
            [
                "import io, sys, time",
                "from contextlib import redirect_stdout",
                "t0 = time.perf_counter()",
                "import muc.cli",
                "with redirect_stdout(io.StringIO()):",
                "    muc.cli.cli(['cli', '--help'], standalone_mode=False)",
                "elapsed = time.perf_counter() - t0",
                "heavy = [m for m in ('sounddevice', 'soundfile', 'numpy', 'pynput', 'textual') if m in sys.modules]",
                "print(f'{elapsed:.4f}')",
                "assert not heavy, f'Unexpected eager imports: {heavy}'",
            ],
        )
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            check=False,
        )

        assert proc.returncode == 0, f"Subprocess failed: {proc.stderr}"
        elapsed = float(proc.stdout.strip().splitlines()[-1])
        assert elapsed < 3.0, f"CLI import took {elapsed:.3f}s"

    def test_scan_cache_speeds_up_repeat_scan(
        self,
        large_sound_library: Path,
        tmp_path: Path,
        mock_audio_manager: MagicMock,
    ) -> None:
        """Repeat Soundboard scan using ScanCache should skip audio file validation on cache hits."""
        cache_file = tmp_path / "scan_cache.json"

        def slow_validate(file_path: Path) -> AudioFileInfo:
            time.sleep(0.001)
            return make_audio_file_info(file_path)

        with patch("muc.soundboard.validate_audio_file_safe", side_effect=slow_validate) as mock_validate:
            cold_start = time.perf_counter()
            cold_sb = Soundboard(
                mock_audio_manager,
                sounds_dirs=[large_sound_library],
                scan_cache=ScanCache(cache_file=cache_file),
            )
            cold_elapsed = time.perf_counter() - cold_start

            assert len(cold_sb.sounds) == 100
            assert mock_validate.call_count == 100
            assert cache_file.exists()

            mock_validate.reset_mock()

            warm_start = time.perf_counter()
            warm_sb = Soundboard(
                mock_audio_manager,
                sounds_dirs=[large_sound_library],
                scan_cache=ScanCache(cache_file=cache_file),
            )
            warm_elapsed = time.perf_counter() - warm_start

            assert len(warm_sb.sounds) == 100
            mock_validate.assert_not_called()
            assert warm_elapsed < cold_elapsed, (
                f"Warm scan ({warm_elapsed:.4f}s) was not faster than cold scan ({cold_elapsed:.4f}s)"
            )

"""Unit tests for downloader module."""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from rich.console import Console

from muc.downloader import (
    YouTubeDownloader,
    check_ffmpeg_available,
    check_yt_dlp_available,
)


@pytest.fixture
def downloader(console: Console, temp_dir: Path) -> YouTubeDownloader:
    """Create a YouTubeDownloader instance for testing."""
    return YouTubeDownloader(console, temp_dir)


def _make_mock_yt_dlp(
    *,
    extract_info: dict[str, Any] | None = None,
    download_side_effect: Callable[[list[str]], None] | None = None,
) -> tuple[MagicMock, MagicMock]:
    """Create a mocked ``yt_dlp`` module and ``YoutubeDL`` context-manager instance."""
    mock_yt_dlp = MagicMock()
    mock_ydl = MagicMock()
    mock_yt_dlp.YoutubeDL.return_value.__enter__.return_value = mock_ydl
    mock_yt_dlp.YoutubeDL.return_value.__exit__.return_value = False
    if extract_info is not None:
        mock_ydl.extract_info.return_value = extract_info
    if download_side_effect is not None:
        mock_ydl.download.side_effect = download_side_effect
    return mock_yt_dlp, mock_ydl


class TestCheckYtDlpAvailable:
    """Tests for check_yt_dlp_available function."""

    def test_returns_true_when_installed(self) -> None:
        """Should return True when yt-dlp is installed."""
        with patch.dict("sys.modules", {"yt_dlp": MagicMock()}):
            result = check_yt_dlp_available()
            assert result is True

    def test_returns_false_when_not_installed(self) -> None:
        """Should return False when yt-dlp is not installed."""
        with patch.dict("sys.modules", {"yt_dlp": None}), patch("builtins.__import__", side_effect=ImportError):
            result = check_yt_dlp_available()
            assert result is False


class TestCheckFfmpegAvailable:
    """Tests for check_ffmpeg_available function."""

    @pytest.mark.parametrize(
        ("which_result", "expected"),
        [
            ("/usr/bin/ffmpeg", True),
            (None, False),
        ],
    )
    def test_check_ffmpeg_available(self, which_result: str | None, expected: bool) -> None:
        """Should return True when ffmpeg is in PATH and False otherwise."""
        with patch("shutil.which", return_value=which_result):
            assert check_ffmpeg_available() is expected


class TestYouTubeDownloaderValidateUrl:
    """Tests for YouTubeDownloader.validate_url method."""

    @pytest.mark.parametrize(
        "url",
        [
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtu.be/dQw4w9WgXcQ",
            "https://www.youtube.com/shorts/dQw4w9WgXcQ",
            "youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtube.com/watch?v=dQw4w9WgXcQ",
        ],
    )
    def test_validates_valid_urls(self, downloader: YouTubeDownloader, url: str) -> None:
        """Should validate supported YouTube URL formats and extract video ID."""
        assert downloader.validate_url(url) == "dQw4w9WgXcQ"

    @pytest.mark.parametrize(
        "url",
        [
            "https://google.com",
            "https://vimeo.com/12345",
            "not a url",
            "",
            "https://youtube.com/user/someone",
            "https://youtube.com/watch?v=short",
        ],
    )
    def test_rejects_invalid_urls(self, downloader: YouTubeDownloader, url: str) -> None:
        """Should return None for invalid URLs or malformed video IDs."""
        assert downloader.validate_url(url) is None


class TestYouTubeDownloaderSanitizeFilename:
    """Tests for YouTubeDownloader._sanitize_filename method."""

    @pytest.mark.parametrize(
        ("raw", "expected", "case"),
        [
            ('Test<>:"/\\|?*Video', None, "invalid_chars"),
            ("My Cool Video", "My_Cool_Video", "exact"),
            ("A" * 100, None, "max_len"),
            ("...test file...", None, "strip_dots_spaces"),
            ("...", "download", "exact"),
        ],
    )
    def test_sanitize_filename(self, raw: str, expected: str | None, case: str) -> None:
        """Should sanitize filenames for filesystem safety."""
        result = YouTubeDownloader._sanitize_filename(raw)
        if case == "exact":
            assert result == expected
        elif case == "invalid_chars":
            for char in '<>:"/\\|?*':
                assert char not in result
        elif case == "max_len":
            assert len(result) <= 50
        elif case == "strip_dots_spaces":
            assert not result.startswith((".", " "))
            assert not result.endswith((".", " "))


class TestYouTubeDownloaderParseTime:
    """Tests for YouTubeDownloader._parse_time method."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("30", "00:00:30"),
            ("1:30", "00:01:30"),
            ("01:30:45", "01:30:45"),
            ("90", "00:01:30"),
            ("  30  ", "00:00:30"),
        ],
    )
    def test_parse_time(self, raw: str, expected: str) -> None:
        """Should normalize seconds, MM:SS, HH:MM:SS, and whitespace inputs."""
        assert YouTubeDownloader._parse_time(raw) == expected


class TestYouTubeDownloaderGetVideoInfo:
    """Tests for YouTubeDownloader.get_video_info method."""

    def test_returns_info_on_success(self, downloader: YouTubeDownloader) -> None:
        """Should return video info dict on success."""
        mock_yt_dlp, _ = _make_mock_yt_dlp(
            extract_info={
                "id": "dQw4w9WgXcQ",
                "title": "Test Video",
                "duration": 212,
                "uploader": "Test Channel",
                "view_count": 1000000,
            },
        )

        with patch.dict("sys.modules", {"yt_dlp": mock_yt_dlp}):
            result = downloader.get_video_info("https://youtube.com/watch?v=dQw4w9WgXcQ")

        assert result is not None
        assert result["id"] == "dQw4w9WgXcQ"
        assert result["title"] == "Test Video"
        assert result["duration"] == 212

    def test_returns_none_on_error(self, downloader: YouTubeDownloader) -> None:
        """Should return None on extraction error."""
        with (
            patch("muc.downloader.check_yt_dlp_available", return_value=True),
            patch.dict("sys.modules", {"yt_dlp": None}),
        ):
            result = downloader.get_video_info("https://youtube.com/watch?v=invalid")
            assert result is None


class TestYouTubeDownloaderDownload:
    """Tests for YouTubeDownloader.download method."""

    def test_returns_none_when_yt_dlp_missing(self, downloader: YouTubeDownloader) -> None:
        """Should return None when yt-dlp is not installed."""
        with patch.dict("sys.modules", {"yt_dlp": None}):
            assert downloader.download("https://youtube.com/watch?v=dQw4w9WgXcQ") is None

    def test_returns_none_when_ffmpeg_missing(self, downloader: YouTubeDownloader) -> None:
        """Should return None when ffmpeg is not available."""
        with (
            patch.dict("sys.modules", {"yt_dlp": MagicMock()}),
            patch("muc.downloader.check_ffmpeg_available", return_value=False),
            patch("shutil.which", return_value=None),
        ):
            result = downloader.download("https://youtube.com/watch?v=dQw4w9WgXcQ")
            assert result is None

    def test_returns_none_for_invalid_url(self, downloader: YouTubeDownloader) -> None:
        """Should return None for invalid URL."""
        with (
            patch.dict("sys.modules", {"yt_dlp": MagicMock()}),
            patch("muc.downloader.check_ffmpeg_available", return_value=True),
        ):
            assert downloader.download("https://invalid-url.com") is None


class TestYouTubeDownloaderIntegration:
    """Integration-style tests for YouTubeDownloader (mocked)."""

    def test_replaces_existing_output_file(self, downloader: YouTubeDownloader, temp_dir: Path) -> None:
        """Should overwrite an existing output file via Path.replace()."""
        existing_output = temp_dir / "my_sound.wav"
        existing_output.write_bytes(b"old audio")

        def mock_download(_urls: list[str]) -> None:
            (temp_dir / ".my_sound_temp.wav").write_bytes(b"new audio")

        mock_yt_dlp, _ = _make_mock_yt_dlp(download_side_effect=mock_download)

        with (
            patch.dict("sys.modules", {"yt_dlp": mock_yt_dlp}),
            patch("muc.downloader.check_ffmpeg_available", return_value=True),
        ):
            result = downloader.download(
                "https://youtube.com/watch?v=test123abcd",
                output_name="my_sound",
            )

        assert result == existing_output
        assert existing_output.read_bytes() == b"new audio"

    def test_progress_hook_supports_total_bytes_estimate_and_zero_total(
        self,
        downloader: YouTubeDownloader,
        temp_dir: Path,
    ) -> None:
        """Should compute progress from total_bytes_estimate and ignore zero totals."""
        mock_yt_dlp = MagicMock()
        mock_ydl = MagicMock()
        captured_opts: list[dict] = []

        def ydl_factory(opts: dict) -> MagicMock:
            captured_opts.append(opts)
            cm = MagicMock()
            cm.__enter__.return_value = mock_ydl
            cm.__exit__.return_value = False
            return cm

        mock_yt_dlp.YoutubeDL.side_effect = ydl_factory

        def mock_download(_urls: list) -> None:
            hook = captured_opts[0]["progress_hooks"][0]
            hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes_estimate": 200})
            hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes_estimate": 0})
            hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 0})
            hook({"status": "finished"})
            (temp_dir / ".clip_temp.wav").touch()

        mock_ydl.download.side_effect = mock_download
        progress_callback = MagicMock()

        with (
            patch.dict("sys.modules", {"yt_dlp": mock_yt_dlp}),
            patch("muc.downloader.check_ffmpeg_available", return_value=True),
        ):
            result = downloader.download(
                "https://youtube.com/watch?v=test123abcd",
                output_name="clip",
                progress_callback=progress_callback,
            )

        assert result == temp_dir / "clip.wav"
        assert progress_callback.call_args_list == [
            ((25.0, "Downloading..."), {}),
            ((100, "Converting..."), {}),
        ]

    def test_uses_provided_video_info_without_refetching(
        self,
        downloader: YouTubeDownloader,
        temp_dir: Path,
    ) -> None:
        """Should use pre-fetched video_info instead of calling get_video_info again."""

        def mock_download(_urls: list[str]) -> None:
            (temp_dir / ".Pre_Fetched_Title_temp.wav").touch()

        mock_yt_dlp, _ = _make_mock_yt_dlp(download_side_effect=mock_download)

        with (
            patch.dict("sys.modules", {"yt_dlp": mock_yt_dlp}),
            patch("muc.downloader.check_ffmpeg_available", return_value=True),
            patch.object(downloader, "get_video_info") as mock_get_info,
        ):
            result = downloader.download(
                "https://youtube.com/watch?v=test123abcd",
                video_info={"id": "test123abcd", "title": "Pre Fetched Title"},
            )

        mock_get_info.assert_not_called()
        assert result == temp_dir / "Pre_Fetched_Title.wav"

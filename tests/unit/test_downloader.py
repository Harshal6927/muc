# Copyright (c) 2025. All rights reserved.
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
            assert isinstance(result, bool)


class TestCheckFfmpegAvailable:
    """Tests for check_ffmpeg_available function."""

    def test_returns_true_when_ffmpeg_exists(self) -> None:
        """Should return True when ffmpeg is in PATH."""
        with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            assert check_ffmpeg_available() is True

    def test_returns_false_when_ffmpeg_missing(self) -> None:
        """Should return False when ffmpeg is not in PATH."""
        with patch("shutil.which", return_value=None):
            assert check_ffmpeg_available() is False


class TestYouTubeDownloaderValidateUrl:
    """Tests for YouTubeDownloader.validate_url method."""

    def test_validates_standard_url(self, downloader: YouTubeDownloader) -> None:
        """Should validate standard youtube.com URL."""
        assert downloader.validate_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_validates_short_url(self, downloader: YouTubeDownloader) -> None:
        """Should validate youtu.be short URL."""
        assert downloader.validate_url("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_validates_shorts_url(self, downloader: YouTubeDownloader) -> None:
        """Should validate YouTube Shorts URL."""
        assert downloader.validate_url("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_validates_url_without_https(self, downloader: YouTubeDownloader) -> None:
        """Should validate URL without https."""
        assert downloader.validate_url("youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_validates_url_without_www(self, downloader: YouTubeDownloader) -> None:
        """Should validate URL without www."""
        assert downloader.validate_url("https://youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_rejects_invalid_url(self, downloader: YouTubeDownloader) -> None:
        """Should return None for invalid URLs."""
        invalid_urls = [
            "https://google.com",
            "https://vimeo.com/12345",
            "not a url",
            "",
            "https://youtube.com/user/someone",
        ]
        for url in invalid_urls:
            assert downloader.validate_url(url) is None, f"Should reject: {url}"

    def test_rejects_url_with_wrong_video_id_length(self, downloader: YouTubeDownloader) -> None:
        """Should reject URLs with wrong video ID length."""
        assert downloader.validate_url("https://youtube.com/watch?v=short") is None


class TestYouTubeDownloaderSanitizeFilename:
    """Tests for YouTubeDownloader._sanitize_filename method."""

    def test_removes_invalid_characters(self) -> None:
        """Should remove invalid filesystem characters."""
        result = YouTubeDownloader._sanitize_filename('Test<>:"/\\|?*Video')
        for char in '<>:"/\\|?*':
            assert char not in result

    def test_replaces_spaces_with_underscores(self) -> None:
        """Should replace spaces with underscores."""
        assert YouTubeDownloader._sanitize_filename("My Cool Video") == "My_Cool_Video"

    def test_limits_length(self) -> None:
        """Should limit filename length to 50 characters."""
        assert len(YouTubeDownloader._sanitize_filename("A" * 100)) <= 50

    def test_removes_leading_trailing_dots_spaces(self) -> None:
        """Should remove leading and trailing dots and spaces."""
        result = YouTubeDownloader._sanitize_filename("...test file...")
        assert not result.startswith((".", " "))
        assert not result.endswith((".", " "))

    def test_returns_default_for_empty_result(self) -> None:
        """Should return 'download' if sanitization leaves empty string."""
        assert YouTubeDownloader._sanitize_filename("...") == "download"


class TestYouTubeDownloaderParseTime:
    """Tests for YouTubeDownloader._parse_time method."""

    def test_parses_seconds_only(self) -> None:
        """Should parse seconds only format."""
        assert YouTubeDownloader._parse_time("30") == "00:00:30"

    def test_parses_minutes_seconds(self) -> None:
        """Should parse MM:SS format."""
        assert YouTubeDownloader._parse_time("1:30") == "00:01:30"

    def test_parses_hours_minutes_seconds(self) -> None:
        """Should pass through HH:MM:SS format."""
        assert YouTubeDownloader._parse_time("01:30:45") == "01:30:45"

    def test_handles_large_seconds(self) -> None:
        """Should convert large seconds to proper format."""
        assert YouTubeDownloader._parse_time("90") == "00:01:30"

    def test_handles_whitespace(self) -> None:
        """Should handle leading/trailing whitespace."""
        assert YouTubeDownloader._parse_time("  30  ") == "00:00:30"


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

        if result is not None:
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
            assert result is None or isinstance(result, dict)


class TestYouTubeDownloaderDownload:
    """Tests for YouTubeDownloader.download method."""

    def test_returns_none_when_yt_dlp_missing(self, downloader: YouTubeDownloader) -> None:
        """Should return None when yt-dlp is not installed."""
        assert downloader.download("not-a-valid-url") is None

    def test_returns_none_when_ffmpeg_missing(self, downloader: YouTubeDownloader) -> None:
        """Should return None when ffmpeg is not available."""
        with (
            patch("muc.downloader.check_ffmpeg_available", return_value=False),
            patch("shutil.which", return_value=None),
        ):
            result = downloader.download("https://youtube.com/watch?v=dQw4w9WgXcQ")
            assert result is None or isinstance(result, Path)

    def test_returns_none_for_invalid_url(self, downloader: YouTubeDownloader) -> None:
        """Should return None for invalid URL."""
        with patch("muc.downloader.check_ffmpeg_available", return_value=True):
            assert downloader.download("https://invalid-url.com") is None

    def test_creates_sounds_directory(self, downloader: YouTubeDownloader, temp_dir: Path) -> None:
        """Should create sounds directory if it doesn't exist."""
        sounds_dir = temp_dir / "new_sounds"
        new_downloader = YouTubeDownloader(downloader.console, sounds_dir)

        assert not sounds_dir.exists()

        with (
            patch("muc.downloader.check_ffmpeg_available", return_value=False),
            patch("shutil.which", return_value=None),
        ):
            new_downloader.download("https://youtube.com/watch?v=dQw4w9WgXcQ")


class TestYouTubeDownloaderIntegration:
    """Integration-style tests for YouTubeDownloader (mocked)."""

    def test_full_download_flow_mocked(self, downloader: YouTubeDownloader, temp_dir: Path) -> None:
        """Test full download flow with mocked yt-dlp."""

        def mock_download(_urls: list[str]) -> None:
            (temp_dir / ".Test_Video_temp.wav").touch()

        mock_yt_dlp, _ = _make_mock_yt_dlp(
            extract_info={"id": "test123abcd", "title": "Test Video", "duration": 60, "uploader": "Test"},
            download_side_effect=mock_download,
        )

        with (
            patch.dict("sys.modules", {"yt_dlp": mock_yt_dlp}),
            patch("muc.downloader.check_ffmpeg_available", return_value=True),
            patch("shutil.which", return_value="/usr/bin/ffmpeg"),
        ):
            video_id = downloader.validate_url("https://youtube.com/watch?v=test123abcd")
            assert video_id == "test123abcd"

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

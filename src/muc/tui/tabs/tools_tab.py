"""Audio tools tab (Trim, Normalize, YouTube Download) for MUC Soundboard TUI."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from textual import work
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.widgets import (
    Button,
    Checkbox,
    DataTable,
    Input,
    Label,
    ProgressBar,
    Select,
    Static,
    TabbedContent,
    TabPane,
)

from muc.audio_tools import AudioNormalizer, AudioTrimmer
from muc.downloader import YouTubeDownloader, check_ffmpeg_available, check_yt_dlp_available

if TYPE_CHECKING:
    from pathlib import Path

    from muc.tui.app import MUCApp


class ToolsTab(Container):
    """Trim audio files, normalize levels, and download sounds from YouTube."""

    @property
    def muc_app(self) -> MUCApp:
        """Return the typed MUCApp instance."""
        return cast("MUCApp", self.app)

    def compose(self) -> ComposeResult:
        """Compose sub-tabs for Trim, Normalize, and YouTube Download."""
        with TabbedContent(id="tools-subtabs"):
            with TabPane("Trim", id="subtab-trim"):
                with Vertical(classes="form-grid"):
                    with Horizontal(classes="form-row"):
                        yield Label("Sound:", classes="form-label")
                        yield Select([], id="trim-sound", allow_blank=True)
                    with Horizontal(classes="form-row"):
                        yield Label("Start (s / M:SS):", classes="form-label")
                        yield Input(value="0", id="trim-start")
                        yield Label("End (optional):", classes="form-label")
                        yield Input(placeholder="e.g. 0:05", id="trim-end")
                    with Horizontal(classes="form-row"):
                        yield Label("Fade In (s):", classes="form-label")
                        yield Input(value="0", id="trim-fade-in")
                        yield Label("Fade Out (s):", classes="form-label")
                        yield Input(value="0", id="trim-fade-out")
                    with Horizontal(classes="form-row"):
                        yield Label("Output Name:", classes="form-label")
                        yield Input(placeholder="Optional (defaults to *_trimmed)", id="trim-output")
                    yield Button("✂ Trim Audio", id="btn-trim-run", variant="primary")
                yield Static("", id="trim-status", classes="hint-text")

            with TabPane("Normalize", id="subtab-normalize"):
                with Vertical(classes="form-grid"):
                    with Horizontal(classes="form-row"):
                        yield Label("Target:", classes="form-label")
                        yield Select([("All Sounds", "__all__")], value="__all__", id="norm-sound", allow_blank=False)
                        yield Label("Target dB:", classes="form-label")
                        yield Input(value="-3.0", id="norm-target-db")
                    with Horizontal(classes="form-row"):
                        yield Label("Mode:", classes="form-label")
                        yield Select(
                            [("Peak", "peak"), ("RMS", "rms")], value="peak", id="norm-mode", allow_blank=False
                        )
                        yield Checkbox("Overwrite original files (in-place)", value=False, id="norm-in-place")
                    with Horizontal(classes="action-bar"):
                        yield Button("Analyze Levels", id="btn-norm-analyze")
                        yield Button("Normalize", id="btn-norm-run", variant="primary")
                yield DataTable(id="norm-table", cursor_type="row")

            with TabPane("YouTube Download", id="subtab-download"):
                yield Static("", id="dl-prereqs", classes="stats-box")
                with Vertical(classes="form-grid"):
                    with Horizontal(classes="form-row"):
                        yield Label("YouTube URL:", classes="form-label")
                        yield Input(placeholder="https://youtube.com/watch?v=...", id="dl-url")
                    with Horizontal(classes="form-row"):
                        yield Label("Output Name:", classes="form-label")
                        yield Input(placeholder="Optional", id="dl-name")
                        yield Label("Format:", classes="form-label")
                        yield Select(
                            [("WAV", "wav"), ("MP3", "mp3"), ("OGG", "ogg")],
                            value="wav",
                            id="dl-format",
                            allow_blank=False,
                        )
                    with Horizontal(classes="form-row"):
                        yield Label("Start Time:", classes="form-label")
                        yield Input(placeholder="e.g. 0:15", id="dl-start")
                        yield Label("End Time:", classes="form-label")
                        yield Input(placeholder="e.g. 0:30", id="dl-end")
                    yield Button("⬇ Download Audio", id="btn-dl-run", variant="primary")
                yield ProgressBar(total=100, show_eta=False, id="dl-progress")
                yield Static("Ready.", id="dl-status", classes="hint-text")

    def on_mount(self) -> None:
        """Initialize analysis table and sound selectors."""
        self.query_one("#norm-table", DataTable).add_columns("Sound", "Peak (dB)", "RMS (dB)", "Duration", "Status")
        self.refresh_data()

    def refresh_data(self) -> None:
        """Refresh sound selectors and downloader prerequisite status."""
        sound_names = sorted(self.muc_app.soundboard.sounds.keys())

        trim_select = self.query_one("#trim-sound", Select)
        trim_options = [(n, n) for n in sound_names]
        trim_select.set_options(trim_options)

        norm_select = self.query_one("#norm-sound", Select)
        norm_options: list[tuple[str, str]] = [("All Sounds", "__all__")]
        norm_options.extend((n, n) for n in sound_names)
        norm_select.set_options(norm_options)

        has_ytdlp = check_yt_dlp_available()
        has_ffmpeg = check_ffmpeg_available()
        yt_str = "[green]✓ installed[/green]" if has_ytdlp else "[red]✗ missing (uv sync --extra yt-dlp)[/red]"
        ff_str = "[green]✓ in PATH[/green]" if has_ffmpeg else "[red]✗ missing from PATH[/red]"
        self.query_one("#dl-prereqs", Static).update(
            f"[bold]yt-dlp:[/bold] {yt_str}   │   [bold]ffmpeg:[/bold] {ff_str}"
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Trim, Normalize, and Download buttons."""
        btn_id = event.button.id
        if btn_id == "btn-trim-run":
            self._start_trim()
        elif btn_id == "btn-norm-analyze":
            self._start_analyze()
        elif btn_id == "btn-norm-run":
            self._start_normalize()
        elif btn_id == "btn-dl-run":
            self._start_download()

    def _start_trim(self) -> None:
        sound_val = self.query_one("#trim-sound", Select).value
        if not isinstance(sound_val, str) or sound_val not in self.muc_app.soundboard.sounds:
            self.muc_app.notify("Select a sound to trim.", severity="warning")
            return

        input_path = self.muc_app.soundboard.sounds[sound_val]
        start_str = self.query_one("#trim-start", Input).value.strip() or "0"
        end_str = self.query_one("#trim-end", Input).value.strip()
        fade_in_str = self.query_one("#trim-fade-in", Input).value.strip() or "0"
        fade_out_str = self.query_one("#trim-fade-out", Input).value.strip() or "0"
        output_name = self.query_one("#trim-output", Input).value.strip()

        try:
            start_secs = AudioTrimmer.parse_time_to_seconds(start_str)
            end_secs = AudioTrimmer.parse_time_to_seconds(end_str) if end_str else None
            fade_in = float(fade_in_str)
            fade_out = float(fade_out_str)
        except ValueError as e:
            self.muc_app.notify(f"Invalid trim parameter: {e}", severity="error")
            return

        output_path = input_path.parent / f"{output_name}{input_path.suffix}" if output_name else None
        self.query_one("#trim-status", Static).update("Trimming...")
        self._trim_worker(input_path, output_path, start_secs, end_secs, fade_in, fade_out)

    @work(thread=True)
    def _trim_worker(
        self,
        input_path: Path,
        output_path: Path | None,
        start: float,
        end: float | None,
        fade_in: float,
        fade_out: float,
    ) -> None:
        try:
            result = AudioTrimmer().trim(
                input_path=input_path,
                output_path=output_path,
                start=start,
                end=end,
                fade_in=fade_in,
                fade_out=fade_out,
            )
            if self.muc_app.is_running:
                self.muc_app.call_from_thread(self._on_trim_done, result, None)
        except Exception as e:  # noqa: BLE001
            if self.muc_app.is_running:
                self.muc_app.call_from_thread(self._on_trim_done, None, str(e))

    def _on_trim_done(self, result: Path | None, error: str | None) -> None:
        if error:
            self.query_one("#trim-status", Static).update(f"Trim failed: {error}")
            self.muc_app.notify(f"Trim failed: {error}", severity="error")
            return
        if result is not None:
            self.query_one("#trim-status", Static).update(f"Created: {result.name}")
            self.muc_app.action_rescan_sounds()
            self.muc_app.notify(f"Trimmed audio saved to {result.name}.")

    def _resolve_norm_files(self) -> list[Path] | None:
        target_val = self.query_one("#norm-sound", Select).value
        sb = self.muc_app.soundboard
        if target_val == "__all__":
            files = [sb.sounds[n] for n in sorted(sb.sounds)]
        elif isinstance(target_val, str) and target_val in sb.sounds:
            files = [sb.sounds[target_val]]
        else:
            files = []
        if not files:
            self.muc_app.notify("No sounds available to process.", severity="warning")
            return None
        return files

    def _start_analyze(self) -> None:
        files = self._resolve_norm_files()
        if files:
            self._analyze_worker(files)

    @work(thread=True)
    def _analyze_worker(self, files: list[Path]) -> None:
        rows: list[tuple[str, str, str, str, str]] = []
        for f in files:
            try:
                info = AudioNormalizer.analyze(f)
                if info["peak_db"] > -1:
                    status = "CLIPPING"
                elif info["peak_db"] < -12:
                    status = "QUIET"
                else:
                    status = "OK"
                rows.append(
                    (f.stem, f"{info['peak_db']:.1f}", f"{info['rms_db']:.1f}", f"{info['duration']:.1f}s", status)
                )
            except Exception as e:  # noqa: BLE001
                rows.append((f.stem, "-", "-", "-", f"ERR: {e}"))
        if self.muc_app.is_running:
            self.muc_app.call_from_thread(self._populate_norm_table, rows)

    def _populate_norm_table(self, rows: list[tuple[str, str, str, str, str]]) -> None:
        table = self.query_one("#norm-table", DataTable)
        table.clear()
        for row in rows:
            table.add_row(*row)
        self.muc_app.notify(f"Analyzed {len(rows)} sound(s).")

    def _start_normalize(self) -> None:
        files = self._resolve_norm_files()
        if not files:
            return
        try:
            target_db = float(self.query_one("#norm-target-db", Input).value.strip() or "-3.0")
        except ValueError:
            self.muc_app.notify("Invalid target dB value.", severity="error")
            return
        mode_val = self.query_one("#norm-mode", Select).value
        mode = str(mode_val) if isinstance(mode_val, str) else "peak"
        in_place = self.query_one("#norm-in-place", Checkbox).value
        self._normalize_worker(files, target_db, mode, in_place)

    @work(thread=True)
    def _normalize_worker(self, files: list[Path], target_db: float, mode: str, in_place: bool) -> None:
        results = AudioNormalizer().normalize_batch(files, target_db=target_db, mode=mode, in_place=in_place)
        if self.muc_app.is_running:
            self.muc_app.call_from_thread(self._on_normalize_done, len(results))

    def _on_normalize_done(self, count: int) -> None:
        self.muc_app.action_rescan_sounds()
        self.muc_app.notify(f"Normalized {count} sound file(s).")

    def _start_download(self) -> None:
        if not check_yt_dlp_available():
            self.muc_app.notify("yt-dlp is not installed.", severity="error")
            return
        if not check_ffmpeg_available():
            self.muc_app.notify("ffmpeg is not installed in PATH.", severity="error")
            return

        url = self.query_one("#dl-url", Input).value.strip()
        profile = self.muc_app.profile_manager.get_active_profile()
        sounds_dir = profile.get_sounds_paths()[0]
        downloader = YouTubeDownloader(self.muc_app.app_context.console, sounds_dir)

        if not url or not downloader.validate_url(url):
            self.muc_app.notify("Invalid YouTube URL.", severity="error")
            return

        name = self.query_one("#dl-name", Input).value.strip() or None
        start = self.query_one("#dl-start", Input).value.strip() or None
        end = self.query_one("#dl-end", Input).value.strip() or None
        fmt_val = self.query_one("#dl-format", Select).value
        audio_format = str(fmt_val) if isinstance(fmt_val, str) else "wav"

        self.query_one("#dl-progress", ProgressBar).update(progress=0)
        self.query_one("#dl-status", Static).update("Downloading...")
        self._download_worker(downloader, url, name, start, end, audio_format)

    @work(thread=True)
    def _download_worker(
        self,
        downloader: YouTubeDownloader,
        url: str,
        name: str | None,
        start: str | None,
        end: str | None,
        audio_format: str,
    ) -> None:
        def on_progress(percent: float, status: str) -> None:
            if self.muc_app.is_running:
                self.muc_app.call_from_thread(self._update_dl_progress, percent, status)

        result = downloader.download(
            url=url,
            output_name=name,
            start_time=start,
            end_time=end,
            audio_format=audio_format,
            progress_callback=on_progress,
        )
        if self.muc_app.is_running:
            self.muc_app.call_from_thread(self._on_download_done, result)

    def _update_dl_progress(self, percent: float, status: str) -> None:
        self.query_one("#dl-progress", ProgressBar).update(progress=percent)
        self.query_one("#dl-status", Static).update(f"{status} ({percent:.0f}%)")

    def _on_download_done(self, result: Path | None) -> None:
        if result is not None:
            self.query_one("#dl-progress", ProgressBar).update(progress=100)
            self.query_one("#dl-status", Static).update(f"Saved: {result}")
            self.muc_app.action_rescan_sounds()
            self.muc_app.notify(f"Downloaded '{result.name}'.")
        else:
            self.query_one("#dl-status", Static).update("Download failed.")
            self.muc_app.notify("YouTube download failed.", severity="error")

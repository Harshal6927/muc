# Copyright (c) 2025. All rights reserved.
"""Sound library, metadata, and validation CLI commands for MUC Soundboard."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import rich_click as click
from rich.panel import Panel
from rich.table import Table

from muc.context import get_app_context
from muc.exceptions import MUCError
from muc.search import highlight_match, search_sounds

if TYPE_CHECKING:
    from pathlib import Path


@click.command()
@click.option("--tag", "-t", "filter_tag", help="Filter by tag (comma-separated for multiple)")
@click.option("--favorites", "-f", is_flag=True, help="Show only favorites")
@click.pass_context
def sounds(ctx: click.Context, filter_tag: str | None, favorites: bool) -> None:
    """List all available sounds in your library.

    Use --tag to filter by tags, --favorites to show only favorites.
    """
    app = get_app_context(ctx)
    soundboard = app.soundboard
    metadata = app.metadata_manager

    if not soundboard.sounds:
        app.console.print("[red]✗[/red] No sounds found.")
        app.console.print(f"[dim]Add audio files to: {soundboard.sounds_dir}[/dim]")
        sys.exit(1)

    sound_names = sorted(soundboard.sounds.keys())

    # Filter by tag if specified
    if filter_tag:
        filter_tags = [t.strip() for t in filter_tag.split(",")]
        tagged_sounds = set(metadata.get_sounds_by_tags(filter_tags))
        sound_names = [s for s in sound_names if s in tagged_sounds]
        if not sound_names:
            app.console.print(f"[yellow]⚠[/yellow] No sounds found with tag(s): {filter_tag}")
            return

    # Filter by favorites if specified
    if favorites:
        favorite_sounds = set(metadata.get_favorites())
        sound_names = [s for s in sound_names if s in favorite_sounds]
        if not sound_names:
            app.console.print("[yellow]⚠[/yellow] No favorite sounds yet. Use 'muc favorite <sound>' to add.")
            return

    title = "★ Favorite Sounds" if favorites else "Available Sounds"
    table = Table(title=title, show_header=True, header_style="bold cyan")
    table.add_column("#", style="dim", width=4, justify="right")
    table.add_column("Sound Name", style="white")
    table.add_column("Vol", style="cyan", justify="center", width=5)
    table.add_column("Tags", style="blue", max_width=20)
    table.add_column("Hotkey", style="green", justify="center", width=10)
    table.add_column("Plays", style="dim", justify="right", width=6)

    soundboard.setup_hotkeys()
    sound_to_hotkey = {v: k for k, v in soundboard.hotkeys.items()}

    for idx, name in enumerate(sound_names, 1):
        meta = metadata.get_metadata(name)

        vol_display = f"{int(meta.volume * 100)}%"

        tags_str = ", ".join(meta.tags[:3]) if meta.tags else "-"
        if len(meta.tags) > 3:
            tags_str += "..."

        hotkey = sound_to_hotkey.get(name)
        hotkey_display = hotkey.upper() if hotkey else "-"

        fav_indicator = "★ " if meta.favorite else ""
        name_display = f"{fav_indicator}{name}"

        table.add_row(
            str(idx),
            name_display,
            vol_display,
            tags_str,
            hotkey_display,
            str(meta.play_count),
        )

    app.console.print(table)


@click.command()
@click.argument("query", required=False)
@click.pass_context
def search(ctx: click.Context, query: str | None) -> None:
    """Search for sounds by name with fuzzy matching.

    Supports fuzzy matching for typos and partial names.

    Examples:
        muc search air         # Find sounds containing 'air'
        muc search rickrol     # Fuzzy match for 'rickroll'

    """
    app = get_app_context(ctx)
    soundboard = app.soundboard
    metadata = app.metadata_manager

    if not soundboard.sounds:
        app.console.print("[red]✗[/red] No sounds found.")
        sys.exit(1)

    if not query:
        query = str(click.prompt("Search for"))

    tags_map = {name: metadata.get_metadata(name).tags for name in soundboard.sounds}

    results = search_sounds(query, soundboard.sounds, tags_map)

    if not results:
        app.console.print(f"[yellow]⚠[/yellow] No sounds matching '{query}'")
        return

    table = Table(title=f"Search Results for '{query}'", show_header=True)
    table.add_column("#", style="dim", width=4)
    table.add_column("Sound Name", style="white")
    table.add_column("Tags", style="blue", max_width=24)
    table.add_column("Match", style="cyan")
    table.add_column("Score", style="green", justify="right")

    for idx, result in enumerate(results, 1):
        score_pct = f"{int(result.score * 100)}%"
        highlighted_name = highlight_match(result.name, query)
        sound_tags = tags_map.get(result.name, [])
        if sound_tags:
            tags_display = ", ".join(highlight_match(t, query) for t in sound_tags[:3])
            if len(sound_tags) > 3:
                tags_display += "..."
        else:
            tags_display = "-"
        table.add_row(str(idx), highlighted_name, tags_display, result.match_type, score_pct)

    app.console.print(table)

    if len(results) == 1:
        if click.confirm(f"Play '{results[0].name}'?"):
            soundboard.play_sound(results[0].name, blocking=True)
    elif click.confirm("Play a result?"):
        choice = click.prompt("Enter number", type=int, default=1)
        if 1 <= choice <= len(results):
            soundboard.play_sound(results[choice - 1].name, blocking=True)


@click.command()
@click.argument("sound_name")
@click.option("--preview", "-p", is_flag=True, help="Play first 3 seconds")
@click.pass_context
def info(ctx: click.Context, sound_name: str, preview: bool) -> None:
    """Show detailed information about a sound.

    Example: muc info airhorn
    """
    from muc.validators import validate_audio_file

    app = get_app_context(ctx)
    soundboard = app.soundboard
    metadata = app.metadata_manager

    if sound_name not in soundboard.sounds:
        app.console.print(f"[red]✗[/red] Sound '{sound_name}' not found")
        sys.exit(1)

    audio_path = soundboard.sounds[sound_name]
    meta = metadata.get_metadata(sound_name)

    try:
        file_info = validate_audio_file(audio_path)
    except MUCError as e:
        app.console.print(f"[red]✗[/red] Cannot read file: {e.message}")
        if e.suggestion:
            app.console.print(f"[dim]💡 {e.suggestion}[/dim]")
        sys.exit(1)

    duration_mins = int(file_info.duration // 60)
    duration_secs = file_info.duration % 60
    duration_str = f"{duration_mins}:{duration_secs:05.2f}"

    file_size = audio_path.stat().st_size
    size_str = f"{file_size / (1024 * 1024):.1f} MB" if file_size > 1024 * 1024 else f"{file_size / 1024:.1f} KB"

    last_played_str = meta.last_played.strftime("%Y-%m-%d %H:%M") if meta.last_played else "Never"

    info_text = f"""[bold cyan]{sound_name}[/bold cyan]

[bold]File Information[/bold]
├── Path: {audio_path}
├── Format: {file_info.format}
├── Size: {size_str}
├── Duration: {duration_str}
├── Sample Rate: {file_info.sample_rate} Hz
└── Channels: {file_info.channels} ({"Stereo" if file_info.channels >= 2 else "Mono"})

[bold]Metadata[/bold]
├── Tags: {", ".join(meta.tags) if meta.tags else "None"}
├── Volume: {int(meta.volume * 100)}%
├── Favorite: {"Yes ★" if meta.favorite else "No"}
├── Play Count: {meta.play_count}
└── Last Played: {last_played_str}"""

    app.console.print(Panel(info_text, title=f"Sound Info: {sound_name}", border_style="cyan"))

    if preview:
        app.console.print("\n[dim]Playing preview...[/dim]")
        soundboard.play_sound(sound_name, blocking=True, max_duration=3.0)


@click.command()
@click.argument("sound_name")
@click.argument("tags", nargs=-1, required=True)
@click.pass_context
def tag(ctx: click.Context, sound_name: str, tags: tuple[str, ...]) -> None:
    """Add tags to a sound.

    Example: muc tag airhorn meme loud effect
    """
    app = get_app_context(ctx)
    soundboard = app.soundboard
    metadata = app.metadata_manager

    if sound_name not in soundboard.sounds:
        app.console.print(f"[red]✗[/red] Sound '{sound_name}' not found")
        sys.exit(1)

    added = metadata.add_tags(sound_name, tags)

    if added:
        app.console.print(f"[green]✓[/green] Added tags to '{sound_name}': {', '.join(added)}")
    else:
        app.console.print(f"[yellow]⚠[/yellow] All tags already exist on '{sound_name}'")


@click.command()
@click.argument("sound_name")
@click.argument("tags", nargs=-1, required=True)
@click.pass_context
def untag(ctx: click.Context, sound_name: str, tags: tuple[str, ...]) -> None:
    """Remove tags from a sound.

    Example: muc untag airhorn loud
    """
    app = get_app_context(ctx)
    soundboard = app.soundboard
    metadata = app.metadata_manager

    if sound_name not in soundboard.sounds:
        app.console.print(f"[red]✗[/red] Sound '{sound_name}' not found")
        sys.exit(1)

    removed = metadata.remove_tags(sound_name, tags)

    if removed:
        app.console.print(f"[green]✓[/green] Removed tags from '{sound_name}': {', '.join(removed)}")
    else:
        app.console.print(f"[yellow]⚠[/yellow] None of the specified tags were on '{sound_name}'")


@click.command()
@click.option("--cleanup", is_flag=True, help="Remove tags not assigned to any sound")
@click.pass_context
def tags(ctx: click.Context, cleanup: bool) -> None:
    """List all tags with their usage counts."""
    app = get_app_context(ctx)
    metadata = app.metadata_manager

    if cleanup:
        removed = metadata.cleanup_unused_tags()
        app.console.print(f"[green]✓[/green] Removed {removed} unused tag(s)")
        return

    tag_counts = metadata.get_all_tags_with_counts()

    if not tag_counts:
        app.console.print("[yellow]⚠[/yellow] No tags found. Use 'muc tag <sound> <tags>' to add tags.")
        return

    table = Table(title="Tags", show_header=True, header_style="bold cyan")
    table.add_column("Tag", style="blue")
    table.add_column("Sounds", style="white", justify="right")

    for tag_name, count in sorted(tag_counts.items()):
        table.add_row(tag_name, str(count))

    app.console.print(table)


@click.command()
@click.argument("sound_name")
@click.option("--on", "set_on", is_flag=True, help="Set as favorite")
@click.option("--off", "set_off", is_flag=True, help="Remove from favorites")
@click.pass_context
def favorite(ctx: click.Context, sound_name: str, set_on: bool, set_off: bool) -> None:
    """Toggle or set favorite status for a sound.

    Examples:
        muc favorite airhorn          # Toggle
        muc favorite airhorn --on     # Add to favorites
        muc favorite airhorn --off    # Remove from favorites

    """
    app = get_app_context(ctx)
    soundboard = app.soundboard
    metadata = app.metadata_manager

    if sound_name not in soundboard.sounds:
        app.console.print(f"[red]✗[/red] Sound '{sound_name}' not found")
        sys.exit(1)

    if set_on:
        metadata.set_favorite(sound_name, is_favorite=True)
        is_fav = True
    elif set_off:
        metadata.set_favorite(sound_name, is_favorite=False)
        is_fav = False
    else:
        is_fav = metadata.toggle_favorite(sound_name)

    status = "[yellow]★[/yellow] Favorite" if is_fav else "Not favorite"
    app.console.print(f"[green]✓[/green] '{sound_name}' is now: {status}")


@click.command()
@click.pass_context
def favorites(ctx: click.Context) -> None:
    """List all favorite sounds."""
    app = get_app_context(ctx)
    soundboard = app.soundboard
    metadata = app.metadata_manager

    favorites_list = [name for name in soundboard.sounds if metadata.get_metadata(name).favorite]

    if not favorites_list:
        app.console.print("[yellow]⚠[/yellow] No favorites yet. Use 'muc favorite <sound>' to add.")
        return

    soundboard.setup_hotkeys()
    sound_to_hotkey = {v: k for k, v in soundboard.hotkeys.items()}

    table = Table(title="★ Favorite Sounds", show_header=True, header_style="bold yellow")
    table.add_column("#", style="dim", width=4)
    table.add_column("Sound Name", style="white")
    table.add_column("Hotkey", style="green")

    for idx, name in enumerate(sorted(favorites_list), 1):
        hotkey = sound_to_hotkey.get(name)
        table.add_row(str(idx), name, hotkey.upper() if hotkey else "-")

    app.console.print(table)


@click.command(name="sound-volume")
@click.argument("sound_name")
@click.argument("level", type=click.FloatRange(0.0, 2.0), required=False)
@click.pass_context
def sound_volume(ctx: click.Context, sound_name: str, level: float | None) -> None:
    """Set or display volume for a specific sound.

    Volume range: 0.0 (mute) to 2.0 (200%).
    Final volume = sound_volume x global_volume

    Examples:
        muc sound-volume airhorn 0.5   # Set to 50%
        muc sound-volume airhorn       # Show current

    """
    app = get_app_context(ctx)
    soundboard = app.soundboard
    metadata = app.metadata_manager

    if sound_name not in soundboard.sounds:
        app.console.print(f"[red]✗[/red] Sound '{sound_name}' not found")
        sys.exit(1)

    meta = metadata.get_metadata(sound_name)

    if level is None:
        percentage = int(meta.volume * 100)
        app.console.print(f"[cyan]Volume for '{sound_name}':[/cyan] {percentage}%")
    else:
        metadata.set_volume(sound_name, level)
        percentage = int(level * 100)
        app.console.print(f"[green]✓[/green] Volume for '{sound_name}' set to {percentage}%")


@click.command()
@click.pass_context
def validate(ctx: click.Context) -> None:
    """Validate audio files and check configured sound directories."""
    from muc.sounds_directories import SoundsDirectoryManager
    from muc.validators import MAX_AUDIO_DURATION, validate_audio_file_safe

    app = get_app_context(ctx)
    soundboard = app.soundboard
    profile = app.profile_manager.get_active_profile()

    duration_warnings: list[tuple[str, Path, float]] = []
    for sound_name, audio_path in sorted(soundboard.sounds.items()):
        file_info = soundboard.scan_cache.get_or_validate(audio_path, validate_audio_file_safe)
        if file_info.duration > MAX_AUDIO_DURATION:
            duration_warnings.append((sound_name, audio_path, file_info.duration))

    dir_manager = SoundsDirectoryManager(profile.get_sounds_paths())
    conflicts = dir_manager.get_conflicts()

    app.console.print(f"\n[green]✓[/green] Valid sounds: [bold]{len(soundboard.sounds)}[/bold]")

    if soundboard.invalid_files:
        invalid_table = Table(title="Invalid Audio Files", show_header=True, header_style="bold red")
        invalid_table.add_column("File", style="white")
        invalid_table.add_column("Error", style="red")

        for file_path, error_msg in soundboard.invalid_files:
            invalid_table.add_row(str(file_path), error_msg)

        app.console.print(invalid_table)
    else:
        app.console.print("[green]✓[/green] No invalid audio files found")

    if duration_warnings:
        app.console.print(
            f"\n[yellow]⚠[/yellow] {len(duration_warnings)} sound(s) exceed recommended "
            f"{MAX_AUDIO_DURATION // 60} minute duration:",
        )
        warn_table = Table(title="Duration Warnings", show_header=True, header_style="bold yellow")
        warn_table.add_column("Sound Name", style="white")
        warn_table.add_column("Duration", style="yellow", justify="right")
        warn_table.add_column("Path", style="dim")

        for sound_name, file_path, duration in duration_warnings:
            mins = int(duration // 60)
            secs = duration % 60
            warn_table.add_row(sound_name, f"{mins}:{secs:05.2f}", str(file_path))

        app.console.print(warn_table)

    if conflicts:
        app.console.print(f"\n[yellow]⚠[/yellow] Found {len(conflicts)} sound(s) with name conflicts:\n")
        conflict_table = Table(show_header=True, header_style="bold yellow")
        conflict_table.add_column("Sound Name", style="white")
        conflict_table.add_column("Sources", style="dim")
        conflict_table.add_column("Active", style="green")

        for name, sources in sorted(conflicts.items()):
            source_list = "\n".join(str(src) for src, _ in sources[:-1])
            active_source = str(sources[-1][0])
            conflict_table.add_row(name, source_list, active_source)

        app.console.print(conflict_table)
        app.console.print("\n[dim]Note: When names conflict, the sound from the last directory is used[/dim]")
    else:
        app.console.print("[green]✓[/green] No sound name conflicts found")

    if soundboard.invalid_files:
        sys.exit(1)


def register_commands(cli_group: click.Group) -> None:
    """Register sound library and metadata commands on the root CLI group."""
    for cmd in (
        sounds,
        search,
        info,
        tag,
        untag,
        tags,
        favorite,
        favorites,
        sound_volume,
        validate,
    ):
        cli_group.add_command(cmd)

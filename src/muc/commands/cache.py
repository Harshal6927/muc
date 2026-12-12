# Copyright (c) 2025. All rights reserved.
"""Audio cache management CLI commands."""

from __future__ import annotations

import sys
from pathlib import Path

import rich_click as click
from rich.table import Table

from muc.context import get_app_context


def register_commands(cli_group: click.Group) -> None:
    """Register cache command group on the root CLI group."""

    @cli_group.group()
    def cache() -> None:
        """Manage the audio cache.

        The cache stores recently played sounds in memory for faster playback.
        """

    @cache.command(name="stats")
    @click.pass_context
    def cache_stats(ctx: click.Context) -> None:
        """Show cache statistics.

        Displays information about cache usage, hit rate, and memory consumption.
        """
        app = get_app_context(ctx)
        audio_manager = app.audio_manager
        stats = audio_manager.cache_stats

        table = Table(title="Audio Cache Statistics", show_header=True, header_style="bold cyan")
        table.add_column("Metric", style="white")
        table.add_column("Value", style="cyan", justify="right")

        table.add_row("Cached Sounds", str(stats["entries"]))
        table.add_row("Cache Size", f"{stats['size_mb']:.1f} MB")
        table.add_row("Max Size", f"{stats['max_size_mb']:.1f} MB")
        table.add_row("Cache Hits", str(stats["hits"]))
        table.add_row("Cache Misses", str(stats["misses"]))
        table.add_row("Hit Rate", f"{stats['hit_rate_percent']:.1f}%")

        app.console.print(table)

        if not audio_manager.cache_enabled:
            app.console.print("\n[yellow]⚠[/yellow] Cache is currently disabled")

    @cache.command(name="clear")
    @click.pass_context
    def cache_clear(ctx: click.Context) -> None:
        """Clear the audio cache.

        Removes all cached sounds from memory.
        """
        app = get_app_context(ctx)
        app.audio_manager.clear_cache()

    @cache.command(name="preload")
    @click.option("--hotkeys", "-h", is_flag=True, help="Preload sounds bound to hotkeys")
    @click.option("--favorites", "-f", is_flag=True, help="Preload favorite sounds")
    @click.option("--all", "preload_all", is_flag=True, help="Preload all sounds")
    @click.pass_context
    def cache_preload(ctx: click.Context, hotkeys: bool, favorites: bool, preload_all: bool) -> None:
        """Pre-load sounds into cache for faster playback.

        Examples:
            muc cache preload --hotkeys     # Preload hotkey sounds
            muc cache preload --favorites   # Preload favorites
            muc cache preload --all         # Preload all sounds

        """
        app = get_app_context(ctx)
        soundboard = app.soundboard
        audio_manager = app.audio_manager

        if not audio_manager.cache_enabled:
            app.console.print("[yellow]⚠[/yellow] Cache is disabled. Enable with 'muc cache enable'")
            return

        paths: list[Path] = []

        if preload_all:
            paths = list(soundboard.sounds.values())
        else:
            if hotkeys:
                soundboard.setup_hotkeys()
                for sound_name in soundboard.hotkeys.values():
                    if sound_name in soundboard.sounds:
                        paths.append(soundboard.sounds[sound_name])

            if favorites:
                metadata = app.metadata_manager
                for name in soundboard.sounds:
                    if metadata.get_metadata(name).favorite:
                        paths.append(soundboard.sounds[name])

        if not paths:
            app.console.print("[yellow]⚠[/yellow] No sounds to preload. Use --hotkeys, --favorites, or --all")
            return

        # Remove duplicates
        paths = list(set(paths))

        app.console.print(f"[cyan]Preloading {len(paths)} sounds...[/cyan]")
        loaded = audio_manager.preload_sounds(paths)
        app.console.print(f"[green]✓[/green] Preloaded {loaded} sounds into cache")

    @cache.command(name="enable")
    @click.pass_context
    def cache_enable(ctx: click.Context) -> None:
        """Enable the audio cache."""
        app = get_app_context(ctx)
        pm = app.profile_manager
        profile = pm.get_active_profile()
        profile.cache_enabled = True
        pm.save_profile(profile)
        app.console.print("[green]✓[/green] Audio cache enabled")

    @cache.command(name="disable")
    @click.pass_context
    def cache_disable(ctx: click.Context) -> None:
        """Disable the audio cache."""
        app = get_app_context(ctx)
        pm = app.profile_manager
        profile = pm.get_active_profile()
        profile.cache_enabled = False
        pm.save_profile(profile)
        app.console.print("[green]✓[/green] Audio cache disabled")

    @cache.command(name="size")
    @click.argument("size_mb", type=int)
    @click.pass_context
    def cache_set_size(ctx: click.Context, size_mb: int) -> None:
        """Set the maximum cache size in MB.

        Example: muc cache size 200
        """
        app = get_app_context(ctx)
        if size_mb < 1:
            app.console.print("[red]✗[/red] Cache size must be at least 1 MB")
            sys.exit(1)

        pm = app.profile_manager
        profile = pm.get_active_profile()
        profile.cache_size_mb = size_mb
        pm.save_profile(profile)
        app.console.print(f"[green]✓[/green] Cache size set to {size_mb} MB")

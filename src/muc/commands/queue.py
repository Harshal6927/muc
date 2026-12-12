# Copyright (c) 2025. All rights reserved.
"""Queue and playlist management CLI commands."""

from __future__ import annotations

import rich_click as click
from rich.table import Table

from muc.context import get_app_context


def register_commands(cli_group: click.Group) -> None:
    """Register queue and playlist command groups on the root CLI group."""

    @cli_group.group()
    def queue() -> None:
        """Manage the sound playback queue."""

    @queue.command(name="add")
    @click.argument("sound_names", nargs=-1, required=True)
    @click.pass_context
    def queue_add(ctx: click.Context, sound_names: tuple[str, ...]) -> None:
        """Add sounds to the queue.

        Example: muc queue add airhorn rickroll explosion
        """
        app = get_app_context(ctx)
        soundboard = app.soundboard
        queue_mgr = app.queue_manager

        # Validate sound names
        valid_sounds = []
        for name in sound_names:
            if name in soundboard.sounds:
                valid_sounds.append(name)
            else:
                app.console.print(f"[yellow]⚠[/yellow] Sound '{name}' not found, skipping")

        if valid_sounds:
            queue_mgr.add(*valid_sounds)
            app.console.print(f"[green]✓[/green] Added {len(valid_sounds)} sound(s) to queue")
            app.console.print(f"[dim]Queue size: {queue_mgr.size()}[/dim]")
        else:
            app.console.print("[red]✗[/red] No valid sounds to add")

    @queue.command(name="show")
    @click.pass_context
    def queue_show(ctx: click.Context) -> None:
        """Display the current queue."""
        app = get_app_context(ctx)
        items = app.queue_manager.peek()

        if not items:
            app.console.print("[yellow]⚠[/yellow] Queue is empty")
            return

        table = Table(title="Sound Queue", show_header=True, header_style="bold cyan")
        table.add_column("#", style="dim", width=4, justify="right")
        table.add_column("Sound Name", style="white")

        for idx, name in enumerate(items, 1):
            table.add_row(str(idx), name)

        app.console.print(table)

    @queue.command(name="clear")
    @click.pass_context
    def queue_clear(ctx: click.Context) -> None:
        """Clear the queue."""
        app = get_app_context(ctx)
        count = app.queue_manager.clear()
        app.console.print(f"[green]✓[/green] Cleared {count} sound(s) from queue")

    @queue.command(name="play")
    @click.pass_context
    def queue_play(ctx: click.Context) -> None:
        """Play all sounds in the queue sequentially."""
        app = get_app_context(ctx)
        soundboard = app.soundboard
        queue_mgr = app.queue_manager

        if queue_mgr.is_empty():
            app.console.print("[yellow]⚠[/yellow] Queue is empty")
            return

        total = queue_mgr.size()
        app.console.print(f"\n[bold cyan]Playing {total} sounds from queue...[/bold cyan]")
        app.console.print("[dim]Press Ctrl+C to stop[/dim]\n")

        try:
            idx = 1
            while True:
                sound_name = queue_mgr.next()
                if sound_name is None:
                    break
                app.console.print(f"[cyan][{idx}/{total}][/cyan] ", end="")
                soundboard.play_sound(sound_name, blocking=True)
                idx += 1
        except KeyboardInterrupt:
            app.console.print("\n[yellow]⏸[/yellow] Queue playback interrupted.")
            soundboard.stop_sound()

    @queue.command(name="skip")
    @click.pass_context
    def queue_skip(ctx: click.Context) -> None:
        """Skip the next sound in the queue."""
        app = get_app_context(ctx)
        queue_mgr = app.queue_manager
        skipped = queue_mgr.next()
        if skipped:
            app.console.print(f"[green]✓[/green] Skipped: {skipped}")
            app.console.print(f"[dim]Remaining: {queue_mgr.size()}[/dim]")
        else:
            app.console.print("[yellow]⚠[/yellow] Queue is empty")

    @queue.command(name="shuffle")
    @click.pass_context
    def queue_shuffle(ctx: click.Context) -> None:
        """Shuffle the queue."""
        app = get_app_context(ctx)
        queue_mgr = app.queue_manager
        if queue_mgr.is_empty():
            app.console.print("[yellow]⚠[/yellow] Queue is empty")
            return
        queue_mgr.shuffle()
        app.console.print("[green]✓[/green] Queue shuffled")

    @queue.command(name="remove")
    @click.argument("sound_name")
    @click.pass_context
    def queue_remove(ctx: click.Context, sound_name: str) -> None:
        """Remove all occurrences of a sound from the queue.

        Example: muc queue remove airhorn
        """
        app = get_app_context(ctx)
        queue_mgr = app.queue_manager
        removed = queue_mgr.remove(sound_name)
        if removed > 0:
            app.console.print(f"[green]✓[/green] Removed {removed} occurrence(s) of '{sound_name}' from queue")
            app.console.print(f"[dim]Queue size: {queue_mgr.size()}[/dim]")
        else:
            app.console.print(f"[yellow]⚠[/yellow] Sound '{sound_name}' not found in queue")

    @cli_group.group()
    def playlist() -> None:
        """Manage saved playlists."""

    @playlist.command(name="save")
    @click.argument("name")
    @click.pass_context
    def playlist_save(ctx: click.Context, name: str) -> None:
        """Save the current queue as a playlist.

        Example: muc playlist save gaming
        """
        app = get_app_context(ctx)
        queue_mgr = app.queue_manager
        if queue_mgr.save_playlist(name):
            app.console.print(f"[green]✓[/green] Saved playlist '{name}' ({queue_mgr.size()} sounds)")
        else:
            app.console.print("[red]✗[/red] Cannot save empty queue as playlist")

    @playlist.command(name="load")
    @click.argument("name")
    @click.option("--append", "-a", is_flag=True, help="Append to current queue instead of replacing")
    @click.pass_context
    def playlist_load(ctx: click.Context, name: str, append: bool) -> None:
        """Load a playlist into the queue.

        Example: muc playlist load gaming
        """
        app = get_app_context(ctx)
        queue_mgr = app.queue_manager
        if queue_mgr.load_playlist(name, append=append):
            action = "Appended" if append else "Loaded"
            app.console.print(f"[green]✓[/green] {action} playlist '{name}' ({queue_mgr.size()} sounds in queue)")
        else:
            app.console.print(f"[red]✗[/red] Playlist '{name}' not found")

    @playlist.command(name="list")
    @click.pass_context
    def playlist_list(ctx: click.Context) -> None:
        """Show all saved playlists."""
        app = get_app_context(ctx)
        playlists = app.queue_manager.list_playlists()

        if not playlists:
            app.console.print("[yellow]⚠[/yellow] No playlists saved. Use 'muc playlist save <name>' to create one.")
            return

        table = Table(title="Saved Playlists", show_header=True, header_style="bold cyan")
        table.add_column("Name", style="white")
        table.add_column("Sounds", style="cyan", justify="right")

        for name, count in sorted(playlists.items()):
            table.add_row(name, str(count))

        app.console.print(table)

    @playlist.command(name="delete")
    @click.argument("name")
    @click.pass_context
    def playlist_delete(ctx: click.Context, name: str) -> None:
        """Delete a saved playlist.

        Example: muc playlist delete gaming
        """
        app = get_app_context(ctx)
        if app.queue_manager.delete_playlist(name):
            app.console.print(f"[green]✓[/green] Deleted playlist '{name}'")
        else:
            app.console.print(f"[red]✗[/red] Playlist '{name}' not found")

    @playlist.command(name="show")
    @click.argument("name")
    @click.pass_context
    def playlist_show(ctx: click.Context, name: str) -> None:
        """Show contents of a playlist.

        Example: muc playlist show gaming
        """
        app = get_app_context(ctx)
        sounds = app.queue_manager.get_playlist(name)

        if sounds is None:
            app.console.print(f"[red]✗[/red] Playlist '{name}' not found")
            return

        table = Table(title=f"Playlist: {name}", show_header=True, header_style="bold cyan")
        table.add_column("#", style="dim", width=4, justify="right")
        table.add_column("Sound Name", style="white")

        for idx, sound_name in enumerate(sounds, 1):
            table.add_row(str(idx), sound_name)

        app.console.print(table)

    @playlist.command(name="rename")
    @click.argument("old_name")
    @click.argument("new_name")
    @click.pass_context
    def playlist_rename(ctx: click.Context, old_name: str, new_name: str) -> None:
        """Rename a saved playlist.

        Example: muc playlist rename gaming chill
        """
        app = get_app_context(ctx)
        if app.queue_manager.rename_playlist(old_name, new_name):
            app.console.print(f"[green]✓[/green] Renamed playlist '{old_name}' to '{new_name}'")
        else:
            app.console.print(
                f"[red]✗[/red] Could not rename playlist '{old_name}' to '{new_name}' "
                "(not found or target already exists)",
            )

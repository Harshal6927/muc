# Copyright (c) 2025. All rights reserved.
"""Hotkey management CLI commands."""

from __future__ import annotations

import sys

import rich_click as click

from muc.context import get_app_context


def register_commands(cli_group: click.Group) -> None:
    """Register hotkey commands on the root CLI group."""

    @cli_group.command()
    @click.pass_context
    def hotkeys(ctx: click.Context) -> None:
        """Show all configured hotkey bindings."""
        app = get_app_context(ctx)
        soundboard = app.soundboard

        if not soundboard.sounds:
            app.console.print("[red]✗[/red] No sounds found.")
            sys.exit(1)

        soundboard.setup_hotkeys()
        soundboard.list_hotkeys()

    @cli_group.command()
    @click.argument("hotkey")
    @click.argument("sound_name")
    @click.pass_context
    def bind(ctx: click.Context, hotkey: str, sound_name: str) -> None:
        """Bind a hotkey to a sound.

        Hotkey format: <modifier>+<modifier>+<key>

        Examples:
            muc bind f1 airhorn
            muc bind "<ctrl>+<shift>+a" applause
            muc bind "<alt>+1" explosion

        Supported modifiers: ctrl, alt, shift, cmd (Mac)
        Supported keys: a-z, 0-9, f1-f12, space, etc.

        """
        app = get_app_context(ctx)
        soundboard = app.soundboard
        hotkey_mgr = app.hotkey_manager

        if sound_name not in soundboard.sounds:
            app.console.print(f"[red]✗[/red] Sound '{sound_name}' not found")
            sys.exit(1)

        # Normalize hotkey format
        normalized = hotkey_mgr.normalize_hotkey(hotkey)

        if not normalized:
            app.console.print(f"[red]✗[/red] Invalid hotkey format: {hotkey}")
            app.console.print("[dim]Use format like: f1, <ctrl>+a, <ctrl>+<shift>+1[/dim]")
            sys.exit(1)

        # Check for conflicts
        existing = hotkey_mgr.get_binding(normalized)
        if existing and existing != sound_name:
            app.console.print(f"[yellow]⚠[/yellow] Hotkey {normalized} is bound to '{existing}'")
            if not click.confirm("Override?"):
                return

        hotkey_mgr.bind(normalized, sound_name)
        app.console.print(f"[green]✓[/green] Bound {normalized.upper()} → {sound_name}")

    @cli_group.command()
    @click.argument("hotkey_or_sound")
    @click.pass_context
    def unbind(ctx: click.Context, hotkey_or_sound: str) -> None:
        """Unbind a hotkey or all hotkeys for a sound.

        Examples:
            muc unbind f1                    # Unbind F1 key
            muc unbind airhorn               # Unbind all keys for 'airhorn'

        """
        app = get_app_context(ctx)
        soundboard = app.soundboard
        hotkey_mgr = app.hotkey_manager

        # Check if it's a sound name
        if hotkey_or_sound in soundboard.sounds:
            count = hotkey_mgr.unbind_sound(hotkey_or_sound)
            if count > 0:
                app.console.print(f"[green]✓[/green] Unbound {count} hotkey(s) from '{hotkey_or_sound}'")
            else:
                app.console.print(f"[yellow]⚠[/yellow] No hotkeys bound to '{hotkey_or_sound}'")
        else:
            # Treat as hotkey
            normalized = hotkey_mgr.normalize_hotkey(hotkey_or_sound)
            if normalized and hotkey_mgr.unbind(normalized):
                app.console.print(f"[green]✓[/green] Unbound {normalized.upper()}")
            else:
                app.console.print(f"[yellow]⚠[/yellow] No binding found for {hotkey_or_sound}")

    @cli_group.command(name="hotkeys-reset")
    @click.pass_context
    def hotkeys_reset(ctx: click.Context) -> None:
        """Clear all custom hotkey bindings."""
        app = get_app_context(ctx)
        count = app.hotkey_manager.clear_all()
        app.console.print(f"[green]✓[/green] Cleared {count} custom hotkey binding(s)")

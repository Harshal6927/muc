"""Push-to-Talk (PTT) CLI commands for MUC Soundboard."""

from __future__ import annotations

import sys

import rich_click as click

from muc.context import AppContext, get_app_context
from muc.push_to_talk import format_ptt_key, normalize_ptt_key


def _print_ptt_status(app: AppContext) -> None:
    """Print the active profile's Push-to-Talk status."""
    profile = app.profile_manager.get_active_profile()
    state = "[bold green]ON[/bold green]" if profile.ptt_enabled else "[dim]OFF[/dim]"
    key_display = format_ptt_key(profile.ptt_key)
    app.console.print(f"[bold cyan]Push-to-Talk[/bold cyan] (profile: {profile.name})")
    app.console.print(f"  Status: {state}")
    app.console.print(f"  Key:    [bold]{key_display}[/bold]")


def register_commands(cli_group: click.Group) -> None:
    """Register push-to-talk commands on the root CLI group."""

    @cli_group.group(invoke_without_command=True)
    @click.pass_context
    def ptt(ctx: click.Context) -> None:
        """Configure and toggle Push-to-Talk (PTT).

        When enabled, MUC holds the configured keyboard key while audio plays
        and releases it when playback stops.
        """
        if ctx.invoked_subcommand is None:
            app = get_app_context(ctx)
            _print_ptt_status(app)

    @ptt.command(name="status")
    @click.pass_context
    def ptt_status(ctx: click.Context) -> None:
        """Show current Push-to-Talk status and configured key."""
        app = get_app_context(ctx)
        _print_ptt_status(app)

    @ptt.command(name="key")
    @click.argument("key")
    @click.option("--enable", "-e", is_flag=True, help="Also enable Push-to-Talk after setting the key.")
    @click.pass_context
    def ptt_key(ctx: click.Context, key: str, enable: bool) -> None:
        """Set the Push-to-Talk keyboard key.

        Examples:
            muc cli ptt key v
            muc cli ptt key caps_lock --enable
            muc cli ptt key lalt

        """
        app = get_app_context(ctx)
        normalized = normalize_ptt_key(key)
        if normalized is None:
            app.console.print(f"[red]✗[/red] Invalid push-to-talk key: {key}")
            app.console.print("[dim]Examples: v, k, space, caps_lock, lalt, lshift, f13[/dim]")
            sys.exit(1)

        pm = app.profile_manager
        profile = pm.get_active_profile()
        profile.ptt_key = normalized
        if enable:
            profile.ptt_enabled = True
        pm.save_profile(profile)

        if app._ptt_manager is not None:
            app._ptt_manager.set_key(normalized)
            if enable:
                app._ptt_manager.set_enabled(True)

        app.console.print(f"[green]✓[/green] Push-to-Talk key set to [bold]{format_ptt_key(normalized)}[/bold]")
        if enable:
            app.console.print("[green]✓[/green] Push-to-Talk enabled")

    @ptt.command(name="enable")
    @click.pass_context
    def ptt_enable(ctx: click.Context) -> None:
        """Enable Push-to-Talk."""
        app = get_app_context(ctx)
        pm = app.profile_manager
        profile = pm.get_active_profile()

        if profile.ptt_key is None:
            app.console.print(
                "[yellow]⚠[/yellow] No push-to-talk key configured. Set one first with 'muc cli ptt key <key>'.",
            )
            sys.exit(1)

        profile.ptt_enabled = True
        pm.save_profile(profile)
        if app._ptt_manager is not None:
            app._ptt_manager.set_enabled(True)

        app.console.print(
            f"[green]✓[/green] Push-to-Talk enabled ([bold]{format_ptt_key(profile.ptt_key)}[/bold])",
        )

    @ptt.command(name="disable")
    @click.pass_context
    def ptt_disable(ctx: click.Context) -> None:
        """Disable Push-to-Talk."""
        app = get_app_context(ctx)
        pm = app.profile_manager
        profile = pm.get_active_profile()
        profile.ptt_enabled = False
        pm.save_profile(profile)
        if app._ptt_manager is not None:
            app._ptt_manager.set_enabled(False)

        app.console.print("[green]✓[/green] Push-to-Talk disabled")

    @ptt.command(name="toggle")
    @click.pass_context
    def ptt_toggle(ctx: click.Context) -> None:
        """Toggle Push-to-Talk on or off."""
        app = get_app_context(ctx)
        pm = app.profile_manager
        profile = pm.get_active_profile()

        new_state = not profile.ptt_enabled
        if new_state and profile.ptt_key is None:
            app.console.print(
                "[yellow]⚠[/yellow] No push-to-talk key configured. Set one first with 'muc cli ptt key <key>'.",
            )
            sys.exit(1)

        profile.ptt_enabled = new_state
        pm.save_profile(profile)
        if app._ptt_manager is not None:
            app._ptt_manager.set_enabled(new_state)

        if new_state:
            app.console.print(
                f"[green]✓[/green] Push-to-Talk enabled ([bold]{format_ptt_key(profile.ptt_key)}[/bold])",
            )
        else:
            app.console.print("[green]✓[/green] Push-to-Talk disabled")

    @ptt.command(name="clear")
    @click.pass_context
    def ptt_clear(ctx: click.Context) -> None:
        """Clear the Push-to-Talk key and disable Push-to-Talk."""
        app = get_app_context(ctx)
        pm = app.profile_manager
        profile = pm.get_active_profile()
        profile.ptt_key = None
        profile.ptt_enabled = False
        pm.save_profile(profile)
        if app._ptt_manager is not None:
            app._ptt_manager.set_enabled(False)
            app._ptt_manager.set_key(None)

        app.console.print("[green]✓[/green] Push-to-Talk key cleared and disabled")

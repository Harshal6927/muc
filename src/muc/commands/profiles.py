"""Profile, configuration transfer, and sounds directory CLI commands."""

from __future__ import annotations

import sys
from pathlib import Path

import rich_click as click
from rich.panel import Panel
from rich.table import Table

from muc.context import get_app_context


def register_commands(cli_group: click.Group) -> None:
    """Register profile, config, and dirs command groups on the root CLI group."""

    @cli_group.group()
    def profile() -> None:
        """Manage configuration profiles.

        Profiles allow you to save different configurations for different
        games or scenarios (e.g., CS2, Battlefield, streaming).
        """

    @profile.command(name="list")
    @click.pass_context
    def profile_list(ctx: click.Context) -> None:
        """List all profiles.

        Shows all available profiles with their status and settings.
        """
        app = get_app_context(ctx)
        manager = app.profile_manager
        profiles = manager.list_profiles()
        active = manager.active_profile_name
        default = manager.default_profile_name

        table = Table(title="Configuration Profiles", show_header=True, header_style="bold cyan")
        table.add_column("Name", style="white")
        table.add_column("Display Name", style="dim")
        table.add_column("Status", justify="center")
        table.add_column("Device ID", justify="center")
        table.add_column("Volume", justify="center")

        for name in sorted(profiles):
            p = manager.get_profile(name)
            if not p:
                continue

            status = []
            if name == active:
                status.append("[green]ACTIVE[/green]")
            if name == default:
                status.append("[cyan]DEFAULT[/cyan]")
            status_str = " ".join(status) if status else "-"

            device_id = str(p.output_device_id) if p.output_device_id is not None else "-"
            volume_pct = f"{int(p.volume * 100)}%"

            table.add_row(name, p.display_name, status_str, device_id, volume_pct)

        app.console.print(table)

    @profile.command(name="create")
    @click.argument("name")
    @click.option("--display", "-d", help="Display name for the profile")
    @click.option("--description", help="Profile description")
    @click.option("--copy", "-c", "copy_from", help="Copy settings from existing profile")
    @click.pass_context
    def profile_create(
        ctx: click.Context,
        name: str,
        display: str | None,
        description: str | None,
        copy_from: str | None,
    ) -> None:
        """Create a new profile.

        Examples:
            muc profile create csgo
            muc profile create streaming --display "Streaming Mode"
            muc profile create bf2042 --copy csgo

        """
        app = get_app_context(ctx)
        manager = app.profile_manager

        try:
            p = manager.create_profile(
                name=name,
                display_name=display or "",
                description=description or "",
                copy_from=copy_from,
            )
            app.console.print(f"[green]✓[/green] Created profile: {p.display_name}")

            if click.confirm("Switch to this profile now?"):
                manager.switch_profile(name)
                app.console.print(f"[green]✓[/green] Switched to profile: {name}")

        except ValueError as e:
            app.console.print(f"[red]✗[/red] {e}")
            sys.exit(1)

    @profile.command(name="switch")
    @click.argument("name")
    @click.pass_context
    def profile_switch(ctx: click.Context, name: str) -> None:
        """Switch to a different profile.

        Example: muc profile switch csgo
        """
        app = get_app_context(ctx)
        manager = app.profile_manager
        p = manager.switch_profile(name)

        if p:
            app.console.print(f"[green]✓[/green] Switched to profile: {p.display_name}")
            app.console.print(f"[dim]Device: {p.output_device_id}, Volume: {int(p.volume * 100)}%[/dim]")
        else:
            app.console.print(f"[red]✗[/red] Profile '{name}' not found")
            app.console.print("[dim]Use 'muc profile list' to see available profiles[/dim]")
            sys.exit(1)

    @profile.command(name="delete")
    @click.argument("name")
    @click.option("--force", "-f", is_flag=True, help="Skip confirmation")
    @click.pass_context
    def profile_delete(ctx: click.Context, name: str, force: bool) -> None:
        """Delete a profile.

        Example: muc profile delete old-profile
        """
        app = get_app_context(ctx)
        manager = app.profile_manager

        if not force and not click.confirm(f"Delete profile '{name}'?"):
            return

        try:
            if manager.delete_profile(name):
                app.console.print(f"[green]✓[/green] Deleted profile: {name}")
            else:
                app.console.print(f"[red]✗[/red] Profile '{name}' not found")
                sys.exit(1)
        except ValueError as e:
            app.console.print(f"[red]✗[/red] {e}")
            sys.exit(1)

    @profile.command(name="show")
    @click.argument("name", required=False)
    @click.pass_context
    def profile_show(ctx: click.Context, name: str | None) -> None:
        """Show details of a profile.

        If no name provided, shows the active profile.

        Example: muc profile show csgo
        """
        app = get_app_context(ctx)
        manager = app.profile_manager

        if name is None:
            name = manager.active_profile_name

        p = manager.get_profile(name)
        if not p:
            app.console.print(f"[red]✗[/red] Profile '{name}' not found")
            sys.exit(1)

        from muc.push_to_talk import format_ptt_key

        ptt_state = "ON" if p.ptt_enabled else "OFF"
        ptt_display = f"{ptt_state} ({format_ptt_key(p.ptt_key)})"

        profile_info = f"""[bold cyan]{p.display_name}[/bold cyan] ({p.name})

[bold]Description:[/bold] {p.description or "None"}

[bold]Settings:[/bold]
├── Output Device ID: {p.output_device_id or "Not set"}
├── Volume: {int(p.volume * 100)}%
├── Sounds Directory: {p.sounds_dir or "Default"}
├── Sounds Directories: {len(p.sounds_dirs)} configured
├── Custom Hotkeys: {len(p.hotkeys)}
└── Push-to-Talk: {ptt_display}

[bold]Timestamps:[/bold]
├── Created: {p.created_at.strftime("%Y-%m-%d %H:%M")}
└── Updated: {p.updated_at.strftime("%Y-%m-%d %H:%M")}"""

        app.console.print(Panel(profile_info, title=f"Profile: {name}", border_style="cyan"))

    @profile.command(name="set-default")
    @click.argument("name")
    @click.pass_context
    def profile_set_default(ctx: click.Context, name: str) -> None:
        """Set the default profile.

        Example: muc profile set-default csgo
        """
        app = get_app_context(ctx)
        manager = app.profile_manager

        if manager.set_default_profile(name):
            app.console.print(f"[green]✓[/green] Set '{name}' as default profile")
        else:
            app.console.print(f"[red]✗[/red] Profile '{name}' not found")
            sys.exit(1)

    @cli_group.group(name="config")
    def config_group() -> None:
        """Manage configuration settings.

        Export and import configuration profiles to share with others or backup.
        """

    @config_group.command(name="export")
    @click.argument("output", type=click.Path())
    @click.option("--profile", "-p", "profile_name", help="Profile to export (default: active)")
    @click.option("--all", "export_all", is_flag=True, help="Export all profiles")
    @click.option("--no-hotkeys", is_flag=True, help="Exclude hotkey bindings")
    @click.pass_context
    def config_export(
        ctx: click.Context,
        output: str,
        profile_name: str | None,
        export_all: bool,
        no_hotkeys: bool,
    ) -> None:
        """Export configuration to a file.

        Examples:
            muc config export my-config.json
            muc config export backup.zip --all
            muc config export csgo.json --profile csgo

        """
        from muc.config_transfer import ConfigTransfer

        app = get_app_context(ctx)
        transfer = ConfigTransfer(app.profile_manager)
        output_path = Path(output)

        try:
            if export_all:
                result = transfer.export_all(output_path)
                app.console.print(f"[green]✓[/green] Exported all profiles to: {result}")
            else:
                name = profile_name or transfer.profile_manager.active_profile_name
                result = transfer.export_profile(
                    name,
                    output_path,
                    include_hotkeys=not no_hotkeys,
                )
                app.console.print(f"[green]✓[/green] Exported profile '{name}' to: {result}")
        except ValueError as e:
            app.console.print(f"[red]✗[/red] {e}")
            sys.exit(1)

    @config_group.command(name="import")
    @click.argument("input_file", type=click.Path(exists=True))
    @click.option("--name", "-n", help="Import with different name")
    @click.option("--overwrite", is_flag=True, help="Overwrite existing profile")
    @click.option("--sounds-dir", type=click.Path(), help="Sounds directory to use")
    @click.pass_context
    def config_import(
        ctx: click.Context,
        input_file: str,
        name: str | None,
        overwrite: bool,
        sounds_dir: str | None,
    ) -> None:
        """Import configuration from a file.

        Examples:
            muc config import my-config.json
            muc config import friend-config.json --name friend-settings
            muc config import backup.zip --overwrite

        """
        from muc.config_transfer import ConfigTransfer

        app = get_app_context(ctx)
        transfer = ConfigTransfer(app.profile_manager)
        input_path = Path(input_file)

        try:
            if input_path.suffix == ".zip":
                imported = transfer.import_all(input_path, overwrite=overwrite)
                app.console.print(f"[green]✓[/green] Imported {len(imported)} profiles: {', '.join(imported)}")
            else:
                p = transfer.import_profile(
                    input_path,
                    new_name=name,
                    overwrite=overwrite,
                    sounds_dir=Path(sounds_dir) if sounds_dir else None,
                )
                app.console.print(f"[green]✓[/green] Imported profile: {p.display_name}")
        except ValueError as e:
            app.console.print(f"[red]✗[/red] {e}")
            sys.exit(1)

    @cli_group.group(name="dirs")
    def directories() -> None:
        """Manage sounds directories.

        Configure multiple directories to load sounds from.
        Sounds from later directories override earlier ones with the same name.
        """

    @directories.command(name="list")
    @click.pass_context
    def dirs_list(ctx: click.Context) -> None:
        """List all configured sounds directories."""
        from muc.sounds_directories import SoundsDirectoryManager

        app = get_app_context(ctx)
        p = app.profile_manager.get_active_profile()

        manager = SoundsDirectoryManager(p.get_sounds_paths())
        manager.list_directories(app.console)

    @directories.command(name="add")
    @click.argument("path", type=click.Path())
    @click.pass_context
    def dirs_add(ctx: click.Context, path: str) -> None:
        """Add a sounds directory.

        Example: muc dirs add ~/more-sounds
        """
        app = get_app_context(ctx)
        pm = app.profile_manager
        p = pm.get_active_profile()

        path_obj = Path(path).resolve()

        dirs = list(p.sounds_dirs)
        if not dirs and p.sounds_dir:
            dirs = [p.sounds_dir]

        if str(path_obj) in dirs:
            app.console.print(f"[yellow]⚠[/yellow] Directory already configured: {path_obj}")
            return

        if not path_obj.exists():
            if click.confirm("Directory doesn't exist. Create it?"):
                path_obj.mkdir(parents=True, exist_ok=True)
            else:
                return

        dirs.append(str(path_obj))
        p.sounds_dirs = dirs
        pm.save_profile(p)

        app.console.print(f"[green]✓[/green] Added directory: {path_obj}")

    @directories.command(name="remove")
    @click.argument("path", type=click.Path())
    @click.pass_context
    def dirs_remove(ctx: click.Context, path: str) -> None:
        """Remove a sounds directory.

        Example: muc dirs remove ~/old-sounds
        """
        app = get_app_context(ctx)
        pm = app.profile_manager
        p = pm.get_active_profile()

        path_obj = Path(path).resolve()

        dirs = list(p.sounds_dirs)
        if not dirs:
            app.console.print("[yellow]⚠[/yellow] No directories configured")
            return

        if str(path_obj) not in dirs:
            app.console.print(f"[yellow]⚠[/yellow] Directory not configured: {path_obj}")
            return

        dirs.remove(str(path_obj))
        p.sounds_dirs = dirs
        pm.save_profile(p)

        app.console.print(f"[green]✓[/green] Removed directory: {path_obj}")

    @directories.command(name="conflicts")
    @click.pass_context
    def dirs_conflicts(ctx: click.Context) -> None:
        """Show sound name conflicts across directories.

        When the same sound name exists in multiple directories,
        the sound from the last directory in the list is used.
        """
        from muc.sounds_directories import SoundsDirectoryManager

        app = get_app_context(ctx)
        p = app.profile_manager.get_active_profile()

        manager = SoundsDirectoryManager(p.get_sounds_paths())
        manager.show_conflicts(app.console)

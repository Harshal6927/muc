"""Thin CLI entrypoint for MUC Soundboard."""

import sys

import rich_click as click
from rich.console import Console
from rich.panel import Panel

from muc import __version__
from muc.commands import (
    cache,
    hotkeys,
    library,
    playback,
    profiles,
    ptt,
    queue,
    tools,
)
from muc.context import AppContext, MUCRichGroup
from muc.exceptions import MUCError
from muc.logging_config import init_logging

# Configure rich-click
click.rich_click.TEXT_MARKUP = "rich"
click.rich_click.SHOW_ARGUMENTS = True
click.rich_click.GROUP_ARGUMENTS_OPTIONS = True
click.rich_click.STYLE_ERRORS_SUGGESTION = "magenta italic"
click.rich_click.ERRORS_SUGGESTION = "Try running the '--help' flag for more information."
click.rich_click.MAX_WIDTH = 100

console = Console()


@click.group(cls=MUCRichGroup, invoke_without_command=True)
@click.option("--debug", is_flag=True, help="Enable debug logging")
@click.pass_context
@click.version_option(version=__version__, prog_name="muc")
def cli(ctx: click.Context, debug: bool) -> None:
    """[bold cyan]MUC Soundboard[/bold cyan].

    Play audio files through your microphone in games using hotkeys.
    Perfect for CS, Battlefield, COD, and more! 🎮🎵
    """
    init_logging(debug=debug)

    if not isinstance(ctx.obj, AppContext):
        ctx.obj = AppContext(console=console, debug=debug)
    else:
        ctx.obj.debug = debug

    if ctx.invoked_subcommand is None:
        from muc.tui import run_tui

        run_tui(ctx.obj)


@cli.group(name="cli", cls=MUCRichGroup, invoke_without_command=True)
@click.pass_context
def cli_commands(ctx: click.Context) -> None:
    """Run MUC Soundboard CLI subcommands."""
    if ctx.invoked_subcommand is None:
        app = ctx.obj if isinstance(ctx.obj, AppContext) else AppContext(console=console)
        app.console.print(
            Panel.fit(
                "[bold cyan]MUC Soundboard CLI[/bold cyan]\n"
                "Play audio through your microphone in games!\n\n"
                "Run [bold]muc cli --help[/bold] to see all commands.\n"
                "Run [bold]muc[/bold] to launch the interactive TUI.",
                border_style="cyan",
            ),
        )


for _module in (playback, library, hotkeys, queue, profiles, ptt, tools, cache):
    _module.register_commands(cli_commands)


def main() -> None:
    """Entry point for the CLI."""
    try:
        cli()
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted.[/yellow]")
        sys.exit(130)
    except MUCError as e:
        console.print(f"\n[red]✗[/red] {e.message}")
        console.print(f"[dim]💡 {e.suggestion}[/dim]")
        console.print(f"\n[dim]Error code: E{e.code} | Run with --debug for more details[/dim]")
        sys.exit(1)
    except (OSError, RuntimeError) as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

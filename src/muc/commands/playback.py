# Copyright (c) 2025. All rights reserved.
"""Playback and device CLI commands for MUC Soundboard."""

from __future__ import annotations

import contextlib
import sys
import threading
import time
from typing import Any

import rich_click as click

from muc.context import get_app_context, save_profile_device


@click.command()
@click.pass_context
def setup(ctx: click.Context) -> None:
    """Configure your audio output device.

    Guides you through selecting a virtual audio device (like VB-Cable)
    to route sound to your microphone in games.
    """
    from muc.audio_manager import AudioManager

    app = get_app_context(ctx)
    pm = app.profile_manager
    profile = pm.get_active_profile()
    audio_manager = AudioManager(app.console)

    app.console.print("\n[bold cyan]═══ Setup Wizard ═══[/bold cyan]\n")

    # Show all devices
    audio_manager.print_devices()

    # Check for virtual cable
    virtual_cable = audio_manager.find_virtual_cable()
    if virtual_cable is not None:
        app.console.print(
            f"[green]✓[/green] Found virtual audio device at ID [bold]{virtual_cable}[/bold]",
        )
        if click.confirm("Use this device?", default=True):
            audio_manager.set_output_device(virtual_cable)
            save_profile_device(pm, profile, audio_manager, virtual_cable)
            app.console.print("[green]✓[/green] Configuration saved!")
            return
    else:
        app.console.print("[yellow]⚠[/yellow] No virtual audio cable detected!")
        app.console.print("\n[dim]You need VB-Cable or similar virtual audio device.[/dim]")
        app.console.print("[dim]Download VB-Cable: https://vb-audio.com/Cable/[/dim]\n")

    # Manual selection
    device_id = click.prompt("Enter the device ID to use as output", type=int)
    if audio_manager.set_output_device(device_id):
        save_profile_device(pm, profile, audio_manager, device_id)
        app.console.print("[green]✓[/green] Configuration saved!")
    else:
        app.console.print("[red]✗[/red] Invalid device selection.")
        sys.exit(1)


@click.command()
@click.pass_context
def devices(ctx: click.Context) -> None:
    """List all available audio devices on your system."""
    from muc.audio_manager import AudioManager

    app = get_app_context(ctx)
    audio_manager = AudioManager(app.console)
    audio_manager.print_devices()


@click.command()
@click.argument("sound_name", required=False)
@click.pass_context
def play(ctx: click.Context, sound_name: str | None) -> None:
    """Play a sound by name.

    If no sound name is provided, shows a list of available sounds.
    """
    app = get_app_context(ctx)
    soundboard = app.soundboard

    if not soundboard.sounds:
        app.console.print("[red]✗[/red] No sounds found in sounds directory.")
        app.console.print(f"[dim]Add audio files to: {soundboard.sounds_dir}[/dim]")
        sys.exit(1)

    if sound_name is None:
        soundboard.list_sounds()
        sound_name = str(click.prompt("Enter sound name to play", type=str))

    soundboard.play_sound(sound_name, blocking=True)


@click.command()
@click.pass_context
def stop(ctx: click.Context) -> None:
    """Stop any currently playing sound."""
    app = get_app_context(ctx)
    app.audio_manager.stop_audio()
    app.console.print("[green]⏹[/green] Stopped playback.")


@click.command()
@click.argument("level", type=click.FloatRange(0.0, 1.0), required=False)
@click.pass_context
def volume(ctx: click.Context, level: float | None) -> None:
    """Set or display the playback volume (0.0 to 1.0).

    Examples: muc volume 0.5 (set to 50%), muc volume (show current).
    """
    app = get_app_context(ctx)
    pm = app.profile_manager
    profile = pm.get_active_profile()

    if level is None:
        percentage = int(profile.volume * 100)
        app.console.print(f"[cyan]Current volume:[/cyan] {percentage}%")
    else:
        clamped = max(0.0, min(1.0, level))
        percentage = int(clamped * 100)
        profile.volume = clamped
        pm.save_profile(profile)
        app.console.print(f"[cyan]♪[/cyan] Volume set to {percentage}%")
        app.console.print("[green]✓[/green] Volume saved!")


@click.command()
@click.option("--sequential", is_flag=True, help="Play sounds in alphabetical order instead of random.")
@click.pass_context
def auto(ctx: click.Context, sequential: bool) -> None:
    """Play all sounds randomly, one after another.

    Each sound will play completely before the next one starts.
    Press Ctrl+C to stop playback.
    """
    app = get_app_context(ctx)
    soundboard = app.soundboard

    if not soundboard.sounds:
        app.console.print("[red]✗[/red] No sounds found.")
        app.console.print(f"[dim]Add audio files to: {soundboard.sounds_dir}[/dim]")
        sys.exit(1)

    with contextlib.suppress(KeyboardInterrupt):
        soundboard.play_all_sounds(shuffle=not sequential)


@click.command()
@click.option(
    "--quit-key",
    default="<ctrl>+<shift>+q",
    help="Hotkey to stop listening (default: <ctrl>+<shift>+q)",
)
@click.pass_context
def listen(ctx: click.Context, quit_key: str) -> None:
    """Start listening for hotkeys.

    Activates the soundboard to respond to hotkey presses.
    Uses both default (F1-F10) and custom hotkey bindings.
    Press Ctrl+Shift+Q (or --quit-key) or Ctrl+C to stop listening.
    """
    import sounddevice as sd

    from muc.status_display import StatusDisplay

    app = get_app_context(ctx)
    normalized_quit_key = app.hotkey_manager.normalize_hotkey(quit_key)
    if not normalized_quit_key:
        app.console.print(f"[red]✗[/red] Invalid quit hotkey format: {quit_key}")
        app.console.print("[dim]Use format like: <ctrl>+<shift>+q, f12, <alt>+x[/dim]")
        ctx.exit(1)
        return

    soundboard = app.soundboard
    audio_manager = app.audio_manager

    if not soundboard.sounds:
        app.console.print("[red]✗[/red] No sounds found.")
        app.console.print(f"[dim]Add audio files to: {soundboard.sounds_dir}[/dim]")
        sys.exit(1)

    soundboard.setup_hotkeys()
    soundboard.list_hotkeys()

    if audio_manager.cache_enabled:
        hotkey_paths = list(
            dict.fromkeys(soundboard.sounds[name] for name in soundboard.hotkeys.values() if name in soundboard.sounds),
        )
        if hotkey_paths:
            preloaded = audio_manager.preload_sounds(hotkey_paths)
            if preloaded:
                app.console.print(f"[dim]Preloaded {preloaded} hotkey sound(s) into cache.[/dim]")

    # Get device name for status display
    device_name = "Not configured"
    if audio_manager.output_device_id is not None:
        try:
            device: Any = sd.query_devices(audio_manager.output_device_id)
            device_name = str(device["name"])
        except (sd.PortAudioError, ValueError):
            pass

    # Create status display
    status = StatusDisplay(
        console=app.console,
        device_name=device_name,
        volume=audio_manager.volume,
        sound_count=len(soundboard.sounds),
        hotkey_count=len(soundboard.hotkeys),
        is_playing_fn=audio_manager.is_playing,
        quit_hint=f"{quit_key} or Ctrl+C",
    )

    soundboard.on_hotkey_play = status.update_playing
    soundboard.defer_metadata_writes = True

    app.console.print("\n[bold green]Soundboard Active![/bold green]")
    app.console.print(f"[dim]Press {quit_key} or Ctrl+C to stop listening.[/dim]\n")

    stop_event = threading.Event()
    soundboard.start_listening(extra_hotkeys={normalized_quit_key: stop_event.set})
    status.start()

    last_flush = time.monotonic()
    try:
        while not stop_event.wait(0.25):
            if time.monotonic() - last_flush >= 5.0:
                soundboard.metadata.flush()
                last_flush = time.monotonic()
    except KeyboardInterrupt:
        pass
    finally:
        soundboard.stop_listening()
        status.stop()
        soundboard.metadata.flush()
        soundboard.defer_metadata_writes = False
        soundboard.on_hotkey_play = None
        app.console.print("\n[yellow]Stopped listening.[/yellow]")


@click.command()
@click.pass_context
def interactive(ctx: click.Context) -> None:
    """Launch interactive menu mode.

    Provides a visual text-based menu for exploring and using the soundboard.
    Includes search, status display, and all soundboard features.
    """
    from muc.interactive_menu import InteractiveMenu

    app = get_app_context(ctx)
    soundboard = app.soundboard
    audio_manager = app.audio_manager

    if not soundboard.sounds:
        app.console.print("[red]✗[/red] No sounds found.")
        app.console.print(f"[dim]Add audio files to: {soundboard.sounds_dir}[/dim]")
        sys.exit(1)

    soundboard.setup_hotkeys()

    menu = InteractiveMenu(
        app.console,
        soundboard,
        audio_manager,
        metadata_manager=app.metadata_manager,
        profile_manager=app.profile_manager,
    )
    menu.run()


def register_commands(cli_group: click.Group) -> None:
    """Register playback and device commands on the root CLI group."""
    for cmd in (setup, devices, play, stop, volume, auto, listen, interactive):
        cli_group.add_command(cmd)

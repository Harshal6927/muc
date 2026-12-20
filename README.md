# MUC Soundboard

Play audio files through your microphone in games using hotkeys, an interactive Textual TUI, or a CLI. Built with Python for virtual audio routing (VB-Cable).

## Features

- **Virtual microphone routing** — Auto-detects VB-Cable and routes WAV, MP3, OGG, and FLAC files to your game mic.
- **Interactive Textual TUI (`muc`)** — Tabs for Sounds, Queue & Playlists, Hotkeys, Settings, and Tools.
- **Global hotkeys** — Default `F1`–`F10` bindings, custom key combos, `merged`/`default`/`custom` modes, and a live status display.
- **Push-to-Talk (PTT)** — Optionally holds and releases a configured keyboard key while audio plays.
- **Library organization** — Recursive subdirectory scanning, multi-directory override support, tags, favorites, fuzzy search, and per-sound volume (0–200%).
- **Queue & playlists** — Persistent playback queue and reusable saved playlists.
- **Profiles & transfer** — Per-game configuration profiles with JSON/ZIP export and import.
- **Audio tools** — Trim with fade in/out, peak/RMS normalization, and optional YouTube audio download (`yt-dlp` + `ffmpeg`).
- **Caching** — In-memory LRU audio cache and persistent mtime/size-keyed validation cache for fast startup and low-latency playback.

## Prerequisites

- **Python 3.11+** with `uv` or `pip`.
- **VB-Cable** (or another virtual audio device):
  1. Download and install from https://vb-audio.com/Cable/ (run installer as administrator).
  2. Restart your computer.
  3. Revert your default Windows speaker and microphone devices back to your real hardware.

Audio routing path:

```text
MUC → CABLE Input (output device in MUC) → CABLE Output (input device in your game)
```

## Installation

```bash
# Using uv
uv tool install muc
uv tool install "muc[yt-dlp]"  # optional: YouTube downloads

# Using pip
pip install muc
pip install "muc[yt-dlp]"
```

YouTube downloads also require `ffmpeg` on your `PATH`.

Place `.wav`, `.mp3`, `.ogg`, or `.flac` files in `sounds/` (subdirectories are scanned recursively).

## Quick Setup

1. In Windows Sound Settings, keep your real microphone as the default **Input** device.
2. In your game's voice settings, set **Input Device** to `CABLE Output (VB-Audio Virtual Cable)`.
3. Configure MUC's output device as `CABLE Input`:
   - **TUI**: Run `muc`, open **Settings → Devices & Volume**, and select `CABLE Input` (or click **Auto-Detect VB-Cable**).
   - **CLI**: Run `muc cli setup` and accept the detected virtual cable.

## Usage

### Interactive TUI (Default)

Launch the TUI by running:

```bash
muc
# or explicitly:
muc cli interactive
```

Global keybindings:

| Key | Action |
| --- | --- |
| `s` | Stop audio |
| `l` | Toggle hotkey listener |
| `p` | Toggle Push-to-Talk |
| `r` | Rescan sounds |
| `-` / `+` | Decrease / increase volume by 5% |
| `/` | Focus sound search |
| `Ctrl+C` | Quit |

### CLI Reference

All CLI subcommands live under `muc cli`:

```bash
# Setup & playback
muc cli setup
muc cli devices
muc cli play [name]
muc cli stop
muc cli volume [0.0-1.0]
muc cli auto [--sequential]
muc cli listen [--quit-key "<ctrl>+<shift>+q"]
muc cli interactive

# Library & metadata
muc cli sounds [--tag <tags>] [--favorites]
muc cli search [query]
muc cli info <name> [--preview]
muc cli validate
muc cli tag <sound> <tags...>
muc cli untag <sound> <tags...>
muc cli tags [--cleanup]
muc cli favorite <sound> [--on|--off]
muc cli favorites
muc cli sound-volume <sound> [0.0-2.0]

# Hotkeys (modes: merged, default, custom)
muc cli hotkeys
muc cli bind <hotkey> <sound>
muc cli unbind <hotkey|sound>
muc cli hotkeys-reset

# Push-to-Talk
muc cli ptt [status]
muc cli ptt key <key> [--enable]
muc cli ptt enable|disable|toggle|clear

# Queue & playlists
muc cli queue add <sounds...>
muc cli queue remove <sound>
muc cli queue show|play|skip|shuffle|clear
muc cli playlist list
muc cli playlist save <name>|show <name>|delete <name>
muc cli playlist load <name> [--append]|rename <old> <new>

# Profiles, export/import & sounds directories
muc cli profile list|show [name]
muc cli profile create <name> [--display <text>] [--description <text>] [--copy <profile>]
muc cli profile switch <name>|delete <name> [--force]|set-default <name>
muc cli config export <file> [--profile <name>] [--all] [--no-hotkeys]
muc cli config import <file> [--name <name>] [--overwrite] [--sounds-dir <dir>]
muc cli dirs list|add <path>|remove <path>|conflicts

# Audio tools
muc cli download <url> [--name <name>] [--start <t>] [--end <t>] [--format wav|mp3|ogg]
muc cli trim <sound> [--start <t>] [--end <t>] [--output <name>] [--fade-in <s>] [--fade-out <s>] [--preview]
muc cli normalize [<sound>|--all] [--target -3] [--mode peak|rms] [--in-place] [--analyze]

# Audio cache
muc cli cache stats|clear|enable|disable|size <mb>
muc cli cache preload [--hotkeys] [--favorites] [--all]

# Global flags
muc --debug ...
muc --version
muc --help
muc cli --help
```

## Configuration

All state is stored under `~/.muc/`:

```text
~/.muc/
├── config.json          # Active profile, default profile, config version
├── profiles/*.json      # Per-profile device, volume, dirs, hotkeys, PTT, cache
├── metadata.json        # Tags, favorites, per-sound volume, play counts
├── queue.json           # Persistent playback queue
├── playlists.json       # Saved playlists
├── scan_cache.json      # Cached audio validation results
└── logs/muc.log         # Rotating debug log
```

- **Hotkey modes** (set per profile): `merged` (default F1–F10 + custom overrides), `default` (F1–F10 only), or `custom` (custom bindings only).
- **Multiple directories**: When the same sound filename stem exists in multiple configured directories, the later directory takes precedence.

## Troubleshooting

- **No virtual audio cable detected**: Install VB-Cable, restart Windows, and rerun `muc cli setup`.
- **Teammates cannot hear audio / plays on speakers**: Confirm MUC outputs to `CABLE Input` and your game microphone is set to `CABLE Output` (`muc cli devices` to inspect IDs).
- **Global hotkeys do not trigger on Windows**: Run your terminal as administrator or check for conflicting hotkey apps.
- **YouTube download fails**: Install optional support with `uv tool install "muc[yt-dlp]"` (or `pip install "muc[yt-dlp]"`) and ensure `ffmpeg` is available in `PATH`.
- **Configuration not saving**: Verify your user has write permissions to `~/.muc/`.

## License

Licensed under the Apache-2.0 License. See [LICENSE](LICENSE) for details.

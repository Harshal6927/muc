"""Push-to-talk (PTT) keyboard key management for MUC Soundboard."""

from __future__ import annotations

import atexit
import threading
import weakref
from typing import Any

from muc.logging_config import get_logger

keyboard: Any = None

logger = get_logger(__name__)

PTT_SPECIAL_KEYS: frozenset[str] = frozenset(
    {
        "alt",
        "alt_l",
        "alt_r",
        "alt_gr",
        "backspace",
        "caps_lock",
        "cmd",
        "cmd_r",
        "ctrl",
        "ctrl_l",
        "ctrl_r",
        "delete",
        "down",
        "end",
        "enter",
        "esc",
        *(f"f{i}" for i in range(1, 25)),
        "home",
        "insert",
        "left",
        "menu",
        "num_lock",
        "page_down",
        "page_up",
        "pause",
        "print_screen",
        "right",
        "scroll_lock",
        "shift",
        "shift_r",
        "space",
        "tab",
        "up",
        "media_play_pause",
        "media_stop",
        "media_volume_mute",
        "media_volume_down",
        "media_volume_up",
        "media_previous",
        "media_next",
    },
)

PTT_KEY_ALIASES: dict[str, str] = {
    "capslock": "caps_lock",
    "caps": "caps_lock",
    "lalt": "alt_l",
    "left_alt": "alt_l",
    "alt_left": "alt_l",
    "ralt": "alt_r",
    "right_alt": "alt_r",
    "alt_right": "alt_r",
    "lctrl": "ctrl_l",
    "left_ctrl": "ctrl_l",
    "ctrl_left": "ctrl_l",
    "lcontrol": "ctrl_l",
    "rctrl": "ctrl_r",
    "right_ctrl": "ctrl_r",
    "ctrl_right": "ctrl_r",
    "rcontrol": "ctrl_r",
    "control": "ctrl",
    "lshift": "shift",
    "left_shift": "shift",
    "shift_left": "shift",
    "shift_l": "shift",
    "rshift": "shift_r",
    "right_shift": "shift_r",
    "shift_right": "shift_r",
    "lcmd": "cmd",
    "left_cmd": "cmd",
    "win": "cmd",
    "super": "cmd",
    "rcmd": "cmd_r",
    "right_cmd": "cmd_r",
    "escape": "esc",
    "return": "enter",
    "del": "delete",
    "ins": "insert",
    "pgup": "page_up",
    "pageup": "page_up",
    "pgdn": "page_down",
    "pagedown": "page_down",
    "backtick": "`",
    "tilde": "`",
    "grave": "`",
}


def normalize_ptt_key(key: str) -> str | None:
    """Normalize a push-to-talk keyboard key string.

    Examples:
        "V" -> "v"
        "caps_lock" -> "<caps_lock>"
        "capslock" -> "<caps_lock>"
        "lshift" -> "<shift>"
        "backtick" -> "`"
        "ctrl+v" -> None (multi-key combos are not supported)

    Args:
        key: Raw key string supplied by the user or config.

    Returns:
        Normalized key string (single lowercase char or '<canonical_name>'),
        or None if invalid.

    """
    normalized = key.strip().lower()
    if not normalized:
        return None

    # Allow single printable non-whitespace characters (including "+")
    if len(normalized) == 1:
        if normalized.isspace() or not normalized.isprintable():
            return None
        if normalized in ("<", ">"):
            return normalized
        return normalized

    # Reject multi-key combinations
    if "+" in normalized:
        return None

    # Validate angle-bracket wrapping if present
    if normalized.startswith("<") or normalized.endswith(">"):
        if not (normalized.startswith("<") and normalized.endswith(">")):
            return None
        token = normalized[1:-1]
        if not token:
            return None
    else:
        token = normalized

    if token in PTT_KEY_ALIASES:
        mapped = PTT_KEY_ALIASES[token]
        if len(mapped) == 1:
            return mapped
        return f"<{mapped}>"

    if token in PTT_SPECIAL_KEYS:
        return f"<{token}>"

    return None


def format_ptt_key(key: str | None) -> str:
    """Format a normalized PTT key for display.

    Args:
        key: Normalized key string or None.

    Returns:
        Human-readable key label (e.g. 'V', 'CAPS_LOCK', or 'Not set').

    """
    if key is None:
        return "Not set"
    if len(key) > 2 and key.startswith("<") and key.endswith(">"):
        return key[1:-1].upper()
    return key.upper()


def _release_on_exit(manager_ref: weakref.ReferenceType[PushToTalkManager]) -> None:
    """Release any held PTT key on interpreter exit."""
    manager = manager_ref()
    if manager is not None:
        manager.release()


class PushToTalkManager:
    """Manages pressing and releasing a keyboard Push-to-Talk key."""

    def __init__(self, key: str | None = None, enabled: bool = False) -> None:
        """Initialize PushToTalkManager.

        Args:
            key: Optional PTT key string (will be normalized).
            enabled: Whether PTT holding is enabled.

        """
        self._lock = threading.RLock()
        self._enabled = bool(enabled)
        self._key: str | None = None
        self._is_holding = False
        self._held_key: str | None = None
        self._controller: Any = None

        if key is not None:
            normalized = normalize_ptt_key(key)
            if normalized is None:
                logger.warning(f"Ignoring invalid push-to-talk key: {key!r}")
            else:
                self._key = normalized

        atexit.register(_release_on_exit, weakref.ref(self))

    @property
    def key(self) -> str | None:
        """Return the configured normalized PTT key, or None if unset."""
        with self._lock:
            return self._key

    @property
    def enabled(self) -> bool:
        """Return whether PTT is enabled."""
        with self._lock:
            return self._enabled

    @property
    def is_holding(self) -> bool:
        """Return whether a PTT key is currently held down."""
        with self._lock:
            return self._is_holding

    @property
    def should_hold(self) -> bool:
        """Return whether PTT is enabled and has a configured key."""
        with self._lock:
            return self._enabled and self._key is not None

    @staticmethod
    def _get_keyboard_module() -> Any:
        """Return the pynput keyboard module (or patched test double)."""
        kb = keyboard
        if kb is None:
            from pynput import keyboard as pynput_kb

            kb = pynput_kb
        return kb

    def _get_controller(self, kb: Any) -> Any:
        """Lazily create and cache the pynput keyboard Controller."""
        if self._controller is None:
            self._controller = kb.Controller()
        return self._controller

    @staticmethod
    def _resolve_key(kb: Any, normalized_key: str) -> Any:
        """Resolve a normalized key string to a pynput key object or char."""
        if len(normalized_key) > 2 and normalized_key.startswith("<") and normalized_key.endswith(">"):
            name = normalized_key[1:-1]
            return getattr(kb.Key, name, None)
        return normalized_key

    def set_key(self, key: str | None) -> str | None:
        """Set or clear the PTT key.

        Args:
            key: Raw key string, or None to clear.

        Returns:
            Normalized key string, or None if cleared.

        Raises:
            ValueError: If key is not None and cannot be normalized.

        """
        with self._lock:
            if key is None:
                if self._is_holding:
                    self.release()
                self._key = None
                return None

            normalized = normalize_ptt_key(key)
            if normalized is None:
                raise ValueError(f"Invalid push-to-talk key: {key!r}")

            if self._is_holding and self._held_key != normalized:
                self.release()
            self._key = normalized
            return normalized

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable PTT holding.

        Disabling immediately releases any currently held key.

        Args:
            enabled: Target enabled state.

        """
        with self._lock:
            self._enabled = bool(enabled)
            if not self._enabled and self._is_holding:
                self.release()

    def press(self) -> bool:
        """Press and hold the configured PTT key if enabled.

        Returns:
            True if the key is being held, False otherwise.

        """
        with self._lock:
            if not self.should_hold or self._key is None:
                return False

            if self._is_holding and self._held_key == self._key:
                return True

            if self._is_holding and self._held_key != self._key:
                self.release()

            target_key = self._key
            try:
                kb = self._get_keyboard_module()
                key_obj = self._resolve_key(kb, target_key)
                if key_obj is None:
                    logger.warning(f"Unsupported push-to-talk key for this platform: {target_key!r}")
                    return False
                controller = self._get_controller(kb)
                controller.press(key_obj)
            except (ImportError, OSError, RuntimeError) as e:
                logger.warning(f"Failed to press push-to-talk key {target_key!r}: {e}")
                return False

            self._is_holding = True
            self._held_key = target_key
            logger.debug(f"PTT pressed: {target_key}")
            return True

    def release(self) -> bool:
        """Release any currently held PTT key.

        Returns:
            True if a held key was released, False if none was held.

        """
        with self._lock:
            if not self._is_holding or self._held_key is None:
                return False

            held_key = self._held_key
            try:
                kb = self._get_keyboard_module()
                key_obj = self._resolve_key(kb, held_key)
                if key_obj is not None:
                    controller = self._get_controller(kb)
                    controller.release(key_obj)
            except (ImportError, OSError, RuntimeError) as e:
                logger.warning(f"Failed to release push-to-talk key {held_key!r}: {e}")
            finally:
                self._is_holding = False
                self._held_key = None

            logger.debug(f"PTT released: {held_key}")
            return True

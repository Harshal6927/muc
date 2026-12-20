"""Unit tests for the push_to_talk module."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from muc.push_to_talk import PushToTalkManager, format_ptt_key, normalize_ptt_key


class TestNormalizeAndFormatPttKey:
    """Tests for normalize_ptt_key and format_ptt_key helpers."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("v", "v"),
            ("V", "v"),
            (" k ", "k"),
            ("+", "+"),
            ("`", "`"),
            ("backtick", "`"),
            ("tilde", "`"),
            ("grave", "`"),
            ("space", "<space>"),
            ("<space>", "<space>"),
            ("CAPS_LOCK", "<caps_lock>"),
            ("capslock", "<caps_lock>"),
            ("caps", "<caps_lock>"),
            ("lalt", "<alt_l>"),
            ("left_alt", "<alt_l>"),
            ("ralt", "<alt_r>"),
            ("lctrl", "<ctrl_l>"),
            ("rctrl", "<ctrl_r>"),
            ("lshift", "<shift>"),
            ("shift_l", "<shift>"),
            ("rshift", "<shift_r>"),
            ("lcmd", "<cmd>"),
            ("win", "<cmd>"),
            ("f1", "<f1>"),
            ("<f13>", "<f13>"),
            ("escape", "<esc>"),
            ("return", "<enter>"),
            ("pgup", "<page_up>"),
            ("pgdn", "<page_down>"),
        ],
    )
    def test_normalize_valid_keys(self, raw: str, expected: str) -> None:
        """Should normalize valid single keys and aliases."""
        assert normalize_ptt_key(raw) == expected

    @pytest.mark.parametrize(
        "raw",
        [
            "",
            "   ",
            "ctrl+v",
            "<ctrl>+v",
            "<space",
            "space>",
            "<>",
            "unknown_key",
            "mouse4",
        ],
    )
    def test_normalize_invalid_keys(self, raw: str) -> None:
        """Should reject empty, multi-key, malformed, or unknown keys."""
        assert normalize_ptt_key(raw) is None

    @pytest.mark.parametrize(
        ("key", "expected"),
        [
            (None, "Not set"),
            ("v", "V"),
            ("<caps_lock>", "CAPS_LOCK"),
            ("<alt_l>", "ALT_L"),
            ("`", "`"),
        ],
    )
    def test_format_ptt_key(self, key: str | None, expected: str) -> None:
        """Should format normalized keys for display."""
        assert format_ptt_key(key) == expected


class TestPushToTalkManager:
    """Tests for PushToTalkManager press/release lifecycle and safety."""

    def test_init_ignores_invalid_key(self) -> None:
        """Should leave key as None when initialized with an invalid key."""
        manager = PushToTalkManager(key="ctrl+v", enabled=True)
        assert manager.key is None
        assert manager.enabled is True
        assert manager.should_hold is False

    def test_press_noop_when_disabled_or_unset(self) -> None:
        """Should not press any key when disabled or key is unset."""
        mock_kb = MagicMock()
        with patch("muc.push_to_talk.keyboard", mock_kb):
            disabled_mgr = PushToTalkManager(key="v", enabled=False)
            assert disabled_mgr.press() is False
            assert disabled_mgr.is_holding is False

            unset_mgr = PushToTalkManager(key=None, enabled=True)
            assert unset_mgr.press() is False
            assert unset_mgr.is_holding is False

            mock_kb.Controller.assert_not_called()

    def test_press_and_release_single_char_key(self) -> None:
        """Should press and release a single-character key idempotently."""
        mock_kb = MagicMock()
        controller = MagicMock()
        mock_kb.Controller.return_value = controller

        with patch("muc.push_to_talk.keyboard", mock_kb):
            manager = PushToTalkManager(key="V", enabled=True)
            assert manager.press() is True
            assert manager.is_holding is True
            # Second press while already holding is idempotent
            assert manager.press() is True
            controller.press.assert_called_once_with("v")

            assert manager.release() is True
            assert manager.is_holding is False
            controller.release.assert_called_once_with("v")

            # Releasing again is a no-op
            assert manager.release() is False
            controller.release.assert_called_once()

    def test_press_and_release_special_key(self) -> None:
        """Should resolve special keys via kb.Key.<name>."""
        mock_kb = MagicMock()
        controller = MagicMock()
        mock_kb.Controller.return_value = controller
        mock_kb.Key.caps_lock = object()

        with patch("muc.push_to_talk.keyboard", mock_kb):
            manager = PushToTalkManager(key="capslock", enabled=True)
            assert manager.key == "<caps_lock>"
            assert manager.press() is True
            controller.press.assert_called_once_with(mock_kb.Key.caps_lock)

            assert manager.release() is True
            controller.release.assert_called_once_with(mock_kb.Key.caps_lock)

    def test_disable_releases_held_key(self) -> None:
        """Should release the held key immediately when disabled."""
        mock_kb = MagicMock()
        controller = MagicMock()
        mock_kb.Controller.return_value = controller

        with patch("muc.push_to_talk.keyboard", mock_kb):
            manager = PushToTalkManager(key="v", enabled=True)
            assert manager.press() is True
            manager.set_enabled(False)
            assert manager.is_holding is False
            controller.release.assert_called_once_with("v")

    def test_set_key_while_holding_releases_old_key(self) -> None:
        """Should release the previously held key when changing or clearing key."""
        mock_kb = MagicMock()
        controller = MagicMock()
        mock_kb.Controller.return_value = controller

        with patch("muc.push_to_talk.keyboard", mock_kb):
            manager = PushToTalkManager(key="v", enabled=True)
            assert manager.press() is True

            assert manager.set_key("k") == "k"
            assert manager.is_holding is False
            controller.release.assert_called_once_with("v")

            assert manager.press() is True
            assert manager.set_key(None) is None
            assert manager.is_holding is False
            assert controller.release.call_count == 2
            controller.release.assert_called_with("k")

    def test_set_key_invalid_raises_value_error(self) -> None:
        """Should raise ValueError for invalid keys."""
        manager = PushToTalkManager()
        with pytest.raises(ValueError, match="Invalid push-to-talk key"):
            manager.set_key("ctrl+v")

    def test_press_and_release_handle_controller_errors(self) -> None:
        """Should catch OSError/RuntimeError without crashing or getting stuck holding."""
        mock_kb = MagicMock()
        controller = MagicMock()
        controller.press.side_effect = OSError("no display")
        mock_kb.Controller.return_value = controller

        with patch("muc.push_to_talk.keyboard", mock_kb):
            manager = PushToTalkManager(key="v", enabled=True)
            assert manager.press() is False
            assert manager.is_holding is False

        controller2 = MagicMock()
        controller2.release.side_effect = RuntimeError("release failed")
        mock_kb.Controller.return_value = controller2
        with patch("muc.push_to_talk.keyboard", mock_kb):
            manager2 = PushToTalkManager(key="v", enabled=True)
            assert manager2.press() is True
            assert manager2.release() is True
            assert manager2.is_holding is False

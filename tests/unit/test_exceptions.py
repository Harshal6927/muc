"""Unit tests for custom exceptions module."""

import pytest

from muc.exceptions import (
    AudioDeviceError,
    AudioFileCorruptedError,
    AudioFileError,
    AudioFileNotFoundError,
    AudioFileUnsupportedError,
    ConfigCorruptedError,
    ConfigInvalidFieldError,
    ConfigNotFoundError,
    ConfigurationError,
    DeviceDisconnectedError,
    DeviceNoOutputError,
    DeviceNotFoundError,
    ErrorCode,
    HotkeyConflictError,
    HotkeyError,
    HotkeyInvalidError,
    MUCError,
)


class TestErrorCode:
    """Tests for ErrorCode enum."""

    def test_error_codes_are_unique(self) -> None:
        """All error codes should be unique."""
        codes = [e.value for e in ErrorCode]
        assert len(codes) == len(set(codes))

    @pytest.mark.parametrize(
        ("code", "expected"),
        [
            (ErrorCode.CONFIG_NOT_FOUND, 100),
            (ErrorCode.CONFIG_CORRUPTED, 101),
            (ErrorCode.CONFIG_INVALID_FIELD, 102),
            (ErrorCode.CONFIG_PERMISSION_DENIED, 103),
            (ErrorCode.DEVICE_NOT_FOUND, 200),
            (ErrorCode.DEVICE_NO_OUTPUT, 201),
            (ErrorCode.DEVICE_DISCONNECTED, 202),
            (ErrorCode.FILE_NOT_FOUND, 300),
            (ErrorCode.FILE_CORRUPTED, 301),
            (ErrorCode.FILE_UNSUPPORTED_FORMAT, 302),
            (ErrorCode.HOTKEY_INVALID, 400),
            (ErrorCode.HOTKEY_ALREADY_BOUND, 401),
        ],
    )
    def test_error_code_values(self, code: ErrorCode, expected: int) -> None:
        """Error codes should match their expected numeric ranges."""
        assert code == expected


class TestMUCError:
    """Tests for base MUCError class."""

    def test_defaults_and_custom_fields(self) -> None:
        """MUCError should provide defaults and accept custom message, suggestion, and details."""
        default_error = MUCError()
        assert default_error.message == "An unexpected error occurred"
        assert default_error.suggestion == "Please try again or report this issue"
        assert default_error.details == {}
        assert isinstance(default_error, Exception)

        details = {"key": "value", "number": 42}
        custom_error = MUCError(
            message="Custom error message",
            suggestion="Try this instead",
            details=details,
        )
        assert custom_error.message == "Custom error message"
        assert custom_error.suggestion == "Try this instead"
        assert custom_error.details == details

    def test_formatting_and_raising(self) -> None:
        """MUCError should format user/string output and be raisable."""
        error = MUCError(message="Something went wrong", suggestion="Do this instead")
        assert "[E999]" in str(error)
        assert "Something went wrong" in str(error)

        formatted = error.format_for_user()
        assert "Something went wrong" in formatted
        assert "Do this instead" in formatted
        assert "💡 Suggestion:" in formatted

        with pytest.raises(MUCError) as exc_info:
            raise MUCError(message="Test")
        assert exc_info.value.message == "Test"


class TestExceptionSubclasses:
    """Tests for MUCError subclasses, inheritance, defaults, and custom details."""

    @pytest.mark.parametrize(
        ("exc_cls", "base_cls", "code", "keyword", "suggestion_keyword"),
        [
            (ConfigNotFoundError, ConfigurationError, ErrorCode.CONFIG_NOT_FOUND, "not found", "setup"),
            (ConfigCorruptedError, ConfigurationError, ErrorCode.CONFIG_CORRUPTED, "corrupted", None),
            (ConfigInvalidFieldError, ConfigurationError, ErrorCode.CONFIG_INVALID_FIELD, "invalid", None),
            (DeviceNotFoundError, AudioDeviceError, ErrorCode.DEVICE_NOT_FOUND, "not found", "devices"),
            (DeviceNoOutputError, AudioDeviceError, ErrorCode.DEVICE_NO_OUTPUT, "output", None),
            (DeviceDisconnectedError, AudioDeviceError, ErrorCode.DEVICE_DISCONNECTED, "disconnected", None),
            (AudioFileNotFoundError, AudioFileError, ErrorCode.FILE_NOT_FOUND, "not found", None),
            (AudioFileCorruptedError, AudioFileError, ErrorCode.FILE_CORRUPTED, "corrupted", None),
            (AudioFileUnsupportedError, AudioFileError, ErrorCode.FILE_UNSUPPORTED_FORMAT, "unsupported", None),
            (HotkeyInvalidError, HotkeyError, ErrorCode.HOTKEY_INVALID, "invalid", None),
            (HotkeyConflictError, HotkeyError, ErrorCode.HOTKEY_ALREADY_BOUND, "assigned", None),
        ],
    )
    def test_subclass_defaults_and_custom_messages(
        self,
        exc_cls: type[MUCError],
        base_cls: type[MUCError],
        code: ErrorCode,
        keyword: str,
        suggestion_keyword: str | None,
    ) -> None:
        """Subclasses should inherit properly, set defaults, and preserve custom fields."""
        error = exc_cls()
        assert isinstance(error, base_cls)
        assert isinstance(error, MUCError)
        assert isinstance(error, Exception)
        assert error.code == code
        assert keyword in error.message.lower()
        if suggestion_keyword is not None:
            assert suggestion_keyword in error.suggestion.lower()

        custom = exc_cls(
            message="Custom failure for test.mp3",
            suggestion="Run muc devices",
            details={"device_id": 5, "path": "/sounds/test.mp3"},
        )
        assert custom.message == "Custom failure for test.mp3"
        assert "muc devices" in custom.suggestion
        assert custom.details == {"device_id": 5, "path": "/sounds/test.mp3"}

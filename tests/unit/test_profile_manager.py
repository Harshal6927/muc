"""Tests for profile manager module."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from muc.profile_manager import Profile, ProfileManager
from tests.helpers import write_json


@pytest.fixture
def temp_base_dir(tmp_path: Path) -> Path:
    """Provide a temporary base directory for ProfileManager tests."""
    return tmp_path


def _set_custom_default(manager: ProfileManager, name: str = "custom_default") -> None:
    """Create a profile and configure it as the manager's default."""
    manager.create_profile(name)
    manager.set_default_profile(name)


class TestProfile:
    """Test the Profile dataclass."""

    def test_profile_creation_and_display_name(self) -> None:
        """Test basic profile creation, UTC-aware timestamps, and display_name generation."""
        profile = Profile(name="test")
        assert profile.name == "test"
        assert profile.display_name == "Test"
        assert not profile.description
        assert isinstance(profile.created_at, datetime)
        assert isinstance(profile.updated_at, datetime)
        assert profile.created_at.tzinfo == UTC
        assert profile.updated_at.tzinfo == UTC

        custom = Profile(name="my_profile", display_name="My Custom Profile")
        assert custom.name == "my_profile"
        assert custom.display_name == "My Custom Profile"

        auto = Profile(name="csgo_competitive")
        assert auto.display_name == "Csgo Competitive"

    def test_profile_settings_properties_and_setters(self) -> None:
        """Test profile settings properties and setters."""
        profile = Profile(
            name="test",
            settings={
                "output_device_id": 5,
                "volume": 0.8,
                "sounds_dir": "/path/to/sounds",
                "hotkeys": {"<f1>": "sound1"},
                "hotkey_mode": "custom",
            },
        )
        assert profile.output_device_id == 5
        assert profile.volume == 0.8
        assert profile.sounds_dir == "/path/to/sounds"
        assert profile.hotkeys == {"<f1>": "sound1"}
        assert profile.hotkey_mode == "custom"

        profile.output_device_id = 10
        profile.volume = 0.5
        profile.sounds_dir = "/new/path"
        profile.hotkeys = {"<f2>": "sound2"}
        profile.hotkey_mode = "merged"

        assert profile.output_device_id == 10
        assert profile.volume == 0.5
        assert profile.sounds_dir == "/new/path"
        assert profile.hotkeys == {"<f2>": "sound2"}
        assert profile.hotkey_mode == "merged"

    def test_profile_sounds_dirs_and_paths(self) -> None:
        """Test sounds_dirs fallback and get_sounds_paths resolution order."""
        multi = Profile(name="multi", settings={"sounds_dirs": ["/path/one", "/path/two"]})
        assert multi.sounds_dirs == ["/path/one", "/path/two"]
        assert multi.get_sounds_paths() == [Path("/path/one"), Path("/path/two")]

        single = Profile(name="single", settings={"sounds_dir": "/path/single"})
        assert single.sounds_dirs == ["/path/single"]
        assert single.get_sounds_paths() == [Path("/path/single")]

        empty = Profile(name="empty")
        assert empty.get_sounds_paths() == [Path.cwd() / "sounds"]

    def test_profile_serialization_round_trip(self) -> None:
        """Test profile serialization to dict and deserialization from dict."""
        profile = Profile(
            name="test",
            display_name="Test Profile",
            description="A test profile",
            settings={"volume": 0.7},
        )
        data = profile.to_dict()
        assert data["name"] == "test"
        assert data["display_name"] == "Test Profile"
        assert data["description"] == "A test profile"
        assert data["settings"]["volume"] == 0.7
        assert "created_at" in data
        assert "updated_at" in data

        restored = Profile.from_dict(
            {
                "name": "test",
                "display_name": "Test Profile",
                "description": "A test",
                "created_at": "2025-01-01T12:00:00",
                "updated_at": "2025-01-02T12:00:00",
                "settings": {"volume": 0.6},
            },
        )
        assert restored.name == "test"
        assert restored.display_name == "Test Profile"
        assert restored.description == "A test"
        assert restored.volume == 0.6
        assert restored.created_at.tzinfo == UTC
        assert restored.updated_at.tzinfo == UTC

    def test_profile_extended_settings_properties(self) -> None:
        """Test new device and cache settings properties and defaults."""
        profile = Profile(name="test")
        assert profile.output_device_name is None
        assert profile.output_hostapi is None
        assert profile.cache_enabled is True
        assert profile.cache_size_mb == 100
        assert profile.preload_mode is None

        profile.output_device_name = "CABLE Input (VB-Audio Virtual Cable)"
        profile.output_hostapi = "Windows WASAPI"
        profile.cache_enabled = False
        profile.cache_size_mb = 256
        profile.preload_mode = "eager"

        assert profile.output_device_name == "CABLE Input (VB-Audio Virtual Cable)"
        assert profile.output_hostapi == "Windows WASAPI"
        assert profile.cache_enabled is False
        assert profile.cache_size_mb == 256
        assert profile.preload_mode == "eager"

    def test_profile_ptt_settings_properties(self) -> None:
        """Test Push-to-Talk settings defaults, setters, and serialization round-trip."""
        profile = Profile(name="test")
        assert profile.ptt_enabled is False
        assert profile.ptt_key is None

        profile.ptt_key = "v"
        profile.ptt_enabled = True
        assert profile.ptt_key == "v"
        assert profile.ptt_enabled is True

        restored = Profile.from_dict(profile.to_dict())
        assert restored.ptt_key == "v"
        assert restored.ptt_enabled is True


class TestProfileManager:
    """Test the ProfileManager class."""

    @pytest.fixture
    def manager(self, temp_base_dir: Path) -> ProfileManager:
        """Create a ProfileManager with a temp directory.

        Returns:
            ProfileManager: Manager instance using temp directory.

        """
        return ProfileManager(base_dir=temp_base_dir)

    def test_initialization_creates_directories_and_default_profile(self, temp_base_dir: Path) -> None:
        """Test that initialization creates profiles directory and default profile."""
        manager = ProfileManager(base_dir=temp_base_dir)
        assert (temp_base_dir / "profiles").exists()
        assert "default" in manager.list_profiles()

    def test_list_profiles(self, manager: ProfileManager) -> None:
        """Test listing profiles."""
        manager.create_profile("profile1")
        manager.create_profile("profile2")

        profiles = manager.list_profiles()
        assert "default" in profiles
        assert "profile1" in profiles
        assert "profile2" in profiles

    @pytest.mark.parametrize(
        ("name", "expected_name"),
        [
            ("default", "default"),
            ("nonexistent", None),
        ],
    )
    def test_get_profile(self, manager: ProfileManager, name: str, expected_name: str | None) -> None:
        """Test getting an existing or non-existent profile by name."""
        profile = manager.get_profile(name)
        if expected_name is None:
            assert profile is None
        else:
            assert profile is not None
            assert profile.name == expected_name

    def test_get_active_profile(self, manager: ProfileManager) -> None:
        """Test getting the active profile."""
        profile = manager.get_active_profile()
        assert profile is not None
        assert profile.name == "default"

    def test_save_profile(self, manager: ProfileManager) -> None:
        """Test saving a profile."""
        profile = Profile(
            name="saved",
            display_name="Saved Profile",
            settings={"volume": 0.5},
        )
        manager.save_profile(profile)

        loaded = manager.get_profile("saved")
        assert loaded is not None
        assert loaded.display_name == "Saved Profile"
        assert loaded.volume == 0.5

    def test_create_profile(self, manager: ProfileManager) -> None:
        """Test creating a new profile."""
        profile = manager.create_profile(
            name="New Profile",
            display_name="My New Profile",
            description="Description",
        )
        assert profile.name == "new_profile"  # normalized
        assert profile.display_name == "My New Profile"
        assert profile.description == "Description"

    def test_create_profile_duplicate_raises(self, manager: ProfileManager) -> None:
        """Test that creating a duplicate profile raises ValueError."""
        manager.create_profile("unique")
        with pytest.raises(ValueError, match="already exists"):
            manager.create_profile("unique")

    def test_create_profile_copy_from(self, manager: ProfileManager) -> None:
        """Test creating a profile by copying from another."""
        source = manager.get_profile("default")
        assert source is not None
        source.volume = 0.7
        source.output_device_id = 5
        manager.save_profile(source)

        copy = manager.create_profile("copy", copy_from="default")
        assert copy.volume == 0.7
        assert copy.output_device_id == 5

    def test_create_profile_copy_from_deep_copies_nested_settings(self, manager: ProfileManager) -> None:
        """Test that mutating copied hotkeys or sounds_dirs does not affect source."""
        source = manager.get_profile("default")
        assert source is not None
        source.hotkeys = {"<f1>": "airhorn"}
        source.sounds_dirs = ["/sounds/a", "/sounds/b"]
        manager.save_profile(source)

        copied = manager.create_profile("copied", copy_from="default")
        copied.hotkeys["<f2>"] = "rimshot"
        copied.sounds_dirs.append("/sounds/c")

        reloaded_source = manager.get_profile("default")
        assert reloaded_source is not None
        assert source.hotkeys == {"<f1>": "airhorn"}
        assert source.sounds_dirs == ["/sounds/a", "/sounds/b"]
        assert reloaded_source.hotkeys == {"<f1>": "airhorn"}
        assert reloaded_source.sounds_dirs == ["/sounds/a", "/sounds/b"]

    def test_create_profile_copy_from_nonexistent(self, manager: ProfileManager) -> None:
        """Test that copying from nonexistent profile raises ValueError."""
        with pytest.raises(ValueError, match="not found"):
            manager.create_profile("copy", copy_from="nonexistent")

    def test_delete_profile(self, manager: ProfileManager) -> None:
        """Test deleting a profile."""
        manager.create_profile("to_delete")
        assert manager.delete_profile("to_delete")
        assert manager.get_profile("to_delete") is None

    def test_delete_profile_not_found(self, manager: ProfileManager) -> None:
        """Test deleting a non-existent profile returns False."""
        assert not manager.delete_profile("nonexistent")

    def test_delete_default_profile_raises(self, manager: ProfileManager) -> None:
        """Test that deleting the default profile raises ValueError."""
        with pytest.raises(ValueError, match="Cannot delete the default profile"):
            manager.delete_profile("default")

    def test_delete_active_profile_switches_to_default(self, manager: ProfileManager) -> None:
        """Test that deleting the active profile switches to default."""
        manager.create_profile("active_profile")
        manager.switch_profile("active_profile")
        assert manager.active_profile_name == "active_profile"

        manager.delete_profile("active_profile")
        assert manager.active_profile_name == "default"

    def test_delete_custom_default_profile_raises(self, manager: ProfileManager) -> None:
        """Test that deleting the configured default_profile_name raises ValueError."""
        _set_custom_default(manager)

        with pytest.raises(ValueError, match="Cannot delete the default profile"):
            manager.delete_profile("custom_default")

    def test_delete_active_profile_switches_to_custom_default(self, manager: ProfileManager) -> None:
        """Test deleting active profile switches active_profile_name to custom default_profile_name."""
        _set_custom_default(manager)
        manager.create_profile("temporary")
        manager.switch_profile("temporary")

        assert manager.delete_profile("temporary")
        assert manager.active_profile_name == "custom_default"

    def test_get_active_profile_falls_back_to_default_profile_name(self, manager: ProfileManager) -> None:
        """Test get_active_profile falls back to default_profile_name before 'default'."""
        _set_custom_default(manager)
        manager.active_profile_name = "missing_profile"

        active = manager.get_active_profile()
        assert active.name == "custom_default"

    @pytest.mark.parametrize(
        "unsafe_name",
        ["", "   ", "../evil", "..\\evil", "sub/dir", "sub\\dir", "bad\x00name", ".."],
    )
    def test_rejects_unsafe_profile_names(self, manager: ProfileManager, unsafe_name: str) -> None:
        """Test that path traversal and empty profile names are rejected."""
        with pytest.raises(ValueError):
            manager.get_profile(unsafe_name)
        with pytest.raises(ValueError):
            manager.save_profile(Profile(name=unsafe_name))
        with pytest.raises(ValueError):
            manager.create_profile(unsafe_name)
        with pytest.raises(ValueError):
            manager.delete_profile(unsafe_name)

    @pytest.mark.parametrize(
        ("target", "create_first", "expected_active"),
        [
            ("other", True, "other"),
            ("nonexistent", False, "default"),
        ],
    )
    def test_switch_profile(
        self,
        manager: ProfileManager,
        target: str,
        create_first: bool,
        expected_active: str,
    ) -> None:
        """Test switching to an existing or non-existent profile."""
        if create_first:
            manager.create_profile(target)
        profile = manager.switch_profile(target)

        if create_first:
            assert profile is not None
            assert profile.name == target
        else:
            assert profile is None
        assert manager.active_profile_name == expected_active

    @pytest.mark.parametrize(
        ("target", "create_first", "expected_result", "expected_default"),
        [
            ("new_default", True, True, "new_default"),
            ("nonexistent", False, False, "default"),
        ],
    )
    def test_set_default_profile(
        self,
        manager: ProfileManager,
        target: str,
        create_first: bool,
        expected_result: bool,
        expected_default: str,
    ) -> None:
        """Test setting an existing or non-existent profile as default."""
        if create_first:
            manager.create_profile(target)
        assert manager.set_default_profile(target) is expected_result
        assert manager.default_profile_name == expected_default


class TestLegacyConfigMigration:
    """Test legacy config migration."""

    def test_migrate_legacy_config(self, temp_base_dir: Path) -> None:
        """Test that legacy config is migrated to profile format."""
        config_file = write_json(
            temp_base_dir / "config.json",
            {
                "output_device_id": 3,
                "volume": 0.8,
                "sounds_dir": "/path/to/sounds",
                "hotkeys": {"<f1>": "sound1"},
                "hotkey_mode": "merged",
            },
        )

        manager = ProfileManager(base_dir=temp_base_dir)

        profile = manager.get_profile("default")
        assert profile is not None
        assert profile.output_device_id == 3
        assert profile.volume == 0.8
        assert profile.sounds_dir == "/path/to/sounds"
        assert profile.hotkeys == {"<f1>": "sound1"}

        backup_file = config_file.with_suffix(".json.legacy_backup")
        assert backup_file.exists()

    def test_already_migrated_config_not_remigrated(self, temp_base_dir: Path) -> None:
        """Test that already migrated config is not re-migrated."""
        write_json(
            temp_base_dir / "config.json",
            {
                "version": 2,
                "default_profile": "default",
                "active_profile": "custom",
                "global_settings": {},
            },
        )
        write_json(
            temp_base_dir / "profiles" / "default.json",
            {"name": "default", "settings": {"volume": 0.5}},
        )

        manager = ProfileManager(base_dir=temp_base_dir)

        assert manager.active_profile_name == "custom"
        profile = manager.get_profile("default")
        assert profile is not None
        assert profile.volume == 0.5

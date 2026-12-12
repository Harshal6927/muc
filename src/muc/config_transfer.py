# Copyright (c) 2025. All rights reserved.
"""Configuration export/import functionality for MUC Soundboard."""

import copy
import json
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from muc.logging_config import get_logger
from muc.profile_manager import Profile, ProfileManager, validate_profile_name

logger = get_logger(__name__)


class ConfigTransfer:
    """Handles configuration export and import."""

    EXPORT_VERSION = 1

    def __init__(self, profile_manager: ProfileManager | None = None) -> None:
        """Initialize ConfigTransfer.

        Args:
            profile_manager: ProfileManager instance (creates new if None)

        """
        self.profile_manager = profile_manager or ProfileManager()

    def export_profile(
        self,
        profile_name: str,
        output_path: Path,
        *,
        include_hotkeys: bool = True,
        portable_paths: bool = True,
    ) -> Path:
        """Export a single profile to a JSON file.

        Args:
            profile_name: Name of profile to export
            output_path: Output file path
            include_hotkeys: Whether to include hotkey bindings
            portable_paths: Convert absolute paths to relative/placeholder

        Returns:
            Path to the exported file

        Raises:
            ValueError: If profile not found

        """
        profile = self.profile_manager.get_profile(profile_name)
        if not profile:
            raise ValueError(f"Profile '{profile_name}' not found")

        export_data = {
            "_export_version": self.EXPORT_VERSION,
            "_exported_at": datetime.now(tz=UTC).isoformat(),
            "_source_platform": self._get_platform(),
            "profile": copy.deepcopy(profile.to_dict()),
        }

        # Optionally remove hotkeys
        if not include_hotkeys:
            export_data["profile"]["settings"].pop("hotkeys", None)

        # Convert paths to portable format
        if portable_paths:
            settings = export_data["profile"]["settings"]
            if settings.get("sounds_dir"):
                sounds_dir = Path(settings["sounds_dir"])
                if sounds_dir.exists():
                    settings["sounds_dir"] = f"$SOUNDS_DIR/{sounds_dir.name}"
                else:
                    settings["sounds_dir"] = "$SOUNDS_DIR"

            if "sounds_dirs" in settings:
                raw_dirs = settings["sounds_dirs"]
                portable_dirs: list[str] = []
                seen_labels: set[str] = set()
                for idx, dir_path in enumerate(raw_dirs):
                    path = Path(dir_path)
                    if idx == 0 and len(raw_dirs) == 1:
                        entry = f"$SOUNDS_DIR/{path.name}" if path.exists() and path.name else "$SOUNDS_DIR"
                    else:
                        label = path.name or f"dir_{idx}"
                        if label in seen_labels:
                            suffix = idx
                            candidate = f"{label}_{suffix}"
                            while candidate in seen_labels:
                                suffix += 1
                                candidate = f"{label}_{suffix}"
                            label = candidate
                        seen_labels.add(label)
                        entry = f"$SOUNDS_DIR/{label}"
                    portable_dirs.append(entry)
                settings["sounds_dirs"] = portable_dirs

        # Ensure output has .json extension
        if output_path.suffix != ".json":
            output_path = output_path.with_suffix(".json")

        with output_path.open("w", encoding="utf-8") as f:
            json.dump(export_data, f, indent=2)

        logger.info(f"Exported profile '{profile_name}' to {output_path}")
        return output_path

    def export_all(self, output_path: Path) -> Path:
        """Export all profiles to a ZIP archive.

        Args:
            output_path: Output archive path

        Returns:
            Path to the exported archive

        """
        if output_path.suffix != ".zip":
            output_path = output_path.with_suffix(".zip")

        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            # Export each profile
            for name in self.profile_manager.list_profiles():
                profile = self.profile_manager.get_profile(name)
                if profile:
                    profile_data = {
                        "_export_version": self.EXPORT_VERSION,
                        "profile": profile.to_dict(),
                    }
                    zf.writestr(
                        f"profiles/{name}.json",
                        json.dumps(profile_data, indent=2),
                    )

            # Export manifest with global config info
            manifest = {
                "_export_version": self.EXPORT_VERSION,
                "_exported_at": datetime.now(tz=UTC).isoformat(),
                "_source_platform": self._get_platform(),
                "active_profile": self.profile_manager.active_profile_name,
                "default_profile": self.profile_manager.default_profile_name,
                "profiles": self.profile_manager.list_profiles(),
            }
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))

        logger.info(f"Exported all profiles to {output_path}")
        return output_path

    def import_profile(
        self,
        input_path: Path,
        new_name: str | None = None,
        *,
        overwrite: bool = False,
        sounds_dir: Path | None = None,
    ) -> Profile:
        """Import a profile from a JSON file.

        Args:
            input_path: Path to the export file
            new_name: Optional new name for the profile
            overwrite: Whether to overwrite existing profile
            sounds_dir: Path to use for sounds directory

        Returns:
            The imported Profile

        Raises:
            ValueError: If export version incompatible or profile exists without overwrite

        """
        with input_path.open(encoding="utf-8") as f:
            data = json.load(f)

        # Validate export version
        version = data.get("_export_version", 0)
        if version > self.EXPORT_VERSION:
            raise ValueError(f"Export version {version} is newer than supported ({self.EXPORT_VERSION})")

        profile_data = data.get("profile", {})

        # Validate and apply profile name
        if new_name is not None:
            validate_profile_name(new_name)
            name = new_name.lower().replace(" ", "_")
            validate_profile_name(name)
        else:
            raw_name = profile_data.get("name", "imported")
            if not isinstance(raw_name, str):
                raise ValueError("Profile name must be a string")
            name = validate_profile_name(raw_name)

        profile_data["name"] = name

        # Resolve portable paths
        settings = profile_data.get("settings", {})
        default_sounds_dir = str(sounds_dir) if sounds_dir else str(Path.cwd() / "sounds")

        if "sounds_dir" in settings:
            sounds_path = settings["sounds_dir"]
            if sounds_path and sounds_path.startswith("$SOUNDS_DIR"):
                settings["sounds_dir"] = default_sounds_dir

        if "sounds_dirs" in settings:
            base_sounds_path = Path(default_sounds_dir)
            base_resolved = base_sounds_path.resolve()
            resolved_dirs: list[str] = []
            for dir_path in settings["sounds_dirs"]:
                if dir_path == "$SOUNDS_DIR":
                    resolved = default_sounds_dir
                elif dir_path.startswith("$SOUNDS_DIR/"):
                    rel = dir_path[len("$SOUNDS_DIR/") :]
                    if rel:
                        candidate = (base_sounds_path / rel).resolve()
                        if not candidate.is_relative_to(base_resolved):
                            raise ValueError(f"Unsafe portable path: {dir_path!r}")
                        resolved = str(base_sounds_path / rel)
                    else:
                        resolved = default_sounds_dir
                elif dir_path.startswith("$SOUNDS_DIR_"):
                    suffix = dir_path[len("$SOUNDS_DIR_") :].lstrip("/\\")
                    if suffix:
                        candidate = (base_sounds_path / suffix).resolve()
                        if not candidate.is_relative_to(base_resolved):
                            raise ValueError(f"Unsafe portable path: {dir_path!r}")
                        resolved = str(base_sounds_path / suffix)
                    else:
                        resolved = default_sounds_dir
                else:
                    resolved = dir_path

                if resolved not in resolved_dirs:
                    resolved_dirs.append(resolved)
            settings["sounds_dirs"] = resolved_dirs

        # Check for existing
        if self.profile_manager.get_profile(name) and not overwrite:
            raise ValueError(f"Profile '{name}' already exists. Use --overwrite to replace.")

        profile = Profile.from_dict(profile_data)
        self.profile_manager.save_profile(profile)

        logger.info(f"Imported profile: {profile.name}")
        return profile

    def import_all(
        self,
        archive_path: Path,
        *,
        overwrite: bool = False,
    ) -> list[str]:
        """Import all profiles from a ZIP archive.

        Args:
            archive_path: Path to the archive
            overwrite: Whether to overwrite existing profiles

        Returns:
            List of imported profile names

        """
        imported = []

        with zipfile.ZipFile(archive_path, "r") as zf:
            for name in zf.namelist():
                if name.startswith("profiles/") and name.endswith(".json"):
                    zip_parts = Path(name).parts
                    if ".." in zip_parts or len(zip_parts) != 2:
                        raise ValueError(f"Unsafe archive entry path: {name!r}")

                    content = zf.read(name).decode("utf-8")
                    data = json.loads(content)
                    profile_data = data.get("profile", {})

                    raw_name = profile_data.get("name")
                    if raw_name is None:
                        raw_name = Path(name).stem
                    if not isinstance(raw_name, str):
                        raise ValueError("Profile name must be a string")
                    profile_name = validate_profile_name(raw_name)
                    profile_data["name"] = profile_name

                    if self.profile_manager.get_profile(profile_name) and not overwrite:
                        logger.warning(f"Skipping existing profile: {profile_name}")
                        continue

                    profile = Profile.from_dict(profile_data)
                    self.profile_manager.save_profile(profile)
                    imported.append(profile_name)

        logger.info(f"Imported {len(imported)} profiles")
        return imported

    @staticmethod
    def _get_platform() -> str:
        """Get current platform identifier.

        Returns:
            Platform identifier string

        """
        return sys.platform

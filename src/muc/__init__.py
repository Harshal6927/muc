# Copyright (c) 2025. All rights reserved.
"""MUC Soundboard package."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("muc")
except PackageNotFoundError:
    __version__ = "0.0.0.dev0"

__all__ = ["__version__"]

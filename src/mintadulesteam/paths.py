"""Where the app keeps its own files (XDG dirs)."""

from __future__ import annotations

import os
from pathlib import Path


def _xdg(var: str, fallback: str) -> Path:
    v = os.environ.get(var)
    return Path(v) if v else Path.home() / fallback


def config_dir() -> Path:
    return _xdg("XDG_CONFIG_HOME", ".config") / "mintadulesteam"


def state_dir() -> Path:
    return _xdg("XDG_STATE_HOME", ".local/state") / "mintadulesteam"


def cache_dir() -> Path:
    return _xdg("XDG_CACHE_HOME", ".cache") / "mintadulesteam"


def ssh_key() -> Path:
    return Path.home() / ".ssh" / "mintadulesteam_ed25519"

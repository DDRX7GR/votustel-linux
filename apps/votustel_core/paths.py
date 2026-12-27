"""User-writable paths for VOTUSTEL state.

Everything is local to the user. Tests can redirect these paths with
XDG_CONFIG_HOME and XDG_STATE_HOME.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_SIMULATED_STATE = "connected"


def home_dir() -> Path:
    return Path(os.environ.get("HOME") or Path.home())


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else home_dir() / ".config"
    return root / "votustel"


def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME")
    root = Path(base) if base else home_dir() / ".local" / "state"
    return root / "votustel"


def reports_dir() -> Path:
    return state_dir() / "reports"


def state_file() -> Path:
    return config_dir() / "state.json"


def roaming_file() -> Path:
    """Local user config file for the simulated US Roaming state."""
    return config_dir() / "roaming.json"


def load_state() -> dict[str, Any]:
    path = state_file()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_saved_simulated_state(default: str = DEFAULT_SIMULATED_STATE) -> str:
    # Imported lazily to avoid a cycle between paths and simulated.
    from .simulated import normalize_state_key

    value = load_state().get("simulated_state")
    key = normalize_state_key(value) if isinstance(value, str) else None
    return key or default


def save_simulated_state(key: str) -> dict[str, Any]:
    from .simulated import normalize_state_key

    normalized = normalize_state_key(key)
    if normalized is None:
        raise ValueError(f"Unknown simulated network state: {key!r}")
    data = load_state()
    data["simulated_state"] = normalized
    data["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path = state_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return data

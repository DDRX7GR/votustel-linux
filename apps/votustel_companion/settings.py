"""Allow-listed desktop settings management.

Only named, user-level GNOME settings can be read or changed. No shell is
used. A sensitive change needs approval in the phone UI and on the desktop.
The service reports "applied" only after reading the value back.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Setting:
    key: str
    schema: str
    label: str
    kind: str
    default: Any
    sensitive: bool
    choices: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None

    def descriptor(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "type": self.kind,
            "sensitive": self.sensitive,
            "choices": list(self.choices),
            "min": self.minimum,
            "max": self.maximum,
        }


SETTINGS: tuple[Setting, ...] = (
    Setting("color-scheme", "org.gnome.desktop.interface", "Desktop colour scheme", "choice", "default", False, ("default", "prefer-dark", "prefer-light")),
    Setting("clock-show-seconds", "org.gnome.desktop.interface", "Show seconds in clock", "bool", False, False),
    Setting("enable-animations", "org.gnome.desktop.interface", "Window animations", "bool", True, False),
    Setting("text-scaling-factor", "org.gnome.desktop.interface", "Text size scale", "number", 1.0, False, minimum=0.8, maximum=2.0),
    Setting("show-banners", "org.gnome.desktop.notifications", "Desktop notification banners", "bool", True, True),
    Setting("lock-enabled", "org.gnome.desktop.screensaver", "Lock screen when idle", "bool", True, True),
    Setting("idle-delay", "org.gnome.desktop.session", "Idle delay before lock (seconds)", "uint", 300, True, minimum=60, maximum=3600),
)
BY_KEY = {s.key: s for s in SETTINGS}


class SettingsError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class GioBackend:
    """Real gsettings backend. Command arguments only; never a shell."""

    def get(self, schema: str, key: str) -> str:
        proc = subprocess.run(
            ["gsettings", "get", schema, key],
            check=False, capture_output=True, text=True, timeout=8,
        )
        if proc.returncode != 0:
            raise SettingsError("settings_unavailable", "The desktop settings store is not available.")
        return proc.stdout.strip()

    def set(self, schema: str, key: str, value: str) -> None:
        proc = subprocess.run(
            ["gsettings", "set", schema, key, value],
            check=False, capture_output=True, text=True, timeout=8,
        )
        if proc.returncode != 0:
            raise SettingsError("settings_write_failed", "The desktop rejected the setting change.")


def _gvariant(setting: Setting, value: Any) -> str:
    if setting.kind == "bool":
        return "true" if value else "false"
    if setting.kind in ("uint", "number"):
        return str(value) if setting.kind == "uint" else repr(float(value))
    return "'" + str(value).replace("'", "") + "'"


def _validate(setting: Setting, value: Any) -> Any:
    if setting.kind == "bool":
        if not isinstance(value, bool):
            raise SettingsError("invalid_value", "This setting must be true or false.")
        return value
    if setting.kind == "choice":
        if not isinstance(value, str) or value not in setting.choices:
            raise SettingsError("invalid_value", "Choose one of the listed values.")
        return value
    if setting.kind in ("uint", "number"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SettingsError("invalid_value", "This setting must be a number.")
        number = float(value)
        if setting.minimum is not None and number < setting.minimum:
            raise SettingsError("invalid_value", f"Use a value from {setting.minimum} to {setting.maximum}.")
        if setting.maximum is not None and number > setting.maximum:
            raise SettingsError("invalid_value", f"Use a value from {setting.minimum} to {setting.maximum}.")
        if setting.kind == "uint":
            if not number.is_integer():
                raise SettingsError("invalid_value", "This setting must be a whole number.")
            return int(number)
        return round(number, 2)
    raise SettingsError("invalid_value", "Unsupported setting type.")


def _parse_output(setting: Setting, output: str) -> Any:
    if setting.kind == "bool":
        return output.lower() == "true"
    if setting.kind == "choice":
        return output.strip().strip("'\"")
    try:
        number = float(output.strip())
    except ValueError:
        return None
    return int(number) if setting.kind == "uint" else number


def _equal(setting: Setting, a: Any, b: Any) -> bool:
    if setting.kind in ("uint", "number"):
        try:
            return abs(float(a) - float(b)) < 0.005
        except (TypeError, ValueError):
            return False
    return a == b


def read_settings(backend: Any) -> list[dict[str, Any]]:
    result = []
    for setting in SETTINGS:
        try:
            value = _parse_output(setting, backend.get(setting.schema, setting.key))
            available = value is not None
        except SettingsError:
            value, available = None, False
        result.append({**setting.descriptor(), "value": value, "available": available})
    return result


def validate_setting(key: str, value: Any) -> Any:
    setting = BY_KEY.get(key)
    if setting is None:
        raise SettingsError("setting_not_supported", "That desktop setting is not supported by VOTUSTEL.")
    return _validate(setting, value)


def apply_setting(backend: Any, key: str, value: Any) -> dict[str, Any]:
    setting = BY_KEY.get(key)
    if setting is None:
        raise SettingsError("setting_not_supported", "That desktop setting is not supported by VOTUSTEL.")
    clean = _validate(setting, value)
    before_raw = backend.get(setting.schema, setting.key)
    before = _parse_output(setting, before_raw)
    target = _gvariant(setting, clean)
    if not _equal(setting, before, clean):
        backend.set(setting.schema, setting.key, target)
    after_raw = backend.get(setting.schema, setting.key)
    after = _parse_output(setting, after_raw)
    applied = _equal(setting, after, clean)
    return {
        "key": key,
        "requested": clean,
        "previous": before,
        "current": after,
        "applied": applied,
        "sensitive": setting.sensitive,
    }

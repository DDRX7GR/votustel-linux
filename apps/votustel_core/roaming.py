"""Simulated US Roaming Mode for VOTUSTEL apps.

This module is parody state only. It reads and writes a small JSON file in the
user's config directory (``~/.config/votustel/roaming.json``). It never touches
the real network, real carrier settings, system permissions, login, the screen
lock or any system service. Every value it produces is labelled "(Simulated)".
"""

from __future__ import annotations

import json
import math
import os
import random
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .paths import roaming_file

SIMULATED_LABEL = "(Simulated)"
CARRIER_DEFAULT = "VOTUSTEL (No Signal)"
CARRIER_ROAMING = "AT&TT (US Roaming)"
CARRIER_CHOICES: tuple[str, ...] = (CARRIER_DEFAULT, CARRIER_ROAMING)
COOLDOWN_HOURS = 24

ROAMING_NOTICE = (
    "(Simulated) US Roaming is parody state inside VOTUSTEL apps only. "
    "It does not use the real network, change permissions, lock the screen, "
    "block login or affect the desktop."
)

TARIFF_DIALOG_TITLE = "US Roaming tariff (Simulated)"
TARIFF_HEADER = "US Roaming: America's Terrible & Trusted Telco (AT&TT)"
TARIFF_BODY = (
    "Signal: 1 Bar (5G E-ish) | Roaming Tariff: 400% Extra Data Tax. "
    "Accept tariffs to continue roaming?"
)
ACCEPT_LABEL = "Accept Tariffs"
DECLINE_LABEL = "Decline Tariffs"
ACCEPTED_MESSAGE = (
    "Tariffs accepted (Simulated). Simulated carrier: "
    f"{CARRIER_ROAMING}. Surprise Roaming Fee alerts are enabled."
)
DECLINED_MESSAGE = (
    "Deported from US Roaming — Returning to VOTUSTEL (No Signal) for 24 hours"
)
RESET_MESSAGE = (
    "US Roaming reset (Simulated). Simulated carrier: "
    f"{CARRIER_DEFAULT}. Cooldown cleared."
)
LEFT_MESSAGE = (
    f"US Roaming turned off (Simulated). Simulated carrier: {CARRIER_DEFAULT}."
)

FEE_ALERT_TITLE = "Surprise Roaming Fee (Simulated)"
FEE_ALERT_MESSAGES: tuple[str, ...] = (
    "Surprise! A simulated 400% Extra Data Tax has been added to your imaginary bill. No real charge was made.",
    "Roaming fee notice (Simulated): your pretend data cost extra because the buoy looked expensive. No real charge was made.",
    "Another simulated Surprise Roaming Fee has arrived, along with a complimentary paper clip. No real charge was made.",
    "Your fictional roaming usage has triggered a made-up fee of 400%. This alert is harmless parody. No real charge was made.",
)
FEE_ALERT_NOTICE = (
    "(Simulated) Harmless parody alert. No real charge, no real service and no system change."
)
FEE_ALERT_MIN_DELAY_SECONDS = 15
FEE_ALERT_MAX_DELAY_SECONDS = 45
FEE_ALERT_CHANCE = 0.6


class RoamingCooldownError(RuntimeError):
    """Raised when US Roaming tariffs are accepted or declined during the simulated cooldown."""


@dataclass(frozen=True)
class RoamingState:
    carrier: str = CARRIER_DEFAULT
    us_roaming_active: bool = False
    cooldown_until: str | None = None
    cooldown_active: bool = False
    cooldown_remaining_seconds: int = 0
    config_path: str = ""
    simulated: bool = True
    notice: str = ROAMING_NOTICE

    @property
    def label(self) -> str:
        return f"{self.carrier} (Simulated)"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["label"] = self.label
        return data


@dataclass(frozen=True)
class RoamingRequest:
    allowed: bool
    state: RoamingState
    message: str
    dialog_title: str = TARIFF_DIALOG_TITLE
    header: str = TARIFF_HEADER
    body: str = TARIFF_BODY
    accept_label: str = ACCEPT_LABEL
    decline_label: str = DECLINE_LABEL
    simulated: bool = True
    notice: str = ROAMING_NOTICE
    show_tariff_dialog: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    def dialog_dict(self) -> dict | None:
        if not self.show_tariff_dialog:
            return None
        return {
            "title": self.dialog_title,
            "header": self.header,
            "body": self.body,
            "buttons": [self.accept_label, self.decline_label],
            "simulated": True,
            "notice": self.notice,
        }


@dataclass(frozen=True)
class SurpriseRoamingFee:
    title: str
    message: str
    simulated: bool = True
    dismissible: bool = True
    notice: str = FEE_ALERT_NOTICE

    def to_dict(self) -> dict:
        return asdict(self)


def _now(now: datetime | None = None) -> datetime:
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse_iso(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _target_path(path: str | Path | None) -> Path:
    return Path(path) if path is not None else roaming_file()


def _read_raw(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _state_from_raw(raw: dict, now: datetime, path: Path) -> RoamingState:
    carrier = raw.get("carrier")
    if carrier not in CARRIER_CHOICES:
        carrier = CARRIER_DEFAULT
    active = carrier == CARRIER_ROAMING
    cooldown_dt = _parse_iso(raw.get("cooldown_until"))
    cooldown_until: str | None = None
    remaining = 0
    if cooldown_dt is not None:
        delta = (cooldown_dt - now).total_seconds()
        if delta > 0:
            remaining = max(1, int(math.ceil(delta)))
            cooldown_until = _iso(cooldown_dt)
    return RoamingState(
        carrier=carrier,
        us_roaming_active=active,
        cooldown_until=cooldown_until,
        cooldown_active=remaining > 0,
        cooldown_remaining_seconds=remaining,
        config_path=str(path),
    )


def _write(
    path: Path,
    *,
    carrier: str,
    us_roaming: bool,
    cooldown_until: str | None,
    now: datetime,
) -> None:
    payload = {
        "simulated": True,
        "carrier": carrier,
        "us_roaming": us_roaming,
        "cooldown_until": cooldown_until,
        "updated_at": _iso(now),
        "notice": ROAMING_NOTICE,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def format_cooldown(seconds: int) -> str:
    """Format a cooldown duration for display."""
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours} h {minutes} min"
    if minutes:
        return f"{minutes} min {secs} s"
    return f"{secs} s"


def cooldown_message(state: RoamingState) -> str:
    return (
        "US Roaming is on cooldown (Simulated): "
        f"{format_cooldown(state.cooldown_remaining_seconds)} remaining. "
        f"Returning to {CARRIER_DEFAULT}."
    )


def roaming_state(now: datetime | None = None, path: str | Path | None = None) -> RoamingState:
    """Return the current simulated roaming state. Off by default."""
    moment = _now(now)
    target = _target_path(path)
    return _state_from_raw(_read_raw(target), moment, target)


def request_us_roaming(
    now: datetime | None = None, path: str | Path | None = None
) -> RoamingRequest:
    """Try to open the simulated US Roaming tariff dialog.

    When the quoted 24-hour cooldown is active the request is refused and the
    state does not change. Otherwise the tariff dialog details are returned and
    nothing is stored until the caller accepts or declines.
    """
    moment = _now(now)
    target = _target_path(path)
    state = _state_from_raw(_read_raw(target), moment, target)
    if state.cooldown_active:
        # Blocked by the simulated cooldown: offer no tariff dialog, only the
        # cooldown refusal.
        return RoamingRequest(
            allowed=False,
            state=state,
            message=cooldown_message(state),
            show_tariff_dialog=False,
        )
    return RoamingRequest(
        allowed=True,
        state=state,
        message=(
            "US Roaming tariff dialog (Simulated). Accept the tariffs to roam "
            f"with {CARRIER_ROAMING}, or decline to return to {CARRIER_DEFAULT} "
            "for 24 hours."
        ),
    )


def accept_tariffs(
    now: datetime | None = None, path: str | Path | None = None
) -> RoamingState:
    """Switch the simulated carrier to AT&TT (US Roaming)."""
    moment = _now(now)
    target = _target_path(path)
    state = _state_from_raw(_read_raw(target), moment, target)
    if state.cooldown_active:
        raise RoamingCooldownError(cooldown_message(state))
    _write(target, carrier=CARRIER_ROAMING, us_roaming=True, cooldown_until=None, now=moment)
    return _state_from_raw(_read_raw(target), moment, target)


def decline_tariffs(
    now: datetime | None = None, path: str | Path | None = None
) -> RoamingState:
    """Decline US Roaming: VOTUSTEL (No Signal) for a quoted 24-hour cooldown."""
    moment = _now(now)
    target = _target_path(path)
    state = _state_from_raw(_read_raw(target), moment, target)
    if state.cooldown_active:
        raise RoamingCooldownError(cooldown_message(state))
    until = _iso(moment + timedelta(hours=COOLDOWN_HOURS))
    _write(target, carrier=CARRIER_DEFAULT, us_roaming=False, cooldown_until=until, now=moment)
    return _state_from_raw(_read_raw(target), moment, target)


def reset_roaming(
    now: datetime | None = None, path: str | Path | None = None
) -> RoamingState:
    """Clear the simulated cooldown and roaming state immediately (for testing)."""
    moment = _now(now)
    target = _target_path(path)
    _write(target, carrier=CARRIER_DEFAULT, us_roaming=False, cooldown_until=None, now=moment)
    return _state_from_raw(_read_raw(target), moment, target)


def leave_us_roaming(
    now: datetime | None = None, path: str | Path | None = None
) -> RoamingState:
    """Turn the simulated US Roaming toggle off without adding a cooldown."""
    return reset_roaming(now=now, path=path)


def fee_alerts_enabled(state: RoamingState) -> bool:
    return state.us_roaming_active


def fee_alert(rng: random.Random | None = None) -> SurpriseRoamingFee:
    """Return one harmless, dismissible simulated Surprise Roaming Fee alert."""
    generator = rng or random.Random()
    return SurpriseRoamingFee(
        title=FEE_ALERT_TITLE,
        message=generator.choice(FEE_ALERT_MESSAGES),
    )


def fee_alert_delay(
    rng: random.Random | None = None,
    *,
    min_seconds: int = FEE_ALERT_MIN_DELAY_SECONDS,
    max_seconds: int = FEE_ALERT_MAX_DELAY_SECONDS,
) -> int:
    """Return a random interval in seconds between simulated fee alerts."""
    if min_seconds < 1 or max_seconds < min_seconds:
        raise ValueError("fee alert delay range is invalid")
    generator = rng or random.Random()
    return generator.randint(min_seconds, max_seconds)


def maybe_fee_alert(
    state: RoamingState,
    rng: random.Random | None = None,
    *,
    chance: float = FEE_ALERT_CHANCE,
) -> SurpriseRoamingFee | None:
    """Occasionally return an alert while simulated US Roaming is on."""
    if not state.us_roaming_active:
        return None
    generator = rng or random.Random()
    if generator.random() >= chance:
        return None
    return fee_alert(generator)

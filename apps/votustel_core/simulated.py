"""Simulated VOTUSTEL network states used by the UI and CLI.

These states are parody content. Nothing in this module probes, changes, or
reports the real network connection. Every user-facing field says so.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from .identity import SIMULATED_NOTICE

STATE_KEYS: tuple[str, ...] = (
    "connected",
    "limited",
    "maintenance",
    "outage",
    "no_signal",
)

STATE_ALIASES: dict[str, str] = {
    "connected": "connected",
    "online": "connected",
    "ok": "connected",
    "limited": "limited",
    "limited_connectivity": "limited",
    "limited-connectivity": "limited",
    "maintenance": "maintenance",
    "maintenance_in_progress": "maintenance",
    "maintenance-in-progress": "maintenance",
    "outage": "outage",
    "unexpected_outage": "outage",
    "unexpected-outage": "outage",
    "no_signal": "no_signal",
    "no-signal": "no_signal",
    "nosignal": "no_signal",
}


@dataclass(frozen=True)
class SimulatedStatus:
    key: str
    label: str
    headline: str
    detail: str
    restoration: str
    reference: str
    severity: str
    simulated: bool = True
    notice: str = SIMULATED_NOTICE

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class _Definition:
    label: str
    headline: str
    detail: str
    restoration: str
    severity: str
    code: str


_DEFINITIONS: dict[str, _Definition] = {
    "connected": _Definition(
        label="Connected",
        headline="The simulated VOTUSTEL link is online.",
        detail=(
            "This is a fictional 'all good' state for the Network Status app. "
            "It says nothing about your real connection."
        ),
        restoration="Simulated ETA: not applicable",
        severity="ok",
        code="OK",
    ),
    "limited": _Definition(
        label="Limited connectivity",
        headline="Simulated congestion is affecting this fictional link.",
        detail=(
            "Streaming may pause for dramatic effect. The simulation blames "
            "'peak-hour demand' and a router that is doing its best."
        ),
        restoration="Simulated ETA: when the fictional peak-hour graph goes down",
        severity="warning",
        code="LIM",
    ),
    "maintenance": _Definition(
        label="Maintenance in progress",
        headline="Scheduled work is improving the fictional network.",
        detail=(
            "Fictional engineers are upgrading a fictional cabinet. Please "
            "admire the uptime chart while the simulation pretends to upgrade."
        ),
        restoration="Simulated window: 01:00-04:00 AEST (fictional schedule)",
        severity="info",
        code="MNT",
    ),
    "outage": _Definition(
        label="Unexpected outage",
        headline="A fictional cable has taken an unscheduled break.",
        detail=(
            "The simulated incident desk is investigating with clipboards. "
            "No real service is affected by this pretend outage."
        ),
        restoration="Simulated ETA: 2 to 4 fictional hours",
        severity="error",
        code="OUT",
    ),
    "no_signal": _Definition(
        label="No signal",
        headline="This simulated device has no fictional bars.",
        detail=(
            "The pretend signal meter is empty. In the simulation, try holding "
            "it closer to a window, or a different postcode."
        ),
        restoration="Simulated ETA: when the imaginary bars return",
        severity="error",
        code="NOS",
    ),
}


def normalize_state_key(value: str | None) -> str | None:
    """Return a canonical simulated-state key, or None if it is unknown."""
    if not isinstance(value, str):
        return None
    cleaned = value.strip().lower().replace(" ", "_")
    return STATE_ALIASES.get(cleaned)


def simulate_state(key: str, *, day: str | None = None) -> SimulatedStatus:
    """Build a deterministic simulated status for a key.

    The reference code is stable for a given key and UTC day so screenshots and
    reports look consistent without pretending to come from a real system.
    """
    normalized = normalize_state_key(key)
    if normalized is None:
        raise ValueError(f"Unknown simulated network state: {key!r}")
    definition = _DEFINITIONS[normalized]
    if day is None:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    digest = hashlib.sha256(f"{day}:{normalized}".encode("utf-8")).hexdigest()
    number = int(digest[:8], 16) % 9000 + 1000
    reference = f"SIM-VTS-{definition.code}-{number}"
    return SimulatedStatus(
        key=normalized,
        label=definition.label,
        headline=definition.headline,
        detail=definition.detail,
        restoration=definition.restoration,
        reference=reference,
        severity=definition.severity,
    )


def state_labels() -> list[str]:
    """Human labels in display order, for dropdowns."""
    return [_DEFINITIONS[key].label for key in STATE_KEYS]


def key_for_label(label: str) -> str | None:
    for key in STATE_KEYS:
        if _DEFINITIONS[key].label.lower() == label.strip().lower():
            return key
    return normalize_state_key(label)

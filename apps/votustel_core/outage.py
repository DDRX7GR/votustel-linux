"""Simulated outage board and local outage report writer."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from .identity import CODENAME, DISPLAY_VERSION, SIMULATED_NOTICE, VERSION
from .netstate import RealNetworkState
from .paths import reports_dir
from .simulated import SimulatedStatus

BOARD_NOTICE = (
    "SIMULATED OUTAGE BOARD - all incidents below are fictional parody content. "
    "They do not describe real outages."
)


@dataclass(frozen=True)
class FictionalIncident:
    reference: str
    region: str
    state: str
    title: str
    detail: str
    eta: str
    simulated: bool = True
    notice: str = SIMULATED_NOTICE

    def to_dict(self) -> dict:
        return asdict(self)


_INCIDENT_TEMPLATES: tuple[tuple[str, str, str, str], ...] = (
    (
        "outage",
        "South-West Sydney",
        "Fictional fibre has taken an unscheduled break near a pretend interchange.",
        "Simulated ETA: 2 to 4 fictional hours",
    ),
    (
        "maintenance",
        "Inner West",
        "Fictional engineers are upgrading a cabinet with a clipboard and a ladder.",
        "Simulated window: 01:00-04:00 AEST",
    ),
    (
        "limited",
        "Blue Mountains",
        "Imaginary congestion is buffering the fictional evening stream.",
        "Simulated ETA: when the pretend graph goes down",
    ),
    (
        "no_signal",
        "Regional NSW",
        "A simulated tower is on a fictional tea break. The imaginary bars are empty.",
        "Simulated ETA: when the fictional bars return",
    ),
    (
        "outage",
        "Wollongong",
        "A fictional sea breeze has confused a simulated microwave link.",
        "Simulated ETA: 45 fictional minutes",
    ),
)

_STATE_TITLES = {
    "outage": "Unexpected outage (simulated)",
    "maintenance": "Maintenance in progress (simulated)",
    "limited": "Limited connectivity (simulated)",
    "no_signal": "No signal (simulated)",
}


def outage_board(seed: int | None = None) -> list[FictionalIncident]:
    """Return a deterministic fictional outage board."""
    rng = random.Random(seed)
    incidents: list[FictionalIncident] = []
    for state, region, detail, eta in _INCIDENT_TEMPLATES:
        code = {"outage": "OUT", "maintenance": "MNT", "limited": "LIM", "no_signal": "NOS"}[state]
        incidents.append(
            FictionalIncident(
                reference=f"SIM-INC-{code}-{rng.randint(1000, 9999)}",
                region=region,
                state=state,
                title=_STATE_TITLES[state],
                detail=detail,
                eta=eta,
            )
        )
    return incidents


def board_lines(incidents: list[FictionalIncident]) -> list[str]:
    """Format the simulated outage board for terminal display."""
    lines: list[str] = []
    for incident in incidents:
        lines.append(f"  [{incident.reference}] {incident.title}")
        lines.append(f"      Region : {incident.region}")
        lines.append(f"      Detail : {incident.detail}")
        lines.append(f"      {incident.eta}")
        lines.append("")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _render_real_section(real: RealNetworkState) -> list[str]:
    lines = [
        "## Real connection observed on this computer",
        "",
        f"- Assessment: {real.summary_label}",
        f"- Checked at: {real.checked_at}",
        f"- Default interface: {real.default_interface or 'none detected'}",
        f"- Default gateway: {real.gateway or 'none detected'}",
        f"- NetworkManager state: {real.nm_state or 'not available'}",
        f"- NetworkManager connectivity: {real.nm_connectivity or 'not available'}",
    ]
    if real.wifi:
        wifi_bits = [f'SSID "{real.wifi.ssid}"']
        if real.wifi.signal_percent is not None and real.wifi.signal_dbm is not None:
            wifi_bits.append(
                f"signal {real.wifi.signal_percent}% ({real.wifi.signal_dbm} dBm)"
            )
        elif real.wifi.signal_percent is not None:
            wifi_bits.append(f"signal {real.wifi.signal_percent}%")
        elif real.wifi.signal_dbm is not None:
            wifi_bits.append(f"signal {real.wifi.signal_dbm} dBm")
        lines.append("- Wi-Fi: " + ", ".join(wifi_bits))
    else:
        lines.append("- Wi-Fi: no active Wi-Fi details available")
    lines.extend(["", "### Interfaces", ""])
    if real.interfaces:
        lines.append("| Interface | State | Wireless | IPv4 | MAC |")
        lines.append("| --- | --- | --- | --- | --- |")
        for iface in real.interfaces:
            lines.append(
                "| {name} | {state} | {wireless} | {ipv4} | {mac} |".format(
                    name=iface.name,
                    state=iface.operstate,
                    wireless="yes" if iface.is_wireless else "no",
                    ipv4=", ".join(iface.ipv4) or "-",
                    mac=iface.mac or "-",
                )
            )
    else:
        lines.append("No non-loopback interfaces were reported by iproute2.")
    if real.notes:
        lines.extend(["", "Probe notes:"])
        lines.extend(f"- {note}" for note in real.notes)
    return lines


def build_report(
    real: RealNetworkState,
    simulated: SimulatedStatus,
    *,
    note: str = "",
    now: datetime | None = None,
) -> str:
    """Build the Markdown text for a local, clearly simulated outage report."""
    now = now or datetime.now(timezone.utc)
    lines: list[str] = [
        "# VOTUSTEL Outage Report (SIMULATED)",
        "",
        f"> {SIMULATED_NOTICE}. This report was generated locally by VOTUSTEL Linux's",
        "> satirical tools. It is not a real outage report, has not been sent to any",
        "> provider, and does not open a real support ticket.",
        "",
        f"- Generated: {now.astimezone(timezone.utc).isoformat(timespec='seconds')}",
        f"- Tool: VOTUSTEL Linux {DISPLAY_VERSION} \"{CODENAME}\" (v{VERSION})",
        "",
        "## Simulated VOTUSTEL status",
        "",
        f"- State: {simulated.label} [SIMULATED]",
        f"- Headline: {simulated.headline}",
        f"- Detail: {simulated.detail}",
        f"- {simulated.restoration}",
        f"- Reference: {simulated.reference} (fictional)",
        f"- Notice: {simulated.notice}",
        "",
    ]
    lines.extend(_render_real_section(real))
    if note:
        lines.extend(["", "## Notes from the reporter", "", note])
    lines.extend(
        [
            "",
            "## What now?",
            "",
            "If you have a real outage, contact your real service provider through its",
            "official support channels. This local report is a keepsake, not a ticket.",
            "",
        ]
    )
    return "\n".join(lines)


def write_report(
    real: RealNetworkState,
    simulated: SimulatedStatus,
    *,
    note: str = "",
    directory: Path | None = None,
    now: datetime | None = None,
) -> Path:
    """Write a local outage report and return its path. Never uploads anything."""
    now = now or datetime.now(timezone.utc)
    target_dir = directory or reports_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = now.astimezone(timezone.utc).strftime("%Y%m%d-%H%M%S")
    base = target_dir / f"votustel-outage-report-{stamp}.md"
    path = base
    counter = 2
    while path.exists():
        path = base.with_name(f"{base.stem}-{counter}{base.suffix}")
        counter += 1
    path.write_text(build_report(real, simulated, note=note, now=now), encoding="utf-8")
    return path


def list_reports(directory: Path | None = None) -> list[Path]:
    target_dir = directory or reports_dir()
    if not target_dir.is_dir():
        return []
    return sorted(target_dir.glob("votustel-outage-report-*.md"))

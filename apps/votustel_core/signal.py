"""Real signal and link readings for wired, Wi-Fi, and mobile interfaces."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Callable

from .netstate import NetworkProbe, RealNetworkState, Runner, default_runner


@dataclass(frozen=True)
class SignalReading:
    interface: str
    kind: str
    summary: str
    ssid: str | None = None
    signal_percent: int | None = None
    signal_dbm: int | None = None
    link_speed_mbps: int | None = None
    simulated: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _parse_mmcli_modem(text: str) -> tuple[str | None, int | None, str | None]:
    """Parse `mmcli -m N` output for access technology, signal and state."""
    access = None
    quality = None
    state = None
    access_match = re.search(r"access tech:\s*([^\n]+)", text)
    if access_match:
        access = access_match.group(1).strip()
    quality_match = re.search(r"signal quality:\s*(\d+)%", text)
    if quality_match:
        quality = int(quality_match.group(1))
    state_match = re.search(r"^\s*state:\s*([^\n]+)", text, re.M)
    if state_match:
        state = state_match.group(1).strip()
    return access, quality, state


def _mobile_readings(runner: Runner) -> list[SignalReading]:
    listing = runner(["mmcli", "-L"], 2.0)
    if not listing:
        return []
    readings: list[SignalReading] = []
    for match in re.finditer(r"/Modem/(\d+)", listing):
        modem_id = match.group(1)
        details = runner(["mmcli", "-m", modem_id], 2.0)
        if not details:
            continue
        access, quality, state = _parse_mmcli_modem(details)
        if state is None and quality is None and access is None:
            continue
        pieces = []
        if state:
            pieces.append(f"state {state}")
        if access:
            pieces.append(f"access {access}")
        if quality is not None:
            pieces.append(f"signal {quality}%")
        readings.append(
            SignalReading(
                interface=f"modem{modem_id}",
                kind="mobile",
                summary=", ".join(pieces) if pieces else "Modem present (no signal details)",
                signal_percent=quality,
            )
        )
    return readings


def collect_signal_readings(
    state: RealNetworkState | None = None,
    *,
    runner: Runner | None = None,
) -> list[SignalReading]:
    """Collect real link/signal data. Missing data is never invented."""
    probe = NetworkProbe(runner=runner) if runner is not None else NetworkProbe()
    state = state or probe.collect()
    run = runner or default_runner
    readings: list[SignalReading] = []

    for iface in state.interfaces:
        if iface.is_wireless:
            wifi = state.wifi
            # Only attach SSID/dBm when the Wi-Fi reading belongs to this interface
            # (or the interface is unknown but this is the first wireless device).
            ssid = None
            percent = None
            dbm = None
            if wifi is not None and (wifi.interface in (None, iface.name)):
                if not any(r.interface == (wifi.interface or "") for r in readings):
                    ssid = wifi.ssid
                    percent = wifi.signal_percent
                    dbm = wifi.signal_dbm
            if ssid is not None or percent is not None or dbm is not None:
                bits = []
                if ssid:
                    bits.append(f'SSID "{ssid}"')
                if percent is not None:
                    bits.append(f"signal {percent}%")
                if dbm is not None:
                    bits.append(f"({dbm} dBm)")
                readings.append(
                    SignalReading(
                        interface=iface.name,
                        kind="wifi",
                        summary=", ".join(bits),
                        ssid=ssid,
                        signal_percent=percent,
                        signal_dbm=dbm,
                    )
                )
            else:
                readings.append(
                    SignalReading(
                        interface=iface.name,
                        kind="wifi",
                        summary=f"Wireless interface is {iface.operstate}; SSID and signal are not available",
                    )
                )
        else:
            if iface.operstate == "up" and iface.speed_mbps:
                summary = f"link up, {iface.speed_mbps} Mb/s"
            elif iface.operstate == "up":
                summary = "link up, speed not reported by the driver"
            else:
                summary = f"link {iface.operstate}"
            readings.append(
                SignalReading(
                    interface=iface.name,
                    kind="ethernet",
                    summary=summary,
                    link_speed_mbps=iface.speed_mbps,
                )
            )

    readings.extend(_mobile_readings(run))
    return readings

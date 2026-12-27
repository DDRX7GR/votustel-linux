"""Hardware, chassis and driver-queue helpers for the VOTUSTEL Updater.

The module is stdlib-only so it can be tested without GTK or a display server.
It reads local hardware information from ``lspci`` and ``/sys/bus``, reads
chassis hints from ``hostnamectl``, DMI and the battery directory, and builds a
driver queue for review. It never installs a driver or an Ubuntu package.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

RunnerFn = Callable[..., Any]

CHASSIS_LAPTOP = "laptop"
CHASSIS_DESKTOP = "desktop"

MODE_LAPTOP_LABEL = "Laptop (Mobility Mode)"
MODE_DESKTOP_LABEL = "Desktop (Anti-Bloat Mode)"
MODE_LABELS = (MODE_LAPTOP_LABEL, MODE_DESKTOP_LABEL)

# DMI chassis_type codes that mean laptop or convertible hardware.
LAPTOP_CHASSIS_CODES = frozenset({8, 9, 10, 14, 31, 32})
DESKTOP_CHASSIS_CODES = frozenset({3, 4, 5, 6, 7, 13, 15, 16})

LAPTOP_HOSTNAMECTL_VALUES = frozenset(
    {
        "laptop",
        "notebook",
        "portable",
        "sub-notebook",
        "convertible",
        "detachable",
        "tablet",
    }
)
DESKTOP_HOSTNAMECTL_VALUES = frozenset(
    {
        "desktop",
        "tower",
        "low-profile",
        "space-saving",
        "mini",
        "server",
    }
)

INTERNAL_KINDS = ("gpu", "chipset", "audio", "ethernet", "wifi")
EXTERNAL_KINDS = ("printer", "usb_adapter", "voip", "bluetooth")
DETECTION_TIMEOUT = 10.0

_LSPCI_LINE_RE = re.compile(
    r"^(?P<slot>[0-9a-fA-F:.]+)\s+(?P<cls>.+?):\s+(?P<desc>.+)$"
)
_LSPCI_ID_RE = re.compile(r"\[([0-9a-fA-F]{4}):([0-9a-fA-F]{4})\]")


@dataclass(frozen=True)
class HardwareDevice:
    kind: str
    name: str
    vendor_id: str
    device_id: str = ""
    slot: str = ""
    source: str = "lspci"


@dataclass(frozen=True)
class ChassisInfo:
    mode: str  # "laptop" or "desktop"
    source: str
    detail: str = ""


@dataclass(frozen=True)
class DriverEntry:
    id: str
    name: str
    category: str
    internal: bool
    brand: str = ""
    vendors: tuple[str, ...] = ()
    detail: str = ""


@dataclass(frozen=True)
class DriverQueue:
    chassis: ChassisInfo
    internal: tuple[DriverEntry, ...]
    optional_entries: tuple[DriverEntry, ...]
    optional_checked: Mapping[str, bool]

    @property
    def queued_optional(self) -> tuple[DriverEntry, ...]:
        return tuple(
            entry
            for entry in self.optional_entries
            if self.optional_checked.get(entry.id, False)
        )

    @property
    def queued(self) -> tuple[DriverEntry, ...]:
        return self.internal + self.queued_optional

    def queued_ids(self) -> tuple[str, ...]:
        return tuple(entry.id for entry in self.queued)


# Internal drivers are queued only when matching internal hardware is present.
INTERNAL_DRIVER_CATALOG: tuple[DriverEntry, ...] = (
    DriverEntry(
        id="gpu-nvidia",
        name="NVIDIA GPU driver",
        category="gpu",
        internal=True,
        vendors=("10de",),
        detail="NVIDIA graphics hardware was detected.",
    ),
    DriverEntry(
        id="gpu-amd",
        name="AMD GPU driver and firmware",
        category="gpu",
        internal=True,
        vendors=("1002",),
        detail="AMD graphics hardware was detected.",
    ),
    DriverEntry(
        id="gpu-intel",
        name="Intel graphics driver",
        category="gpu",
        internal=True,
        vendors=("8086",),
        detail="Intel graphics hardware was detected.",
    ),
    DriverEntry(
        id="chipset-intel",
        name="Intel chipset support and microcode",
        category="chipset",
        internal=True,
        vendors=("8086",),
        detail="Intel chipset hardware was detected.",
    ),
    DriverEntry(
        id="chipset-amd",
        name="AMD chipset support and microcode",
        category="chipset",
        internal=True,
        vendors=("1022",),
        detail="AMD chipset hardware was detected.",
    ),
    DriverEntry(
        id="audio-intel",
        name="Intel audio DSP firmware",
        category="audio",
        internal=True,
        vendors=("8086",),
        detail="Intel audio hardware was detected.",
    ),
    DriverEntry(
        id="audio-amd",
        name="AMD audio support",
        category="audio",
        internal=True,
        vendors=("1022",),
        detail="AMD audio hardware was detected.",
    ),
    DriverEntry(
        id="ethernet-realtek",
        name="Realtek Ethernet driver",
        category="ethernet",
        internal=True,
        vendors=("10ec",),
        detail="Realtek Ethernet hardware was detected.",
    ),
    DriverEntry(
        id="ethernet-intel",
        name="Intel Ethernet driver",
        category="ethernet",
        internal=True,
        vendors=("8086",),
        detail="Intel Ethernet hardware was detected.",
    ),
    DriverEntry(
        id="ethernet-broadcom",
        name="Broadcom Ethernet driver",
        category="ethernet",
        internal=True,
        vendors=("14e4",),
        detail="Broadcom Ethernet hardware was detected.",
    ),
    DriverEntry(
        id="wifi-intel",
        name="Intel Wi-Fi driver",
        category="wifi",
        internal=True,
        vendors=("8086",),
        detail="Intel Wi-Fi hardware was detected.",
    ),
    DriverEntry(
        id="wifi-realtek",
        name="Realtek Wi-Fi driver",
        category="wifi",
        internal=True,
        vendors=("10ec",),
        detail="Realtek Wi-Fi hardware was detected.",
    ),
    DriverEntry(
        id="wifi-broadcom",
        name="Broadcom Wi-Fi driver",
        category="wifi",
        internal=True,
        vendors=("14e4",),
        detail="Broadcom Wi-Fi hardware was detected.",
    ),
    DriverEntry(
        id="wifi-mediatek",
        name="MediaTek Wi-Fi driver",
        category="wifi",
        internal=True,
        vendors=("14c3",),
        detail="MediaTek Wi-Fi hardware was detected.",
    ),
)

# External and network peripherals. These are optional choices, never detected
# automatically and never installed by the updater.
EXTERNAL_DRIVER_CATALOG: tuple[DriverEntry, ...] = (
    DriverEntry(
        id="printer-hp",
        name="HP printer driver support (HPLIP)",
        category="printer",
        internal=False,
        brand="HP",
        detail="Printer driver suggestion.",
    ),
    DriverEntry(
        id="printer-canon",
        name="Canon printer driver support",
        category="printer",
        internal=False,
        brand="Canon",
        detail="Printer driver suggestion.",
    ),
    DriverEntry(
        id="printer-epson",
        name="Epson printer driver support",
        category="printer",
        internal=False,
        brand="Epson",
        detail="Printer driver suggestion.",
    ),
    DriverEntry(
        id="printer-brother",
        name="Brother printer driver support",
        category="printer",
        internal=False,
        brand="Brother",
        detail="Printer driver suggestion.",
    ),
    DriverEntry(
        id="usb-tplink",
        name="TP-Link USB network adapter driver",
        category="usb_adapter",
        internal=False,
        brand="TP-Link",
        detail="USB network adapter driver suggestion.",
    ),
    DriverEntry(
        id="usb-netgear",
        name="NETGEAR USB network adapter driver",
        category="usb_adapter",
        internal=False,
        brand="NETGEAR",
        detail="USB network adapter driver suggestion.",
    ),
    DriverEntry(
        id="usb-dlink",
        name="D-Link USB network adapter driver",
        category="usb_adapter",
        internal=False,
        brand="D-Link",
        detail="USB network adapter driver suggestion.",
    ),
    DriverEntry(
        id="usb-asus",
        name="ASUS USB network adapter driver",
        category="usb_adapter",
        internal=False,
        brand="ASUS",
        detail="USB network adapter driver suggestion.",
    ),
    DriverEntry(
        id="voip-poly",
        name="Poly VoIP headset audio support",
        category="voip",
        internal=False,
        brand="Poly",
        detail="VoIP headset driver suggestion.",
    ),
    DriverEntry(
        id="voip-yealink",
        name="Yealink VoIP headset audio support",
        category="voip",
        internal=False,
        brand="Yealink",
        detail="VoIP headset driver suggestion.",
    ),
    DriverEntry(
        id="bluetooth-jabra",
        name="Jabra Bluetooth headset support",
        category="bluetooth",
        internal=False,
        brand="Jabra",
        detail="Bluetooth peripheral driver suggestion.",
    ),
    DriverEntry(
        id="bluetooth-logitech",
        name="Logitech Bluetooth and headset support",
        category="bluetooth",
        internal=False,
        brand="Logitech",
        detail="Bluetooth peripheral driver suggestion.",
    ),
)


def mode_label(mode: str) -> str:
    return MODE_LAPTOP_LABEL if mode == CHASSIS_LAPTOP else MODE_DESKTOP_LABEL


def _classify_pci_class_text(text: str) -> str:
    value = text.lower()
    if "vga" in value or "3d controller" in value or "display controller" in value:
        return "gpu"
    if "audio" in value:
        return "audio"
    if "ethernet" in value:
        return "ethernet"
    if "network controller" in value or "wireless" in value:
        return "wifi"
    if "host bridge" in value or "isa bridge" in value or "pci bridge" in value:
        return "chipset"
    return ""


def _classify_pci_class_code(code: int) -> str:
    base = (code >> 16) & 0xFF
    subclass = (code >> 8) & 0xFF
    if base == 0x03:
        return "gpu"
    if base == 0x04:
        return "audio"
    if base == 0x02:
        if subclass == 0x00:
            return "ethernet"
        if subclass == 0x80:
            return "wifi"
    if code in (0x060000, 0x060100, 0x060400, 0x060401):
        return "chipset"
    return ""


def parse_lspci(text: str) -> list[HardwareDevice]:
    """Parse ``lspci -Dnn`` text into internal hardware devices."""

    devices: list[HardwareDevice] = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        match = _LSPCI_LINE_RE.match(line)
        if match is None:
            continue
        kind = _classify_pci_class_text(match.group("cls"))
        if not kind:
            continue
        desc = match.group("desc").strip()
        ids = _LSPCI_ID_RE.findall(desc)
        vendor_id = ids[-1][0].lower() if ids else ""
        device_id = ids[-1][1].lower() if ids else ""
        name = re.sub(
            r"\s*\[[0-9a-fA-F]{4}:[0-9a-fA-F]{4}\].*$", "", desc
        ).strip()
        devices.append(
            HardwareDevice(
                kind=kind,
                name=name or f"PCI {kind} device",
                vendor_id=vendor_id,
                device_id=device_id,
                slot=match.group("slot").lower(),
                source="lspci",
            )
        )
    return devices


def _run_lspci(runner: RunnerFn | None = None) -> str:
    lspci = shutil.which("lspci") or "/usr/bin/lspci"
    command = [lspci, "-Dnn"]
    run = runner or subprocess.run
    try:
        proc = run(
            command,
            capture_output=True,
            text=True,
            timeout=DETECTION_TIMEOUT,
            check=False,
        )
    except Exception:  # noqa: BLE001 - missing tool must not break the window
        return ""
    if int(getattr(proc, "returncode", 1)) != 0:
        return ""
    return str(getattr(proc, "stdout", "") or "")


def scan_sysfs_pci(sys_bus: str | Path = "/sys/bus") -> list[HardwareDevice]:
    """Read PCI class and vendor IDs from ``/sys/bus/pci/devices``."""

    root = Path(sys_bus) / "pci" / "devices"
    if not root.is_dir():
        return []
    devices: list[HardwareDevice] = []
    try:
        children = sorted(root.iterdir())
    except OSError:
        return []
    for child in children:
        try:
            class_text = (child / "class").read_text(encoding="utf-8").strip()
            vendor_text = (child / "vendor").read_text(encoding="utf-8").strip()
        except OSError:
            continue
        try:
            class_code = int(class_text, 16)
        except ValueError:
            continue
        kind = _classify_pci_class_code(class_code)
        if not kind:
            continue
        vendor_id = vendor_text.lower().removeprefix("0x")
        device_id = ""
        try:
            device_id = (
                (child / "device").read_text(encoding="utf-8").strip().lower().removeprefix("0x")
            )
        except OSError:
            pass
        devices.append(
            HardwareDevice(
                kind=kind,
                name=f"PCI {kind} device {child.name}",
                vendor_id=vendor_id,
                device_id=device_id,
                slot=child.name.lower(),
                source="sysfs",
            )
        )
    return devices


def detect_internal_hardware(
    lspci_output: str | None = None,
    *,
    runner: RunnerFn | None = None,
    sys_bus: str | Path = "/sys/bus",
) -> list[HardwareDevice]:
    """Detect internal PCI hardware from ``lspci`` and ``/sys/bus``.

    Only built-in categories are returned: GPU, chipset, internal audio,
    internal Ethernet and internal Wi-Fi. USB peripherals are not included.
    """

    text = _run_lspci(runner) if lspci_output is None else lspci_output
    merged: dict[tuple[str, str], HardwareDevice] = {}
    for device in parse_lspci(text):
        merged[(device.slot, device.kind)] = device
    for device in scan_sysfs_pci(sys_bus):
        merged.setdefault((device.slot, device.kind), device)
    order = {kind: index for index, kind in enumerate(INTERNAL_KINDS)}
    return sorted(
        merged.values(),
        key=lambda item: (order.get(item.kind, 99), item.slot, item.name),
    )


def internal_driver_queue(devices: Sequence[HardwareDevice]) -> list[DriverEntry]:
    """Return only driver entries that match a detected internal device."""

    present = {(device.kind, device.vendor_id.lower()) for device in devices if device.vendor_id}
    queued: list[DriverEntry] = []
    for entry in INTERNAL_DRIVER_CATALOG:
        if any((entry.category, vendor) in present for vendor in entry.vendors):
            queued.append(entry)
    return queued


def hardware_summary(devices: Sequence[HardwareDevice]) -> str:
    if not devices:
        return "No internal GPU, chipset, audio, Ethernet or Wi-Fi hardware was detected."
    names = [f"{device.name} ({device.kind})" for device in devices]
    if len(names) > 6:
        names = names[:6] + [f"and {len(names) - 6} more"]
    return "; ".join(names)


def _read_int_file(path: Path) -> int | None:
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def _hostnamectl_chassis(runner: RunnerFn | None = None) -> str:
    command = [shutil.which("hostnamectl") or "/usr/bin/hostnamectl", "status"]
    run = runner or subprocess.run
    try:
        proc = run(
            command,
            capture_output=True,
            text=True,
            timeout=DETECTION_TIMEOUT,
            check=False,
        )
    except Exception:  # noqa: BLE001 - optional tool
        return ""
    if int(getattr(proc, "returncode", 1)) != 0:
        return ""
    output = (getattr(proc, "stdout", "") or "") + "\n" + (getattr(proc, "stderr", "") or "")
    for line in output.splitlines():
        match = re.match(r"^\s*Chassis:\s*(.+?)\s*$", line, re.IGNORECASE)
        if match:
            return match.group(1).strip().lower()
    return ""


def detect_chassis(
    force: str | None = None,
    *,
    hostnamectl_runner: RunnerFn | None = None,
    dmi_root: str | Path = "/sys/class/dmi/id",
    power_supply_root: str | Path = "/sys/class/power_supply",
) -> ChassisInfo:
    """Return Laptop or Desktop mode from local chassis hints.

    Hints: ``hostnamectl``, DMI chassis_type codes 8, 9, 10, 14, 31 and 32,
    and a ``BAT*`` entry under ``/sys/class/power_supply``. ``force`` is used
    for the ``--force-laptop`` / ``--force-desktop`` testing flags and the UI
    mode switcher.
    """

    if force in (CHASSIS_LAPTOP, CHASSIS_DESKTOP):
        return ChassisInfo(
            mode=force,
            source="forced",
            detail=f"Forced to {force} by a test flag or mode switch.",
        )

    host_value = _hostnamectl_chassis(hostnamectl_runner)
    chassis_code = _read_int_file(Path(dmi_root) / "chassis_type")
    has_battery = False
    battery_root = Path(power_supply_root)
    try:
        if battery_root.is_dir():
            has_battery = any(
                child.name.startswith("BAT") for child in battery_root.iterdir()
            )
    except OSError:
        has_battery = False

    if chassis_code in LAPTOP_CHASSIS_CODES:
        return ChassisInfo(
            mode=CHASSIS_LAPTOP,
            source="DMI chassis_type",
            detail=f"DMI chassis_type={chassis_code} is a laptop code.",
        )
    if has_battery:
        return ChassisInfo(
            mode=CHASSIS_LAPTOP,
            source="battery",
            detail="A BAT* battery entry is present in /sys/class/power_supply.",
        )
    if host_value in LAPTOP_HOSTNAMECTL_VALUES:
        return ChassisInfo(
            mode=CHASSIS_LAPTOP,
            source="hostnamectl",
            detail=f"hostnamectl reports Chassis: {host_value}.",
        )
    if chassis_code in DESKTOP_CHASSIS_CODES:
        return ChassisInfo(
            mode=CHASSIS_DESKTOP,
            source="DMI chassis_type",
            detail=f"DMI chassis_type={chassis_code} is a desktop code.",
        )
    if host_value in DESKTOP_HOSTNAMECTL_VALUES:
        return ChassisInfo(
            mode=CHASSIS_DESKTOP,
            source="hostnamectl",
            detail=f"hostnamectl reports Chassis: {host_value}.",
        )
    return ChassisInfo(
        mode=CHASSIS_DESKTOP,
        source="default",
        detail="No laptop indicators were found; using Desktop (Anti-Bloat Mode).",
    )


def peripheral_brands() -> list[str]:
    brands: list[str] = []
    for entry in EXTERNAL_DRIVER_CATALOG:
        if entry.brand and entry.brand not in brands:
            brands.append(entry.brand)
    return brands


def brand_question(brand: str) -> str:
    return f"Do you own a device from {brand}?"


def entries_for_brand(brand: str) -> list[DriverEntry]:
    return [entry for entry in EXTERNAL_DRIVER_CATALOG if entry.brand == brand]


def external_driver_entries() -> list[DriverEntry]:
    return list(EXTERNAL_DRIVER_CATALOG)


def initial_optional_selection(
    chassis_mode: str, answers: Mapping[str, bool] | None = None
) -> dict[str, bool]:
    """Return default check states for optional peripheral driver entries.

    Desktop (Anti-Bloat Mode): unchecked unless the saved answer for that brand
    is Yes. Laptop (Mobility Mode): all optional entries are pre-checked.
    """

    saved = answers or {}
    selection: dict[str, bool] = {}
    for entry in EXTERNAL_DRIVER_CATALOG:
        if chassis_mode == CHASSIS_LAPTOP:
            selection[entry.id] = True
        else:
            selection[entry.id] = bool(saved.get(entry.brand, False))
    return selection


def uncheck_all_optional(selection: Mapping[str, bool]) -> dict[str, bool]:
    """Return a selection with every optional driver unchecked."""

    return {key: False for key in selection}


def build_driver_queue(
    devices: Sequence[HardwareDevice],
    chassis: ChassisInfo,
    answers: Mapping[str, bool] | None = None,
    *,
    optional_checked: Mapping[str, bool] | None = None,
) -> DriverQueue:
    selection = (
        dict(optional_checked)
        if optional_checked is not None
        else initial_optional_selection(chassis.mode, answers)
    )
    for entry in EXTERNAL_DRIVER_CATALOG:
        selection.setdefault(entry.id, False)
    return DriverQueue(
        chassis=chassis,
        internal=tuple(internal_driver_queue(devices)),
        optional_entries=EXTERNAL_DRIVER_CATALOG,
        optional_checked=selection,
    )

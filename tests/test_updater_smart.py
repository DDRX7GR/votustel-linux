"""Tests for the 1.1.0 \"Global Roaming\" smart anti-bloat VOTUSTEL Updater.

Covers the 14-day check pacing, manual check override, immediate Ubuntu
security alerts (read-only), ISO age reminder, chassis detection and forcing
flags, internal hardware detection and zero-click driver queue, peripheral
Yes/No answers and unchecked-by-default rules, laptop pre-check and Uncheck
Drivers, the pending update queue, login autostart and NetworkManager
dispatcher early exit, and the SHA-256 check before Install.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
UPDATER_DIR = ROOT / "updater"
sys.path.insert(0, str(UPDATER_DIR))

from votustel_updater import core  # noqa: E402
from votustel_updater.core import (  # noqa: E402
    APT_CHECK_PATH,
    ISO_AGE_REMINDER_DAYS,
    RESUME_MESSAGE,
    ROUTINE_UPDATE_INTERVAL_DAYS,
    ChecksumMismatch,
    DownloadError,
    PendingUpdate,
    ReleaseInfo,
    SecurityUpdateStatus,
    UpdateAsset,
    UpdateError,
    UpdaterCliOptions,
    Version,
    check_ubuntu_security_updates,
    clear_pending_update,
    config_dir,
    decide_app_update_check,
    discard_invalid_pending_update,
    dismiss_iso_reminder,
    has_pending_update,
    install_verified_update,
    iso_age_reminder,
    last_check_time,
    load_pending_update,
    load_peripheral_answers,
    load_updater_config,
    parse_apt_check_output,
    parse_apt_upgrade_output,
    parse_cli_options,
    pending_update_path,
    read_base_build_date,
    read_key_value_file,
    record_check_time,
    resume_pending_update,
    save_pending_update,
    save_peripheral_answer,
    security_alert_message,
    updater_config_path,
    verify_deb_sha256,
)
from votustel_updater.drivers import (  # noqa: E402
    CHASSIS_DESKTOP,
    CHASSIS_LAPTOP,
    EXTERNAL_DRIVER_CATALOG,
    INTERNAL_DRIVER_CATALOG,
    MODE_DESKTOP_LABEL,
    MODE_LAPTOP_LABEL,
    MODE_LABELS,
    ChassisInfo,
    HardwareDevice,
    brand_question,
    build_driver_queue,
    detect_chassis,
    detect_internal_hardware,
    entries_for_brand,
    external_driver_entries,
    hardware_summary,
    initial_optional_selection,
    internal_driver_queue,
    mode_label,
    parse_lspci,
    peripheral_brands,
    scan_sysfs_pci,
    uncheck_all_optional,
)

DEB_BYTES = b"fake VOTUSTEL desktop .deb payload"
EXPECTED_SHA = hashlib.sha256(DEB_BYTES).hexdigest()


class _Proc:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class _Recorder:
    def __init__(self, responses):
        self.calls = []
        self.responses = list(responses)

    def __call__(self, command, **kwargs):
        self.calls.append(list(command))
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def _fake_hostnamectl(chassis: str = ""):
    output = f"   Static hostname: test\n         Chassis: {chassis}\n" if chassis else ""

    def runner(command, **kwargs):
        runner.calls.append(list(command))
        return _Proc(0, stdout=output)

    runner.calls = []
    return runner


def _release(
    *,
    checksum: str | None = EXPECTED_SHA,
    version_text: str = "1.2.0",
) -> ReleaseInfo:
    return ReleaseInfo(
        tag_name=f"v{version_text}",
        version=Version.parse(version_text),
        version_text=version_text,
        name=f"VOTUSTEL Linux {version_text}",
        notes=f"VOTUSTEL Linux {version_text} notes\nSHA-256: {checksum}",
        asset=UpdateAsset(
            name=f"votustel-desktop_{version_text}_all.deb",
            url=f"https://example.invalid/download/votustel-desktop_{version_text}_all.deb",
            size=len(DEB_BYTES),
        ),
        checksum=checksum,
        html_url=f"https://example.invalid/releases/tag/v{version_text}",
        release_id=7,
    )


# ---------------------------------------------------------------------------
# 14-day pacing and manual override
# ---------------------------------------------------------------------------


def test_config_paths_honour_xdg_config_home_and_home_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert config_dir() == tmp_path / "xdg" / "votustel"
    assert updater_config_path() == tmp_path / "xdg" / "votustel" / "updater.json"
    assert pending_update_path() == tmp_path / "xdg" / "votustel" / "pending_update.json"

    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert config_dir() == tmp_path / "home" / ".config" / "votustel"


def test_routine_check_is_paced_to_14_days_and_manual_always_checks(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert ROUTINE_UPDATE_INTERVAL_DAYS == 14
    start = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)

    first = decide_app_update_check(manual=False, now=start)
    assert first.check is True

    record_check_time(start)
    assert last_check_time() == start
    saved = json.loads(updater_config_path().read_text(encoding="utf-8"))
    assert saved["last_check"] == start.isoformat()

    day_one = decide_app_update_check(manual=False, now=start + timedelta(days=1))
    assert day_one.check is False
    assert "14 days" in day_one.reason
    assert day_one.next_check_at == start + timedelta(days=14)

    day_13 = decide_app_update_check(
        manual=False, now=start + timedelta(days=13, hours=23)
    )
    assert day_13.check is False

    day_14 = decide_app_update_check(manual=False, now=start + timedelta(days=14))
    assert day_14.check is True

    manual_override = decide_app_update_check(
        manual=True, now=start + timedelta(minutes=5)
    )
    assert manual_override.check is True
    assert "Manual" in manual_override.reason
    assert manual_override.days_since_last_check is None


def test_corrupt_updater_json_is_treated_as_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    updater_config_path().parent.mkdir(parents=True)
    updater_config_path().write_text("{not json", encoding="utf-8")
    assert load_updater_config() == {}
    assert last_check_time() is None
    assert decide_app_update_check(manual=False).check is True


# ---------------------------------------------------------------------------
# Immediate Ubuntu security alerts (never installs Ubuntu packages)
# ---------------------------------------------------------------------------


def test_security_alert_uses_apt_check_output_without_installing():
    assert parse_apt_check_output("3;12\n") == (3, 12)
    assert parse_apt_check_output("0;0") == (0, 0)
    assert parse_apt_check_output("garbage") is None

    recorder = _Recorder([_Proc(0, stderr="3;12\n")])
    status = check_ubuntu_security_updates(
        runner=recorder, apt_check_path="/usr/lib/update-notifier/apt-check"
    )
    assert status.checked is True
    assert status.security_count == 3
    assert status.total_count == 12
    assert status.source == "apt-check"
    assert status.has_security_updates is True
    message = security_alert_message(status)
    assert "Ubuntu security updates are available" in message
    assert "3 critical security patches" in message
    assert "12 package updates" in message
    assert "never installs Ubuntu packages" in message
    assert recorder.calls == [["/usr/lib/update-notifier/apt-check"]]
    for command in recorder.calls:
        assert "install" not in command
        assert "upgrade" not in command
        assert "dist-upgrade" not in command


def test_security_check_falls_back_to_read_only_apt_simulation():
    assert (
        parse_apt_upgrade_output(
            "Inst libfoo [1.0] (1.1 Ubuntu:24.04/noble-updates [amd64])\n"
            "Inst openssl [3.0] (3.0-1ubuntu1.2 Ubuntu:24.04/noble-security [amd64])\n"
            "Conf openssl (3.0-1ubuntu1.2 Ubuntu:24.04/noble-security [amd64])\n"
        )
        == (1, 2)
    )
    recorder = _Recorder(
        [
            FileNotFoundError("apt-check"),
            _Proc(
                0,
                stdout=(
                    "Inst openssl [3.0] (3.0-1ubuntu1.2 Ubuntu:24.04/noble-security [amd64])\n"
                ),
            ),
        ]
    )
    status = check_ubuntu_security_updates(
        runner=recorder,
        apt_check_path=APT_CHECK_PATH,
        apt_get="/usr/bin/apt-get",
    )
    assert recorder.calls[0] == [APT_CHECK_PATH]
    assert recorder.calls[1] == ["/usr/bin/apt-get", "-s", "upgrade"]
    assert status.checked is True
    assert status.security_count == 1
    assert status.total_count == 1
    assert "1 critical security patch" in security_alert_message(status)
    assert "1 package update in total" in security_alert_message(status)
    for command in recorder.calls:
        if "apt-get" in command[0]:
            assert "-s" in command


def test_security_check_is_calm_when_clean_or_unavailable():
    calm = SecurityUpdateStatus(True, 0, 0, "apt-check")
    assert calm.has_security_updates is False
    assert security_alert_message(calm) == ""

    failed = check_ubuntu_security_updates(
        runner=_Recorder([_Proc(1), _Proc(1)]),
        apt_get="/usr/bin/apt-get",
    )
    assert failed.checked is False
    assert failed.has_security_updates is False
    assert security_alert_message(failed) == ""
    assert "could not be checked" in failed.message

    crashed = check_ubuntu_security_updates(
        runner=_Recorder([OSError("no helper"), OSError("no apt")]),
        apt_get="/usr/bin/apt-get",
    )
    assert crashed.checked is False


# ---------------------------------------------------------------------------
# Soft ISO age reminder
# ---------------------------------------------------------------------------


def test_read_key_value_file_and_repo_build_date():
    values = read_key_value_file(ROOT / "config/overlay/etc/votustel-release")
    assert values["NAME"] == "VOTUSTEL Linux"
    assert values["VERSION"] == "1.1.0"
    assert values["CODENAME"] == "Global Roaming"
    assert values["BUILD_DATE"] == "2026-12-27"
    assert read_base_build_date(ROOT / "config/overlay/etc/votustel-release") == date(
        2026, 12, 27
    )


def test_iso_age_reminder_appears_after_180_days_and_is_dismissible(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert ISO_AGE_REMINDER_DAYS == 180
    today = date(2026, 12, 27)
    release = tmp_path / "votustel-release"
    release.write_text(
        'NAME="VOTUSTEL Linux"\nBUILD_DATE="2025-01-01"\n', encoding="utf-8"
    )

    reminder = iso_age_reminder(today=today, release_file=release)
    assert reminder is not None
    assert reminder.build_date == date(2025, 1, 1)
    assert reminder.age_days == (today - date(2025, 1, 1)).days > 180
    assert "days ago" in reminder.message
    assert "blocks nothing" in reminder.message

    dismiss_iso_reminder(reminder.build_date)
    assert iso_age_reminder(today=today, release_file=release) is None
    saved = json.loads(updater_config_path().read_text(encoding="utf-8"))
    assert saved["iso_reminder_dismissed_for"] == "2025-01-01"

    # A newer base build date has its own reminder state.
    newer = tmp_path / "newer-release"
    newer.write_text('BUILD_DATE="2025-12-01"\n', encoding="utf-8")
    assert iso_age_reminder(today=today, release_file=newer) is not None


def test_iso_age_reminder_is_absent_at_180_days_or_when_date_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    today = date(2026, 12, 27)
    boundary = tmp_path / "boundary-release"
    boundary.write_text(
        f'BUILD_DATE="{(today - timedelta(days=180)).isoformat()}"\n', encoding="utf-8"
    )
    assert iso_age_reminder(today=today, release_file=boundary) is None
    fresh = tmp_path / "fresh-release"
    fresh.write_text('BUILD_DATE="2026-12-01"\n', encoding="utf-8")
    assert iso_age_reminder(today=today, release_file=fresh) is None

    missing = tmp_path / "missing-release"
    assert read_base_build_date(missing) is None
    assert iso_age_reminder(today=today, release_file=missing) is None
    invalid = tmp_path / "invalid-release"
    invalid.write_text('BUILD_DATE="not-a-date"\n', encoding="utf-8")
    assert iso_age_reminder(today=today, release_file=invalid) is None


# ---------------------------------------------------------------------------
# Chassis detection, forcing flags and CLI options
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("code", [8, 9, 10, 14, 31, 32])
def test_chassis_detects_laptop_dmi_codes(tmp_path, code):
    dmi = tmp_path / "dmi"
    dmi.mkdir()
    (dmi / "chassis_type").write_text(str(code), encoding="utf-8")
    info = detect_chassis(
        hostnamectl_runner=_fake_hostnamectl(),
        dmi_root=dmi,
        power_supply_root=tmp_path / "power",
    )
    assert info.mode == CHASSIS_LAPTOP
    assert info.source == "DMI chassis_type"
    assert f"chassis_type={code}" in info.detail


def test_chassis_uses_battery_hostnamectl_desktop_and_default(tmp_path):
    empty_dmi = tmp_path / "dmi-empty"
    empty_dmi.mkdir()
    power = tmp_path / "power"
    power.mkdir()
    (power / "BAT0").mkdir()

    battery = detect_chassis(
        hostnamectl_runner=_fake_hostnamectl(),
        dmi_root=empty_dmi,
        power_supply_root=power,
    )
    assert battery.mode == CHASSIS_LAPTOP
    assert battery.source == "battery"

    host = detect_chassis(
        hostnamectl_runner=_fake_hostnamectl("laptop"),
        dmi_root=empty_dmi,
        power_supply_root=tmp_path / "no-power",
    )
    assert host.mode == CHASSIS_LAPTOP
    assert host.source == "hostnamectl"

    desktop_dmi = tmp_path / "dmi-desktop"
    desktop_dmi.mkdir()
    (desktop_dmi / "chassis_type").write_text("3", encoding="utf-8")
    desktop = detect_chassis(
        hostnamectl_runner=_fake_hostnamectl(),
        dmi_root=desktop_dmi,
        power_supply_root=tmp_path / "no-power",
    )
    assert desktop.mode == CHASSIS_DESKTOP
    assert desktop.source == "DMI chassis_type"

    default = detect_chassis(
        hostnamectl_runner=_fake_hostnamectl(),
        dmi_root=empty_dmi,
        power_supply_root=tmp_path / "no-power",
    )
    assert default.mode == CHASSIS_DESKTOP
    assert default.source == "default"


def test_force_laptop_and_desktop_override_detection(tmp_path):
    dmi = tmp_path / "dmi"
    dmi.mkdir()
    (dmi / "chassis_type").write_text("8", encoding="utf-8")
    forced_desktop = detect_chassis(
        "desktop",
        hostnamectl_runner=_fake_hostnamectl(),
        dmi_root=dmi,
        power_supply_root=tmp_path / "power",
    )
    assert forced_desktop.mode == CHASSIS_DESKTOP
    assert forced_desktop.source == "forced"

    dmi_desktop = tmp_path / "dmi-desktop"
    dmi_desktop.mkdir()
    (dmi_desktop / "chassis_type").write_text("3", encoding="utf-8")
    forced_laptop = detect_chassis(
        "laptop",
        hostnamectl_runner=_fake_hostnamectl(),
        dmi_root=dmi_desktop,
        power_supply_root=tmp_path / "no-power",
    )
    assert forced_laptop.mode == CHASSIS_LAPTOP
    assert forced_laptop.source == "forced"


def test_cli_force_flags_and_resume_flag():
    assert parse_cli_options([]) == UpdaterCliOptions(None, False)
    assert parse_cli_options(["--force-laptop"]) == UpdaterCliOptions("laptop", False)
    assert parse_cli_options(["--force-desktop"]) == UpdaterCliOptions("desktop", False)
    assert parse_cli_options(["--resume-pending"]) == UpdaterCliOptions(None, True)
    assert parse_cli_options(
        ["--force-laptop", "--resume-pending"]
    ) == UpdaterCliOptions("laptop", True)
    with pytest.raises(SystemExit):
        parse_cli_options(["--force-laptop", "--force-desktop"])
    with pytest.raises(SystemExit):
        parse_cli_options(["--not-a-real-flag"])


# ---------------------------------------------------------------------------
# Zero-click internal hardware detection and driver queue
# ---------------------------------------------------------------------------

LSPCI_SAMPLE = """\
0000:00:00.0 Host bridge [0600]: Intel Corporation Device [8086:3ec2]
0000:00:02.0 VGA compatible controller [0300]: Intel Corporation Device [8086:3e9b]
0000:00:1f.3 Audio device [0403]: Intel Corporation Device [8086:a348]
0000:00:1f.6 Ethernet controller [0200]: Realtek Semiconductor Co., Ltd. RTL8111 [10ec:8168]
0000:00:14.0 USB controller [0c03]: Intel Corporation Device [8086:a36d]
0000:3a:00.0 Network controller [0280]: Intel Corporation Wi-Fi 6 AX200 [8086:2723]
"""


def test_parse_lspci_detects_only_internal_categories():
    devices = parse_lspci(LSPCI_SAMPLE)
    kinds = [device.kind for device in devices]
    assert kinds == ["chipset", "gpu", "audio", "ethernet", "wifi"]
    assert "usb" not in kinds
    gpu = next(device for device in devices if device.kind == "gpu")
    assert gpu.vendor_id == "8086"
    assert gpu.device_id == "3e9b"
    assert "Intel" in gpu.name
    assert "[8086:3e9b]" not in gpu.name


def test_scan_sysfs_pci_and_detect_internal_hardware_merge(tmp_path):
    devices_root = tmp_path / "bus" / "pci" / "devices"
    gpu_dir = devices_root / "0000:01:00.0"
    gpu_dir.mkdir(parents=True)
    (gpu_dir / "class").write_text("0x030000\n", encoding="utf-8")
    (gpu_dir / "vendor").write_text("0x10de\n", encoding="utf-8")
    (gpu_dir / "device").write_text("0x1f95\n", encoding="utf-8")
    usb_dir = devices_root / "0000:00:14.0"
    usb_dir.mkdir()
    (usb_dir / "class").write_text("0x0c0330\n", encoding="utf-8")
    (usb_dir / "vendor").write_text("0x8086\n", encoding="utf-8")

    sysfs_devices = scan_sysfs_pci(tmp_path / "bus")
    assert len(sysfs_devices) == 1
    assert sysfs_devices[0].kind == "gpu"
    assert sysfs_devices[0].vendor_id == "10de"
    assert sysfs_devices[0].source == "sysfs"

    merged = detect_internal_hardware(LSPCI_SAMPLE, sys_bus=tmp_path / "bus")
    assert {device.vendor_id for device in merged if device.kind == "gpu"} == {
        "8086",
        "10de",
    }
    summary = hardware_summary(merged)
    assert "gpu" in summary and "wifi" in summary
    assert "No internal" in hardware_summary([])


def test_internal_driver_queue_only_matches_detected_hardware():
    all_ids = {entry.id for entry in INTERNAL_DRIVER_CATALOG}
    assert internal_driver_queue([]) == []

    devices = [
        HardwareDevice(kind="gpu", name="NVIDIA GPU", vendor_id="10de"),
        HardwareDevice(kind="wifi", name="Intel Wi-Fi", vendor_id="8086"),
    ]
    queued = internal_driver_queue(devices)
    ids = {entry.id for entry in queued}
    assert ids == {"gpu-nvidia", "wifi-intel"}
    for absent in ("gpu-amd", "gpu-intel", "chipset-intel", "ethernet-intel", "audio-intel"):
        assert absent in all_ids and absent not in ids

    only_amd = internal_driver_queue(
        [HardwareDevice(kind="chipset", name="AMD chipset", vendor_id="1022")]
    )
    assert {entry.id for entry in only_amd} == {"chipset-amd"}


# ---------------------------------------------------------------------------
# External peripherals: Yes/No, desktop unchecked, laptop pre-check
# ---------------------------------------------------------------------------


def test_desktop_anti_bloat_mode_keeps_peripherals_unchecked_by_default(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    desktop = ChassisInfo(mode=CHASSIS_DESKTOP, source="default")
    selection = initial_optional_selection(CHASSIS_DESKTOP, {})
    assert selection
    assert all(value is False for value in selection.values())
    assert set(selection) == {entry.id for entry in EXTERNAL_DRIVER_CATALOG}

    queue = build_driver_queue([], desktop)
    assert queue.queued_optional == ()
    assert queue.queued == ()
    assert all(value is False for value in queue.optional_checked.values())


def test_brand_question_and_saved_yes_no_answers(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    brands = peripheral_brands()
    assert "HP" in brands and "Canon" in brands and "TP-Link" in brands
    assert "Jabra" in brands
    assert brand_question("HP") == "Do you own a device from HP?"
    assert entries_for_brand("HP") and all(
        entry.brand == "HP" and entry.internal is False for entry in entries_for_brand("HP")
    )

    assert load_peripheral_answers() == {}
    answers = save_peripheral_answer("HP", True)
    assert answers == {"HP": True}
    assert load_peripheral_answers() == {"HP": True}
    saved = json.loads(updater_config_path().read_text(encoding="utf-8"))
    assert saved["peripherals"] == {"HP": True}

    desktop = ChassisInfo(mode=CHASSIS_DESKTOP, source="default")
    queue = build_driver_queue([], desktop, load_peripheral_answers())
    assert queue.queued_optional
    assert {entry.brand for entry in queue.queued_optional} == {"HP"}
    for entry in EXTERNAL_DRIVER_CATALOG:
        expected = entry.brand == "HP"
        assert queue.optional_checked[entry.id] is expected

    save_peripheral_answer("HP", False)
    assert load_peripheral_answers() == {"HP": False}
    queue_no = build_driver_queue([], desktop, load_peripheral_answers())
    assert queue_no.queued_optional == ()

    # Other brands stay unaffected by an HP answer.
    save_peripheral_answer("Jabra", True)
    queue_mixed = build_driver_queue([], desktop, load_peripheral_answers())
    assert {entry.brand for entry in queue_mixed.queued_optional} == {"Jabra"}


def test_laptop_mobility_mode_prechecks_peripherals_and_uncheck_drivers_clears_them(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    laptop = ChassisInfo(mode=CHASSIS_LAPTOP, source="battery")
    selection = initial_optional_selection(CHASSIS_LAPTOP, {})
    assert selection and all(value is True for value in selection.values())

    queue = build_driver_queue([], laptop)
    assert len(queue.queued_optional) == len(EXTERNAL_DRIVER_CATALOG)
    assert queue.queued_ids() == tuple(entry.id for entry in EXTERNAL_DRIVER_CATALOG)

    cleared = uncheck_all_optional(queue.optional_checked)
    assert cleared and all(value is False for value in cleared.values())
    after_uncheck = build_driver_queue([], laptop, optional_checked=cleared)
    assert after_uncheck.queued_optional == ()
    assert after_uncheck.queued == ()

    # A saved "No" still does not remove laptop pre-checks by default.
    laptop_with_no = initial_optional_selection(CHASSIS_LAPTOP, {"HP": False})
    assert all(value is True for value in laptop_with_no.values())

    assert mode_label(CHASSIS_LAPTOP) == MODE_LAPTOP_LABEL == "Laptop (Mobility Mode)"
    assert mode_label(CHASSIS_DESKTOP) == MODE_DESKTOP_LABEL == "Desktop (Anti-Bloat Mode)"
    assert MODE_LABELS == (MODE_LAPTOP_LABEL, MODE_DESKTOP_LABEL)


def test_external_catalog_has_printers_usb_adapters_voip_and_bluetooth():
    categories = {entry.category for entry in external_driver_entries()}
    assert {"printer", "usb_adapter", "voip", "bluetooth"} <= categories
    assert all(entry.internal is False for entry in external_driver_entries())


# ---------------------------------------------------------------------------
# Pending update queue and resume
# ---------------------------------------------------------------------------


def test_pending_update_saves_details_and_clears(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    reason_time = datetime(2026, 12, 27, 8, 0, tzinfo=timezone.utc)
    pending = save_pending_update(
        _release(),
        reason="update_found",
        source="GitHub releases API",
        when=reason_time,
    )
    assert pending_update_path().is_file()
    assert pending_update_path() == tmp_path / "xdg" / "votustel" / "pending_update.json"
    assert has_pending_update() is True

    raw = json.loads(pending_update_path().read_text(encoding="utf-8"))
    assert raw["version"] == "1.2.0"
    assert raw["asset_name"] == "votustel-desktop_1.2.0_all.deb"
    assert raw["asset_url"].startswith("https://")
    assert raw["sha256"] == EXPECTED_SHA
    assert raw["reason"] == "update_found"
    assert raw["source"] == "GitHub releases API"
    assert raw["saved_at"] == reason_time.isoformat()

    loaded = load_pending_update()
    assert isinstance(loaded, PendingUpdate)
    assert loaded == pending
    assert loaded.to_release().checksum == EXPECTED_SHA
    assert loaded.to_release().version_text == "1.2.0"

    assert clear_pending_update() is True
    assert not pending_update_path().exists()
    assert has_pending_update() is False
    assert clear_pending_update() is False

    pending_update_path().parent.mkdir(parents=True, exist_ok=True)
    pending_update_path().write_text("{broken", encoding="utf-8")
    assert load_pending_update() is None
    assert has_pending_update() is False


def test_corrupt_or_invalid_pending_file_is_discarded(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    pending_update_path().parent.mkdir(parents=True)
    pending_update_path().write_text("{broken", encoding="utf-8")
    assert load_pending_update() is None
    assert has_pending_update() is False
    assert discard_invalid_pending_update() is True
    assert not pending_update_path().exists()
    assert discard_invalid_pending_update() is False

    pending_update_path().write_text(
        json.dumps(
            {
                "version": "not-a-version",
                "tag_name": "not-a-version",
                "asset_name": "votustel-desktop_x_all.deb",
                "asset_url": "https://example.invalid/a.deb",
                "sha256": EXPECTED_SHA,
            }
        ),
        encoding="utf-8",
    )
    assert load_pending_update() is None
    assert has_pending_update() is False
    assert discard_invalid_pending_update() is True
    assert not pending_update_path().exists()

    save_pending_update(_release())
    assert discard_invalid_pending_update() is False
    assert has_pending_update() is True


def test_resume_pending_removes_its_temp_dir_on_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    save_pending_update(_release(), reason="download_interrupted")
    created = tmp_path / "created-resume-dir"

    def fake_mkdtemp(prefix=""):
        created.mkdir(parents=True, exist_ok=True)
        return str(created)

    monkeypatch.setattr(core.tempfile, "mkdtemp", fake_mkdtemp)

    def offline(url, dest):
        raise DownloadError("Could not download the update: offline")

    result = resume_pending_update(downloader=offline)
    assert result.network_error is True
    assert result.verified is False
    assert not created.exists(), "failed resume must not leak its temp directory"
    assert has_pending_update() is True

    def tampered(url, dest):
        dest.write_bytes(b"wrong payload")

    mismatch = resume_pending_update(downloader=tampered)
    assert mismatch.checksum_mismatch is True
    assert not created.exists()


def test_pending_update_rejects_unsafe_or_missing_checksum(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    with pytest.raises(UpdateError):
        save_pending_update(_release(checksum=None))
    with pytest.raises(UpdateError):
        save_pending_update(_release(checksum="not-a-sha"))
    assert not pending_update_path().exists()


def test_resume_pending_verifies_sha256_and_stops_before_install(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    save_pending_update(_release(), reason="download_interrupted", source="GitHub releases feed")
    calls = []

    def downloader(url, dest):
        calls.append(url)
        dest.write_bytes(DEB_BYTES)

    result = resume_pending_update(downloader=downloader, temp_dir=tmp_path / "dl")
    assert result.pending is not None
    assert result.verified is True
    assert result.network_error is False
    assert result.checksum_mismatch is False
    assert result.deb_path == tmp_path / "dl" / "votustel-desktop_1.2.0_all.deb"
    assert result.deb_path.read_bytes() == DEB_BYTES
    assert "SHA-256 verified" in result.message
    assert "Install update" in result.message
    assert calls == [
        "https://example.invalid/download/votustel-desktop_1.2.0_all.deb"
    ]
    # Resume never installs and never clears the queue; Install or Dismiss does.
    assert has_pending_update() is True

    assert clear_pending_update() is True
    empty = resume_pending_update(downloader=downloader, temp_dir=tmp_path / "dl2")
    assert empty.pending is None
    assert empty.verified is False
    assert empty.deb_path is None


def test_resume_pending_handles_network_drop_and_checksum_mismatch(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    save_pending_update(_release(), reason="download_interrupted")

    def offline(url, dest):
        raise DownloadError("Could not download the update: Network is unreachable")

    dropped = resume_pending_update(downloader=offline, temp_dir=tmp_path / "dl-offline")
    assert dropped.pending is not None
    assert dropped.verified is False
    assert dropped.network_error is True
    assert dropped.checksum_mismatch is False
    assert dropped.deb_path is None
    assert "Network is unreachable" in dropped.message
    assert has_pending_update() is True

    def tampered(url, dest):
        dest.write_bytes(b"tampered payload")

    mismatch = resume_pending_update(downloader=tampered, temp_dir=tmp_path / "dl-bad")
    assert mismatch.verified is False
    assert mismatch.checksum_mismatch is True
    assert mismatch.network_error is False
    assert mismatch.deb_path is None
    assert "SHA-256 mismatch" in mismatch.message
    assert not (tmp_path / "dl-bad" / "votustel-desktop_1.2.0_all.deb").exists()
    assert not (tmp_path / "dl-bad" / "votustel-desktop_1.2.0_all.deb.part").exists()
    assert has_pending_update() is True


# ---------------------------------------------------------------------------
# SHA-256 verification before Install
# ---------------------------------------------------------------------------


def test_verify_deb_sha256_and_install_verified_update_blocks_bad_hash(tmp_path):
    deb = tmp_path / "votustel-desktop_1.2.0_all.deb"
    deb.write_bytes(DEB_BYTES)
    assert verify_deb_sha256(deb, EXPECTED_SHA) is True
    assert verify_deb_sha256(deb, "f" * 64) is False
    with pytest.raises(UpdateError):
        verify_deb_sha256(deb, "not-a-checksum")
    with pytest.raises(UpdateError):
        verify_deb_sha256(tmp_path / "missing.deb", EXPECTED_SHA)

    calls = []

    def runner(command, **kwargs):
        calls.append(list(command))
        return _Proc(0)

    refused = install_verified_update(deb, "0" * 64, runner=runner)
    assert refused.ok is False
    assert refused.returncode != 0
    assert "SHA-256 mismatch" in refused.message
    assert "not installed" in refused.message
    assert calls == [], "the installer must never start before the SHA-256 check passes"

    ok = install_verified_update(deb, EXPECTED_SHA, runner=runner)
    assert ok.ok is True
    assert len(calls) == 1
    command = calls[0]
    assert command[-1] == str(deb.resolve())
    assert "install" in command
    assert "dist-upgrade" not in command and "upgrade" not in command
    assert all("ubuntu" not in part.lower() for part in command)


def test_install_verified_update_refuses_when_deb_is_missing(tmp_path):
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        return _Proc(0)

    result = install_verified_update(tmp_path / "gone.deb", EXPECTED_SHA, runner=runner)
    assert result.ok is False
    assert calls == []


# ---------------------------------------------------------------------------
# Login autostart helper and NetworkManager dispatcher: early exit, no daemon
# ---------------------------------------------------------------------------


def _script_env(tmp_path, **extra):
    env = os.environ.copy()
    env["HOME"] = str(tmp_path / "home")
    env.pop("XDG_CONFIG_HOME", None)
    env["MARKER"] = str(tmp_path / "marker.txt")
    env.update(extra)
    return env


def _marker_helper(tmp_path):
    marker = tmp_path / "marker.txt"
    helper = tmp_path / "fake-helper"
    helper.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$*" >> "$MARKER"\n'
        'printf "XDG=%s\\n" "${XDG_CONFIG_HOME:-}" >> "$MARKER"\n',
        encoding="utf-8",
    )
    helper.chmod(0o755)
    return marker, helper


def test_login_autostart_helper_exits_at_once_when_nothing_is_pending(tmp_path):
    helper_script = UPDATER_DIR / "votustel-updater-resume"
    assert helper_script.is_file()
    assert helper_script.stat().st_mode & stat.S_IXUSR
    assert helper_script.read_text(encoding="utf-8").startswith("#!/bin/sh")
    assert "exec " in helper_script.read_text(encoding="utf-8")
    assert "--resume-pending" in helper_script.read_text(encoding="utf-8")

    marker, fake = _marker_helper(tmp_path)
    (tmp_path / "home").mkdir()
    env = _script_env(tmp_path, VOTUSTEL_UPDATER_BIN=str(fake))
    empty = subprocess.run(
        [str(helper_script)], env=env, capture_output=True, text=True, check=False
    )
    assert empty.returncode == 0, empty.stderr
    assert empty.stdout == ""
    assert not marker.exists(), "helper must exit before starting the updater"

    pending = tmp_path / "home" / ".config" / "votustel" / "pending_update.json"
    pending.parent.mkdir(parents=True)
    pending.write_text("{}", encoding="utf-8")
    resumed = subprocess.run(
        [str(helper_script)], env=env, capture_output=True, text=True, check=False
    )
    assert resumed.returncode == 0, resumed.stderr
    text = marker.read_text(encoding="utf-8")
    assert "--resume-pending" in text
    assert "XDG=" in text

    # XDG_CONFIG_HOME is honoured like the roaming state.
    marker.unlink()
    xdg_pending = tmp_path / "xdg" / "votustel" / "pending_update.json"
    xdg_pending.parent.mkdir(parents=True)
    xdg_pending.write_text("{}", encoding="utf-8")
    pending.unlink()
    env_xdg = _script_env(
        tmp_path, VOTUSTEL_UPDATER_BIN=str(fake), XDG_CONFIG_HOME=str(tmp_path / "xdg")
    )
    again = subprocess.run(
        [str(helper_script)], env=env_xdg, capture_output=True, text=True, check=False
    )
    assert again.returncode == 0, again.stderr
    assert "--resume-pending" in marker.read_text(encoding="utf-8")


def test_autostart_desktop_entry_is_small_hidden_and_points_at_helper():
    path = UPDATER_DIR / "votustel-updater-resume.desktop"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "[Desktop Entry]"
    fields = dict(line.split("=", 1) for line in lines[1:] if "=" in line)
    assert fields["Type"] == "Application"
    assert fields["Exec"] == "/usr/libexec/votustel-updater-resume"
    assert fields["Terminal"] == "false"
    assert fields["NoDisplay"] == "true"
    assert fields["X-GNOME-Autostart-enabled"] == "true"
    assert fields["Icon"] == "org.votustel.Updater"


def test_dispatcher_hook_exits_early_and_resumes_only_on_reconnect(tmp_path):
    dispatcher = UPDATER_DIR / "90-votustel-updater-resume"
    assert dispatcher.is_file()
    assert dispatcher.stat().st_mode & stat.S_IXUSR
    source = dispatcher.read_text(encoding="utf-8")
    assert source.startswith("#!/bin/sh")
    assert "/etc/NetworkManager/dispatcher.d" not in source  # no hardcoded self-path
    assert "pending_update.json" in source
    assert "exit 0" in source

    marker, fake = _marker_helper(tmp_path)
    env = _script_env(
        tmp_path,
        VOTUSTEL_UPDATER_PENDING_GLOB=str(tmp_path / "none" / "pending_update.json"),
        VOTUSTEL_UPDATER_RESUME_HELPER=str(fake),
    )
    idle = subprocess.run(
        [str(dispatcher), "eth0", "up"], env=env, capture_output=True, text=True, check=False
    )
    assert idle.returncode == 0, idle.stderr
    assert not marker.exists(), "dispatcher must exit at once with nothing pending"

    pending = tmp_path / "home" / "user" / ".config" / "votustel" / "pending_update.json"
    pending.parent.mkdir(parents=True)
    pending.write_text("{}", encoding="utf-8")
    env["VOTUSTEL_UPDATER_PENDING_GLOB"] = str(pending)

    ignored = subprocess.run(
        [str(dispatcher), "eth0", "down"], env=env, capture_output=True, text=True, check=False
    )
    assert ignored.returncode == 0, ignored.stderr
    assert not marker.exists(), "only reconnect actions may resume a queued update"

    resumed = subprocess.run(
        [str(dispatcher), "eth0", "up"], env=env, capture_output=True, text=True, check=False
    )
    assert resumed.returncode == 0, resumed.stderr
    text = marker.read_text(encoding="utf-8")
    assert "XDG=" in text
    assert str(pending.parent.parent) in text

    # A second reconnect action also triggers the one-shot helper, then exits.
    for action in ("dhcp4-change", "connectivity-change"):
        marker.unlink()
        result = subprocess.run(
            [str(dispatcher), "wlan0", action],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert marker.exists()


# ---------------------------------------------------------------------------
# Source, packaging and metadata contracts
# ---------------------------------------------------------------------------


def test_smart_updater_ui_source_contract():
    app_source = (UPDATER_DIR / "votustel_updater" / "app.py").read_text(encoding="utf-8")
    core_source = (UPDATER_DIR / "votustel_updater" / "core.py").read_text(encoding="utf-8")
    drivers_source = (UPDATER_DIR / "votustel_updater" / "drivers.py").read_text(
        encoding="utf-8"
    )
    assert RESUME_MESSAGE == "Signal restored — resuming queued update"
    for text in (
        "Uncheck Drivers",
        "Install update",
        "Dismiss",
        "RESUME_MESSAGE",
        "Check for updates",
        "No background service",
        "MODE_LABELS",
        "brand_question",
        "check_ubuntu_security_updates",
        "decide_app_update_check",
        "record_check_time",
        "iso_age_reminder",
        "dismiss_iso_reminder",
        "resume_pending_update",
        "install_verified_update",
        "save_pending_update",
        "clear_pending_update",
        "detect_chassis",
        "detect_internal_hardware",
        "uncheck_all_optional",
        "save_peripheral_answer",
        "parse_cli_options",
        "vt-banner-warning",
        "discard_invalid_pending_update",
        "request_pending_resume",
        "self._options.resume_pending",
        "has_security_updates",
        "security_alert_message(status)",
        "self._security_box.set_visible(True)",
    ):
        assert text in app_source, f"app.py must include {text!r}"
    for text in (
        "Signal restored — resuming queued update",
        "never installs Ubuntu packages",
        "ROUTINE_UPDATE_INTERVAL_DAYS = 14",
        "ISO_AGE_REMINDER_DAYS = 180",
        "--force-laptop",
        "--force-desktop",
        "--resume-pending",
        "pending_update.json",
        "updater.json",
        "Do you own a device from",
    ):
        haystack = core_source if "Do you own a device from" not in text else drivers_source
        assert text in haystack, f"missing {text!r}"
    assert "Do you own a device from {brand}?" in drivers_source


def test_smart_updater_docs_cover_new_behaviour():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Smart Anti-Bloat Updater" in readme
    for text in (
        "14 days",
        "180 days",
        "updater.json",
        "pending_update.json",
        "Signal restored — resuming queued update",
        "Do you own a device from [Brand Name]?",
        "Uncheck Drivers",
        "--force-laptop",
        "--force-desktop",
        "never installs Ubuntu packages",
        "/etc/votustel-release",
        "/etc/NetworkManager/dispatcher.d/90-votustel-updater-resume",
        "votustel-updater-resume.desktop",
    ):
        assert text in readme, f"README.md must mention {text!r}"

    updater_readme = (UPDATER_DIR / "README.md").read_text(encoding="utf-8")
    assert "no background service" in updater_readme.lower()
    for text in (
        "Smart Anti-Bloat Updater",
        "14 days",
        "180 days",
        "--force-laptop",
        "--force-desktop",
        "--resume-pending",
        "Uncheck Drivers",
        "Do you own a device from",
        "pending_update.json",
        "Signal restored — resuming queued update",
        "install_verified_update",
        "/etc/votustel-release",
        "NetworkManager dispatcher",
    ):
        assert text in updater_readme, f"updater/README.md must mention {text!r}"

    architecture = (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")
    for text in (
        "drivers.py",
        "ROUTINE_UPDATE_INTERVAL_DAYS",
        "updater.json",
        "pending_update.json",
        "votustel-updater-resume",
        "90-votustel-updater-resume",
        "/etc/votustel-release",
        "apt-check",
        "Uncheck Drivers",
    ):
        assert text in architecture, f"docs/ARCHITECTURE.md must mention {text!r}"

    testing = (ROOT / "docs/TESTING.md").read_text(encoding="utf-8")
    for text in (
        "test_updater_smart.py",
        "NetworkManager dispatcher",
        "login autostart",
        "Uncheck Drivers",
    ):
        assert text in testing, f"docs/TESTING.md must mention {text!r}"


def test_smart_updater_scripts_are_installed_by_build_deb():
    build = (ROOT / "scripts/build-deb.sh").read_text(encoding="utf-8")
    for module in ("__init__.py", "core.py", "drivers.py", "app.py", "__main__.py"):
        assert module in build
    for needle in (
        "updater/votustel-updater-resume",
        "/usr/libexec/votustel-updater-resume",
        "updater/votustel-updater-resume.desktop",
        "etc/xdg/autostart/votustel-updater-resume.desktop",
        "updater/90-votustel-updater-resume",
        "etc/NetworkManager/dispatcher.d/90-votustel-updater-resume",
    ):
        assert needle in build, f"build-deb.sh must install {needle}"
    assert "install -m 0755" in build


def test_overlay_release_file_and_metainfo_bullets_cover_smart_updater():
    release = (ROOT / "config/overlay/etc/votustel-release").read_text(encoding="utf-8")
    assert 'BUILD_DATE="2026-12-27"' in release
    assert 'CODENAME="Global Roaming"' in release
    assert 'VERSION="1.1.0"' in release

    metainfo_files = [UPDATER_DIR / "org.votustel.Updater.metainfo.xml"] + sorted(
        (ROOT / "config" / "metainfo").glob("*.xml")
    )
    assert len(metainfo_files) == 5
    for path in metainfo_files:
        text = path.read_text(encoding="utf-8")
        assert "<ul>" in text and "<li>" in text, path
        assert ("14-day" in text or "14 days" in text) and "paced" in text, path
        assert "Ubuntu security" in text, path
        assert "Uncheck Drivers" in text, path
        assert "background daemon" in text, path
        assert "SHA-256" in text, path

    desktop_control = (ROOT / "packages/votustel-desktop/DEBIAN/control").read_text(
        encoding="utf-8"
    )
    updater_control = (ROOT / "packages/votustel-updater/DEBIAN/control").read_text(
        encoding="utf-8"
    )
    for control in (desktop_control, updater_control):
        flat = " ".join(control.split())
        assert "Version: 1.1.0" in control
        assert "14 days" in flat
        assert "180 days" in flat
        assert "never installs Ubuntu packages" in flat
        assert "Uncheck Drivers" in flat
        assert "background daemon" in flat
    assert "no background service" in updater_control.lower()
    assert "Smart Anti-Bloat" in desktop_control or "smart anti-bloat" in desktop_control

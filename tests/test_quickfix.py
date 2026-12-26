"""Tests for the VOTUSTEL Quick Fix core and static app contract."""

from __future__ import annotations

from pathlib import Path

from votustel_core.netstate import InterfaceInfo, RealNetworkState, WifiInfo
from votustel_core.quickfix import (
    collect_dns_servers,
    collect_quickfix_state,
    parse_nmcli_dns,
    parse_resolv_conf,
    parse_resolvectl_dns,
    probe_internet,
    restart_network_command,
)

ROOT = Path(__file__).resolve().parent.parent
FIXED_TIME = "2026-12-26T03:00:00+00:00"


def _real(
    *,
    summary: str = "connected",
    interfaces: list[InterfaceInfo] | None = None,
    default_interface: str | None = "enp0s3",
    gateway: str | None = "10.0.2.2",
    wifi: WifiInfo | None = None,
) -> RealNetworkState:
    return RealNetworkState(
        checked_at=FIXED_TIME,
        summary=summary,
        interfaces=interfaces
        if interfaces is not None
        else [
            InterfaceInfo(
                name="enp0s3",
                operstate="up",
                mac="52:54:00:12:34:56",
                ipv4=("10.0.2.15",),
                ipv6=(),
                is_wireless=wifi is not None,
                speed_mbps=1000,
            )
        ],
        default_interface=default_interface,
        gateway=gateway,
        wifi=wifi,
        nm_state="connected",
        nm_connectivity="full",
        notes=[],
    )


def _runner(mapping: dict[tuple[str, ...], str | None]):
    def runner(argv, _timeout):
        return mapping.get(tuple(argv))

    return runner


def test_dns_parsers_handle_resolved_nmcli_and_resolv_conf() -> None:
    resolved = (
        "Link 2 (enp0s3): 10.0.2.3 2001:4860:4860::8888\n"
        "Global: 127.0.0.53\n"
    )
    assert parse_resolvectl_dns(resolved) == ("10.0.2.3", "2001:4860:4860::8888")

    nmcli = (
        "IP4.DNS[1]:10.0.2.3\n"
        "IP4.ADDRESS[1]:10.0.2.15/24\n"
        "IP6.DNS[1]:2001:4860:4860::8888\n"
    )
    assert parse_nmcli_dns(nmcli) == ("10.0.2.3", "2001:4860:4860::8888")

    assert parse_resolv_conf("# comment\nnameserver 127.0.0.53\nnameserver 9.9.9.9\n") == ("9.9.9.9",)
    assert parse_resolv_conf("nameserver 127.0.0.53\n") == ("127.0.0.53 (local systemd-resolved stub)",)
    assert parse_resolv_conf("") == ()


def test_dns_collection_prefers_resolved_then_nmcli_then_resolv_conf() -> None:
    notes: list[str] = []
    runner = _runner({("resolvectl", "dns"): "Link 2 (enp0s3): 10.0.2.3\n"})
    assert collect_dns_servers(runner, lambda _path: None, notes) == ("10.0.2.3",)
    assert notes == []

    notes.clear()
    runner = _runner(
        {
            ("resolvectl", "dns"): "",
            ("nmcli", "-t", "-f", "IP4.DNS", "device", "show"): "IP4.DNS[1]:192.168.1.1\n",
        }
    )
    assert collect_dns_servers(runner, lambda _path: None, notes) == ("192.168.1.1",)
    assert notes == []

    notes.clear()
    runner = _runner({})
    assert collect_dns_servers(
        runner, lambda _path: "nameserver 1.1.1.1\n", notes
    ) == ("1.1.1.1",)
    assert notes == []

    notes.clear()
    assert collect_dns_servers(runner, lambda _path: None, notes) == ()
    assert any("DNS servers" in note for note in notes)


def test_collect_quickfix_state_reports_real_details_and_internet_yes() -> None:
    wifi = WifiInfo(
        ssid="VOTUSTEL-Lab",
        signal_percent=82,
        signal_dbm=-56,
        interface="wlp0s20f3",
    )
    real = _real(wifi=wifi)
    runner = _runner({("resolvectl", "dns"): "Link 2 (enp0s3): 10.0.2.3\n"})
    calls: list[tuple[tuple[str, int], float]] = []

    def connect(target, timeout):
        calls.append((target, timeout))
        return True

    state = collect_quickfix_state(real=real, runner=runner, connect=connect)
    assert state.checked_at == FIXED_TIME
    assert state.ip_label == "10.0.2.15 (enp0s3)"
    assert state.gateway_label == "10.0.2.2"
    assert state.dns_label == "10.0.2.3"
    assert state.wifi_name_label == '"VOTUSTEL-Lab" [wlp0s20f3]'
    assert state.wifi_signal_label == "82% (-56 dBm)"
    assert state.internet_answers is True
    assert state.internet_label == "Yes - TCP 1.1.1.1:443 answered"
    assert state.connection_label.startswith("Connected")
    assert calls == [(("1.1.1.1", 443), 1.5)]


def test_collect_quickfix_state_offline_reports_no_without_inventing() -> None:
    real = _real(
        summary="no-route",
        interfaces=[],
        default_interface=None,
        gateway=None,
    )
    runner = _runner({})
    seen: list[tuple[str, int]] = []

    def connect(target, _timeout):
        seen.append(target)
        raise OSError("Network is unreachable")

    state = collect_quickfix_state(
        real=real,
        runner=runner,
        read_text=lambda _path: "nameserver 127.0.0.53\n",
        connect=connect,
    )
    assert state.ip_label == "No IP address detected"
    assert state.gateway_label == "None detected"
    assert "local systemd-resolved stub" in state.dns_label
    assert state.wifi_name_label == "No active Wi-Fi connection"
    assert state.wifi_signal_label == "Not available (no active Wi-Fi)"
    assert state.internet_answers is False
    assert state.internet_label.startswith("No - No TCP answer from 1.1.1.1:443 or 8.8.8.8:53")
    assert seen == [("1.1.1.1", 443), ("8.8.8.8", 53)]
    assert any("DNS" in note for note in state.notes)


def test_probe_internet_falls_back_to_second_target() -> None:
    seen: list[tuple[str, int]] = []

    def connect(target, _timeout):
        seen.append(target)
        if target[0] == "1.1.1.1":
            raise OSError("blocked")
        return True

    result = probe_internet(connect)
    assert result.answers is True
    assert result.detail == "TCP 8.8.8.8:53 answered"
    assert seen == [("1.1.1.1", 443), ("8.8.8.8", 53)]


def test_wifi_signal_formats_partial_values() -> None:
    real = _real(wifi=WifiInfo(ssid="Cafe", signal_percent=None, signal_dbm=-61))
    state = collect_quickfix_state(real=real, runner=_runner({}), connect=lambda *_: True)
    assert state.wifi_signal_label == "-61 dBm"

    real = _real(wifi=WifiInfo(ssid="Cafe", signal_percent=70, signal_dbm=None))
    state = collect_quickfix_state(real=real, runner=_runner({}), connect=lambda *_: True)
    assert state.wifi_signal_label == "70%"

    real = _real(wifi=WifiInfo(ssid="Cafe", signal_percent=None, signal_dbm=None))
    state = collect_quickfix_state(real=real, runner=_runner({}), connect=lambda *_: True)
    assert state.wifi_signal_label == "Connected (signal not reported)"


def test_restart_command_uses_pkexec_and_systemd() -> None:
    command = restart_network_command()
    assert command == (
        "/usr/bin/pkexec",
        "/usr/bin/systemctl",
        "restart",
        "NetworkManager",
    )


def test_quickfix_app_and_assets_contract() -> None:
    desktop = (ROOT / "config/applications/org.votustel.QuickFix.desktop").read_text(encoding="utf-8")
    assert desktop.startswith("[Desktop Entry]\n")
    assert "Name=VOTUSTEL Quick Fix" in desktop
    assert "Exec=/usr/bin/votustel-quick-fix" in desktop
    assert "Icon=org.votustel.QuickFix" in desktop
    assert "Terminal=false" in desktop

    icon = ROOT / "branding/icons/org.votustel.QuickFix.svg"
    assert icon.is_file()
    text = icon.read_text(encoding="utf-8")
    assert text.startswith("<svg") and "</svg>" in text
    assert "#2dd4bf" in text and "#f6b84b" in text

    launcher = ROOT / "bin/votustel-quick-fix"
    assert launcher.is_file() and launcher.stat().st_mode & 0o111
    assert "from votustel_quick_fix.app import main" in launcher.read_text(encoding="utf-8")

    app_source = (ROOT / "apps/votustel_quick_fix/app.py").read_text(encoding="utf-8")
    for text_piece in (
        "REAL NETWORK DETAILS",
        "Real network details",
        "Display only",
        "DISPLAY ONLY",
        "Refresh",
        "Restart network",
        "collect_quickfix_state",
        "restart_network_command",
    ):
        assert text_piece in app_source
    compile(app_source, str(ROOT / "apps/votustel_quick_fix/app.py"), "exec")
    compile(
        (ROOT / "apps/votustel_core/quickfix.py").read_text(encoding="utf-8"),
        str(ROOT / "apps/votustel_core/quickfix.py"),
        "exec",
    )

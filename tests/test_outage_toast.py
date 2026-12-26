"""Tests for simulated outage reports and satirical notifications."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from votustel_core import toast as toast_module
from votustel_core.netstate import InterfaceInfo, RealNetworkState, WifiInfo
from votustel_core.outage import (
    BOARD_NOTICE,
    board_lines,
    build_report,
    list_reports,
    outage_board,
    write_report,
)
from votustel_core.paths import load_saved_simulated_state, save_simulated_state
from votustel_core.simulated import simulate_state
from votustel_core.toast import (
    FOOTER,
    SUMMARY_PREFIX,
    plan_toast,
    run_toast,
)


def _real_state():
    return RealNetworkState(
        checked_at="2026-05-01T09:30:00+00:00",
        summary="route-only",
        interfaces=[
            InterfaceInfo("enp0s3", "up", "08:00:27:aa:bb:cc", ("192.168.1.20",), (), False, 1000),
            InterfaceInfo("wlan0", "up", "aa:bb:cc:dd:ee:ff", (), (), True),
        ],
        default_interface="enp0s3",
        gateway="192.168.1.1",
        wifi=WifiInfo(ssid="TestNet", signal_percent=72, signal_dbm=-51, interface="wlan0"),
    )


def test_outage_board_is_fictional_and_seeded():
    a = outage_board(seed=5)
    b = outage_board(seed=5)
    c = outage_board(seed=6)
    assert a == b
    assert a != c
    assert len(a) == 5
    for incident in a:
        assert incident.simulated is True
        assert incident.reference.startswith("SIM-INC-")
        assert "(simulated)" in incident.title
        assert "fictional" in incident.detail.lower() or "imaginary" in incident.detail.lower() or "simulated" in incident.detail.lower()
        assert "SIMULATED" in incident.notice
    text = "\n".join(board_lines(a))
    assert "SIM-INC-" in text
    assert "PTY LTD" not in text.upper()
    assert "SIMULATED OUTAGE BOARD" in BOARD_NOTICE


def test_report_separates_simulation_from_real_connection(tmp_path: Path):
    real = _real_state()
    sim = simulate_state("no_signal", day="2026-05-01")
    fixed_now = datetime(2026, 5, 1, 9, 31, tzinfo=timezone.utc)
    text = build_report(real, sim, note="The fictional bars vanished after lunch.", now=fixed_now)
    assert text.startswith("# VOTUSTEL Outage Report (SIMULATED)")
    assert "not a real outage report" in text
    assert "## Simulated VOTUSTEL status" in text
    assert "No signal [SIMULATED]" in text
    assert sim.reference in text
    assert "## Real connection observed on this computer" in text
    assert "Interface and default route present" in text
    assert "| enp0s3 | up | no | 192.168.1.20 | 08:00:27:aa:bb:cc |" in text
    assert 'SSID "TestNet", signal 72% (-51 dBm)' in text
    assert "The fictional bars vanished after lunch." in text
    assert text.index("## Simulated VOTUSTEL status") < text.index("## Real connection observed")

    path = write_report(real, sim, note="first", directory=tmp_path, now=fixed_now)
    second = write_report(real, sim, note="second", directory=tmp_path, now=fixed_now)
    assert path.exists() and second.exists()
    assert path != second
    assert second.name.endswith("-2.md")
    assert "second" in second.read_text(encoding="utf-8")
    assert list_reports(tmp_path) == sorted([path, second])
    assert list_reports(tmp_path / "missing") == []


def test_saved_simulated_state_round_trip(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert load_saved_simulated_state() == "connected"
    save_simulated_state("unexpected-outage")
    assert load_saved_simulated_state() == "outage"
    with pytest.raises(ValueError):
        save_simulated_state("real-outage")
    # Bad JSON must fall back to the default, not crash the app.
    (tmp_path / "config" / "votustel" / "state.json").write_text("{not json", encoding="utf-8")
    assert load_saved_simulated_state() == "connected"


def test_toast_plan_is_low_urgency_and_clearly_satirical():
    plan = plan_toast(date(2026, 5, 1))
    assert plan.summary.startswith("Satire: VOTUSTEL")
    assert SUMMARY_PREFIX in plan.summary
    assert plan.urgency == "low"
    assert plan.expire_ms <= 10_000
    assert plan.body.endswith(FOOTER)
    assert plan.simulated is True
    assert plan_toast(date(2026, 5, 1)) == plan
    assert plan_toast(date(2026, 5, 2)) != plan


def test_daily_login_toast_dedupes_and_dry_run_does_not_mark(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    sent: list = []
    monkeypatch.setattr(toast_module.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(toast_module, "send_toast", lambda plan: sent.append(plan) or True)

    status, plan = run_toast(login=True, dry_run=True, day=date(2026, 5, 1))
    assert status == "dry-run"
    assert sent == []
    assert toast_module.last_shown_date() is None

    status, _ = run_toast(login=True, day=date(2026, 5, 1))
    assert status == "sent"
    assert len(sent) == 1
    assert toast_module.last_shown_date() == "2026-05-01"

    status, _ = run_toast(login=True, day=date(2026, 5, 1))
    assert status == "already-shown"
    assert len(sent) == 1

    status, _ = run_toast(login=True, day=date(2026, 5, 2))
    assert status == "sent"
    assert len(sent) == 2
    assert toast_module.last_shown_date() == "2026-05-02"


def test_toast_reports_missing_notify_send(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(toast_module, "send_toast", lambda plan: False)
    monkeypatch.setattr(toast_module.shutil, "which", lambda name: None)
    status, _ = run_toast(day=date(2026, 5, 3))
    assert status == "notify-send-missing"

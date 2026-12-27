"""End-to-end tests for the installed command names via subprocess."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin"


def _env(tmp_path: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "HOME": str(tmp_path / "home"),
            "XDG_CONFIG_HOME": str(tmp_path / "config"),
            "XDG_STATE_HOME": str(tmp_path / "state"),
            "NO_COLOR": "1",
            "LC_ALL": "C.UTF-8",
        }
    )
    if extra:
        env.update(extra)
    return env


def run_cli(tmp_path: Path, name: str, *args: str, env_extra: dict[str, str] | None = None):
    env = _env(tmp_path, env_extra)
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [sys.executable, str(BIN / name), *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_all_command_help_and_launcher_help(tmp_path: Path):
    for name in (
        "votustel-status",
        "votustel-support",
        "votustel-signal",
        "votustel-outage",
        "votustel-speedtest",
        "votustel-toast",
        "votustel-about",
    ):
        proc = run_cli(tmp_path, name, "--help")
        assert proc.returncode == 0, (name, proc.stderr)
        assert "usage:" in proc.stdout.lower()
    proc = run_cli(tmp_path, "votustel", "--help")
    assert proc.returncode == 0
    for command in ("status", "support", "signal", "outage", "speedtest", "toast", "about"):
        assert command in proc.stdout
    proc = run_cli(tmp_path, "votustel", "--version")
    assert proc.returncode == 0
    assert 'VOTUSTEL Linux 1.1.0 "Global Roaming"' in proc.stdout


def test_status_json_saves_state_and_launcher_reuses_it(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-status", "--state", "no-signal", "--save", "--json")
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["tool"] == "votustel-status"
    assert payload["simulated"] is True
    assert payload["simulated_status"]["key"] == "no_signal"
    assert payload["simulated_status"]["simulated"] is True
    assert "SIMULATED" in payload["simulated_status"]["notice"]
    assert payload["real"]["simulated"] is False
    assert payload["real"]["summary"] in {
        "connected",
        "limited",
        "no-internet",
        "route-only",
        "no-route",
        "unknown",
    }
    assert (tmp_path / "config" / "votustel" / "state.json").exists()

    proc2 = run_cli(tmp_path, "votustel", "status", "--json")
    assert proc2.returncode == 0
    payload2 = json.loads(proc2.stdout)
    assert payload2["simulated_status"]["key"] == "no_signal"

    # A selected state without --save does not overwrite the saved one.
    proc3 = run_cli(tmp_path, "votustel-status", "--state", "outage", "--json")
    assert json.loads(proc3.stdout)["simulated_status"]["key"] == "outage"
    proc4 = run_cli(tmp_path, "votustel-status", "--json")
    assert json.loads(proc4.stdout)["simulated_status"]["key"] == "no_signal"


def test_status_text_keeps_simulated_and_real_sections_distinct(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-status", "--state", "maintenance")
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout
    assert "REAL CONNECTION (read from this computer)" in out
    assert "SIMULATED VOTUSTEL STATUS - not your real connection" in out
    assert "Maintenance in progress [SIMULATED]" in out
    assert "does not describe or change your real network" in out
    assert out.index("REAL CONNECTION") < out.index("SIMULATED VOTUSTEL STATUS")
    # No ANSI escapes in a pipe.
    assert "\033[" not in out


def test_status_save_without_state_is_an_error(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-status", "--save")
    assert proc.returncode == 2
    assert "--save needs --state" in proc.stderr
    proc = run_cli(tmp_path, "votustel-status", "--state", "not-a-state")
    assert proc.returncode == 2
    assert "unknown state" in proc.stderr


def test_support_cli_json_actions_and_seed(tmp_path: Path):
    overview = run_cli(tmp_path, "votustel-support", "--json")
    assert overview.returncode == 0
    data = json.loads(overview.stdout)
    assert data["simulated"] is True
    assert "SATIRE" in data["notice"]
    assert len(data["queues"]) == 5

    join1 = run_cli(tmp_path, "votustel-support", "--join", "outages", "--seed", "7", "--json")
    join2 = run_cli(tmp_path, "votustel-support", "--join", "outages", "--seed", "7", "--json")
    assert join1.returncode == 0 and join2.returncode == 0
    ticket = json.loads(join1.stdout)["ticket"]
    ticket2 = json.loads(join2.stdout)["ticket"]
    # Everything except the real timestamp must repeat for the same seed.
    assert {k: v for k, v in ticket.items() if k != "joined_at"} == {
        k: v for k, v in ticket2.items() if k != "joined_at"
    }
    assert ticket["reference"].startswith("SIM-Q-OUT-")
    assert ticket["simulated"] is True

    reply = run_cli(tmp_path, "votustel-support", "--message", "I want to cancel", "--seed", "3", "--json")
    reply_data = json.loads(reply.stdout)
    assert "Fictional automated reply" in reply_data["reply"]
    assert "real support agent" in reply_data["reply"]

    plan = run_cli(tmp_path, "votustel-support", "--troubleshoot", "no-internet", "--json")
    plan_data = json.loads(plan.stdout)["plan"]
    assert plan_data["simulated"] is True
    assert len(plan_data["steps"]) >= 5

    bad = run_cli(tmp_path, "votustel-support", "--troubleshoot", "real-problem", "--json")
    assert bad.returncode == 2
    assert "Unknown issue" in bad.stderr

    both = run_cli(tmp_path, "votustel-support", "--join", "outages", "--message", "hi")
    assert both.returncode == 2
    assert "one action at a time" in both.stderr


def test_support_cli_text_and_interactive_chat(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-support", "--troubleshoot", "bill-shock", "--seed", "2")
    assert proc.returncode == 0
    assert "SATIRE ONLY" in proc.stdout
    assert "The Fictional Bill Calming Assistant" in proc.stdout
    proc = run_cli(tmp_path, "votustel-support", "--join", "billing", "--seed", "2")
    assert "Joined fictional queue" in proc.stdout
    assert "high call volumes" in proc.stdout

    env = _env(tmp_path)
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    chat = subprocess.run(
        [sys.executable, str(BIN / "votustel-support"), "--chat", "--seed", "4"],
        cwd=str(ROOT),
        env=env,
        input="hello\nmy internet is down\nquit\n",
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert chat.returncode == 0, chat.stderr
    assert "SATIRE ONLY" in chat.stdout
    assert "Leaving" not in chat.stdout
    assert "Thank you for choosing VOTUSTEL" in chat.stdout
    assert "Fictional automated reply" in chat.stdout


def test_signal_cli_json_is_real_only(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-signal", "--json")
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["tool"] == "votustel-signal"
    assert data["simulated"] is False
    assert isinstance(data["readings"], list)
    for reading in data["readings"]:
        assert reading["simulated"] is False
        assert reading["kind"] in {"wifi", "ethernet", "mobile"}
    text = run_cli(tmp_path, "votustel-signal")
    assert text.returncode == 0
    assert "real data only" in text.stdout.lower() or "real data only" in text.stdout


def test_outage_report_and_listing(tmp_path: Path):
    proc = run_cli(
        tmp_path,
        "votustel-outage",
        "--report",
        "--state",
        "outage",
        "--note",
        "A fictional cable looked tired.",
        "--json",
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    report_path = Path(data["report_path"])
    assert report_path.exists()
    assert report_path.is_relative_to(tmp_path / "state" / "votustel" / "reports")
    text = report_path.read_text(encoding="utf-8")
    assert "# VOTUSTEL Outage Report (SIMULATED)" in text
    assert "Unexpected outage [SIMULATED]" in text
    assert "A fictional cable looked tired." in text
    assert "## Real connection observed on this computer" in text
    assert str(report_path) == data["report_path"]

    listing = run_cli(tmp_path, "votustel-outage", "--list", "--json")
    assert listing.returncode == 0
    listed = json.loads(listing.stdout)
    assert listed["reports"] == [str(report_path)]

    empty = run_cli(tmp_path, "votustel-outage", "--list")
    assert empty.returncode == 0
    assert "Local VOTUSTEL outage reports" in empty.stdout


def test_outage_board_json(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-outage", "--seed", "12", "--json")
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["simulated"] is True
    assert "SIMULATED OUTAGE BOARD" in data["notice"]
    assert len(data["incidents"]) == 5
    assert all(item["simulated"] is True for item in data["incidents"])
    again = run_cli(tmp_path, "votustel-outage", "--seed", "12", "--json")
    assert json.loads(again.stdout) == data


def test_outage_report_uses_saved_state_by_default(tmp_path: Path):
    run_cli(tmp_path, "votustel-status", "--state", "limited", "--save")
    proc = run_cli(tmp_path, "votustel-outage", "--report", "--json")
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["simulated_status"]["key"] == "limited"
    assert "Limited connectivity [SIMULATED]" in Path(data["report_path"]).read_text(encoding="utf-8")


def test_toast_cli_dry_run_and_daily_dedupe_with_fake_notify_send(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-toast", "--login", "--dry-run", "--json")
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["status"] == "dry-run"
    assert data["summary"].startswith("Satire: VOTUSTEL")
    assert data["body"].endswith("Real system alerts are not affected.")
    assert data["urgency"] == "low"

    fakebin = tmp_path / "fakebin"
    fakebin.mkdir()
    log = tmp_path / "notify.log"
    fake = fakebin / "notify-send"
    fake.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" >> {log}\nexit 0\n", encoding="utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    path = f"{fakebin}:{os.environ.get('PATH', '')}"

    first = run_cli(tmp_path, "votustel-toast", "--login", "--json", env_extra={"PATH": path})
    assert first.returncode == 0, first.stderr
    assert json.loads(first.stdout)["status"] == "sent"
    assert log.exists()
    sent_args = log.read_text(encoding="utf-8")
    assert "--urgency=low" in sent_args
    assert "Satire: VOTUSTEL" in sent_args
    assert "Fictional notice. Real system alerts are not affected." in sent_args

    second = run_cli(tmp_path, "votustel-toast", "--login", "--json", env_extra={"PATH": path})
    assert json.loads(second.stdout)["status"] == "already-shown"
    assert log.read_text(encoding="utf-8") == sent_args  # no second notification

    forced = run_cli(tmp_path, "votustel-toast", "--login", "--force", "--json", env_extra={"PATH": path})
    assert json.loads(forced.stdout)["status"] == "sent"
    assert log.read_text(encoding="utf-8").count("Satire: VOTUSTEL") == 2


def test_speedtest_failure_is_honest_and_invents_nothing(tmp_path: Path):
    proc = run_cli(
        tmp_path,
        "votustel-speedtest",
        "--server",
        "http://127.0.0.1:1",
        "--download-bytes",
        "1000",
        "--upload-bytes",
        "1000",
        "--latency-samples",
        "1",
        "--json",
        "--quiet",
    )
    assert proc.returncode == 1
    data = json.loads(proc.stdout)
    assert data["ok"] is False
    assert data["simulated"] is False
    assert "result" not in data
    assert "No result was invented" in data["notice"]
    assert "failed" in data["error"].lower()


def test_about_cli(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-about", "--json")
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["name"] == "VOTUSTEL Linux"
    assert data["codename"] == "Global Roaming"
    assert data["version"] == "1.1.0"
    assert "not affiliated" in data["disclaimer"]
    assert "any real-world telecommunications provider anywhere in the world" in data["disclaimer"]
    assert "Vodafone, Optus and Telstra" in data["disclaimer"]
    assert "AT&T" in data["disclaimer"]
    assert "NBN" not in data["disclaimer"]
    assert "Ubuntu 24.04 LTS" in data["base"]
    assert "permission" in data["data_safety_note"]


def test_status_roaming_default_status_and_config_path(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-status", "--json")
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    roaming = data["roaming"]
    assert roaming["simulated"] is True
    assert roaming["carrier"] == "VOTUSTEL (No Signal)"
    assert roaming["us_roaming_active"] is False
    assert roaming["cooldown_active"] is False
    assert roaming["cooldown_until"] is None
    assert roaming["label"] == "VOTUSTEL (No Signal) (Simulated)"
    assert "(Simulated)" in roaming["notice"]
    assert roaming["config_path"] == str(tmp_path / "config" / "votustel" / "roaming.json")
    assert not (tmp_path / "config" / "votustel" / "roaming.json").exists()

    shown = run_cli(tmp_path, "votustel-status", "--roaming-status", "--json")
    assert shown.returncode == 0, shown.stderr
    shown_data = json.loads(shown.stdout)
    assert shown_data["tool"] == "votustel-status"
    assert shown_data["simulated"] is True
    assert shown_data["roaming"]["carrier"] == "VOTUSTEL (No Signal)"
    assert shown_data["roaming"]["simulated"] is True

    text = run_cli(tmp_path, "votustel-status", "--roaming-status")
    assert text.returncode == 0
    out = text.stdout
    assert "US Roaming status (Simulated)" in out
    assert "VOTUSTEL (No Signal) (Simulated)" in out
    assert "Off (Simulated)" in out
    assert "Cooldown" in out
    assert "Cooldown          : None (Simulated)" in out
    assert "Cooldown ends     : Not on cooldown (Simulated)" in out
    assert str(tmp_path / "config" / "votustel" / "roaming.json") in out

    default_text = run_cli(tmp_path, "votustel-status")
    assert default_text.returncode == 0
    assert "Carrier     : VOTUSTEL (No Signal) (Simulated)" in default_text.stdout
    assert "US Roaming  : Off (Simulated)" in default_text.stdout


def test_status_roaming_cli_tariff_dialog_accept_and_persist(tmp_path: Path):
    dialog = run_cli(tmp_path, "votustel-status", "--us-roaming")
    assert dialog.returncode == 0, dialog.stderr
    out = dialog.stdout
    assert "(Simulated)" in out
    assert "US Roaming: America's Terrible & Trusted Telco (AT&TT)" in out
    assert (
        "Signal: 1 Bar (5G E-ish) | Roaming Tariff: 400% Extra Data Tax. "
        "Accept tariffs to continue roaming?"
    ) in out
    assert "Accept Tariffs" in out and "Decline Tariffs" in out
    assert "Nothing changed" in out
    config = tmp_path / "config" / "votustel" / "roaming.json"
    assert not config.exists()

    dialog_json = json.loads(run_cli(tmp_path, "votustel-status", "--us-roaming", "--json").stdout)
    assert dialog_json["allowed"] is True
    assert dialog_json["tariff_dialog"]["header"] == (
        "US Roaming: America's Terrible & Trusted Telco (AT&TT)"
    )
    assert dialog_json["tariff_dialog"]["buttons"] == ["Accept Tariffs", "Decline Tariffs"]
    assert dialog_json["tariff_dialog"]["simulated"] is True
    assert "(Simulated)" in dialog_json["tariff_dialog"]["title"]

    accepted = run_cli(tmp_path, "votustel-status", "--us-roaming", "--accept-tariffs", "--json")
    assert accepted.returncode == 0, accepted.stderr
    accepted_data = json.loads(accepted.stdout)
    assert accepted_data["accepted"] is True
    assert accepted_data["roaming"]["carrier"] == "AT&TT (US Roaming)"
    assert accepted_data["roaming"]["us_roaming_active"] is True
    assert accepted_data["roaming"]["label"] == "AT&TT (US Roaming) (Simulated)"
    assert accepted_data["roaming"]["simulated"] is True
    assert config.exists()
    stored = json.loads(config.read_text(encoding="utf-8"))
    assert stored["carrier"] == "AT&TT (US Roaming)"
    assert stored["us_roaming"] is True
    assert stored["simulated"] is True

    status = json.loads(run_cli(tmp_path, "votustel-status", "--json").stdout)
    assert status["roaming"]["carrier"] == "AT&TT (US Roaming)"
    text = run_cli(tmp_path, "votustel-status")
    assert "AT&TT (US Roaming) (Simulated)" in text.stdout
    assert "US Roaming  : On (Simulated)" in text.stdout


def test_status_roaming_cli_decline_cooldown_and_reset(tmp_path: Path):
    config = tmp_path / "config" / "votustel" / "roaming.json"
    declined = run_cli(tmp_path, "votustel-status", "--us-roaming", "--decline-tariffs")
    assert declined.returncode == 0, declined.stderr
    assert (
        "Deported from US Roaming — Returning to VOTUSTEL (No Signal) for 24 hours"
        in declined.stdout
    )
    assert "VOTUSTEL (No Signal) (Simulated)" in declined.stdout
    assert "Cooldown" in declined.stdout
    stored = json.loads(config.read_text(encoding="utf-8"))
    assert stored["carrier"] == "VOTUSTEL (No Signal)"
    assert stored["us_roaming"] is False
    assert isinstance(stored["cooldown_until"], str) and stored["cooldown_until"]

    state = json.loads(
        run_cli(tmp_path, "votustel-status", "--roaming-status", "--json").stdout
    )["roaming"]
    assert state["carrier"] == "VOTUSTEL (No Signal)"
    assert state["us_roaming_active"] is False
    assert state["cooldown_active"] is True
    assert 86000 <= state["cooldown_remaining_seconds"] <= 86400
    assert state["cooldown_until"]

    blocked = run_cli(tmp_path, "votustel-status", "--us-roaming", "--accept-tariffs", "--json")
    assert blocked.returncode == 0
    blocked_data = json.loads(blocked.stdout)
    assert blocked_data["allowed"] is False
    assert "cooldown" in blocked_data["message"].lower()
    assert "(Simulated)" in blocked_data["message"]
    assert "tariff_dialog" not in blocked_data
    assert blocked_data["roaming"]["carrier"] == "VOTUSTEL (No Signal)"
    assert blocked_data["roaming"]["us_roaming_active"] is False

    blocked_text = run_cli(tmp_path, "votustel-status", "--us-roaming")
    assert blocked_text.returncode == 0
    assert "US Roaming unavailable (Simulated)" in blocked_text.stdout
    assert "US Roaming: America's Terrible & Trusted Telco (AT&TT)" not in blocked_text.stdout
    assert "Accept Tariffs" not in blocked_text.stdout
    assert "Decline Tariffs" not in blocked_text.stdout
    assert "cooldown" in blocked_text.stdout.lower()
    assert "No tariff dialog was shown" in blocked_text.stdout

    blocked_decline = run_cli(
        tmp_path, "votustel-status", "--us-roaming", "--decline-tariffs", "--json"
    )
    assert blocked_decline.returncode == 0
    blocked_decline_data = json.loads(blocked_decline.stdout)
    assert blocked_decline_data["allowed"] is False
    assert "tariff_dialog" not in blocked_decline_data
    stored_after = json.loads(config.read_text(encoding="utf-8"))
    assert stored_after["cooldown_until"] == stored["cooldown_until"]

    reset = run_cli(tmp_path, "votustel-status", "--reset-roaming", "--json")
    assert reset.returncode == 0
    reset_data = json.loads(reset.stdout)
    assert "reset" in reset_data["message"].lower()
    assert "(Simulated)" in reset_data["message"]
    assert reset_data["roaming"]["carrier"] == "VOTUSTEL (No Signal)"
    assert reset_data["roaming"]["cooldown_active"] is False
    assert reset_data["roaming"]["cooldown_until"] is None
    stored = json.loads(config.read_text(encoding="utf-8"))
    assert stored["cooldown_until"] is None

    reset_text = run_cli(tmp_path, "votustel-status", "--reset-roaming")
    assert reset_text.returncode == 0
    assert "US Roaming reset (Simulated)" in reset_text.stdout
    assert "Cooldown          : Cleared (Simulated)" in reset_text.stdout

    accepted = run_cli(tmp_path, "votustel-status", "--us-roaming", "--accept-tariffs", "--json")
    assert json.loads(accepted.stdout)["accepted"] is True
    assert json.loads(accepted.stdout)["roaming"]["carrier"] == "AT&TT (US Roaming)"


def test_status_roaming_cli_options_help_and_errors(tmp_path: Path):
    help_proc = run_cli(tmp_path, "votustel-status", "--help")
    assert help_proc.returncode == 0
    for option in (
        "--us-roaming",
        "--accept-tariffs",
        "--decline-tariffs",
        "--roaming-status",
        "--reset-roaming",
    ):
        assert option in help_proc.stdout

    no_request = run_cli(tmp_path, "votustel-status", "--accept-tariffs")
    assert no_request.returncode == 2
    assert "needs --us-roaming" in no_request.stderr

    both = run_cli(
        tmp_path, "votustel-status", "--us-roaming", "--accept-tariffs", "--decline-tariffs"
    )
    assert both.returncode == 2
    assert "not both" in both.stderr

    two_actions = run_cli(tmp_path, "votustel-status", "--reset-roaming", "--roaming-status")
    assert two_actions.returncode == 2
    assert "one roaming action" in two_actions.stderr

    mixed = run_cli(tmp_path, "votustel-status", "--reset-roaming", "--state", "outage")
    assert mixed.returncode == 2
    assert "one action at a time" in mixed.stderr


def test_support_cli_point_nemo_option_and_output(tmp_path: Path):
    help_proc = run_cli(tmp_path, "votustel-support", "--help")
    assert help_proc.returncode == 0, help_proc.stderr
    assert "--call-point-nemo" in help_proc.stdout
    assert "Call International Call Centre (Point Nemo)" in help_proc.stdout

    overview = run_cli(tmp_path, "votustel-support")
    assert overview.returncode == 0
    assert "Call International Call Centre (Point Nemo)" in overview.stdout

    call = run_cli(tmp_path, "votustel-support", "--call-point-nemo", "--seed", "7")
    assert call.returncode == 0, call.stderr
    out = call.stdout
    assert "SATIRE ONLY" in out
    assert "(Simulated)" in out
    assert "International Call Centre (Point Nemo) (Simulated)" in out
    assert "Routing via submarine cable to Point Nemo (2,688 km from nearest land)..." in out
    assert "Ping: 99,999 ms (Deep Sea Buoy Relay) | Signal: 0.0001 Bars" in out
    assert (
        "Estimated Wait Time: 47 days, 12 hours — Your call is very important to us." in out
    )
    assert "Agent status: " in out
    assert "Call Dropped (Error: Whale Interference)" in out
    assert "Hang Up / Close" in out
    assert "Nothing was dialled" in out

    first = json.loads(
        run_cli(tmp_path, "votustel-support", "--call-point-nemo", "--seed", "7", "--json").stdout
    )
    second = json.loads(
        run_cli(tmp_path, "votustel-support", "--call-point-nemo", "--seed", "7", "--json").stdout
    )
    assert first == second
    assert first["simulated"] is True
    assert first["call"]["simulated"] is True
    assert first["call"]["dropped"] == "Call Dropped (Error: Whale Interference)"
    assert first["call"]["hang_up_label"] == "Hang Up / Close"
    assert first["call"]["routing"].startswith("Routing via submarine cable to Point Nemo")
    assert "(Simulated)" in first["notice"]

    conflict = run_cli(tmp_path, "votustel-support", "--call-point-nemo", "--join", "outages")
    assert conflict.returncode == 2
    assert "one action at a time" in conflict.stderr

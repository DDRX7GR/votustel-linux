"""Command-line interface for the VOTUSTEL tools.

One entry point serves several command names. When installed, `/usr/bin`
symlinks (for example `votustel-status`) point at the shared launcher and the
invoked name selects the subcommand.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Sequence

from . import identity
from .netstate import RealNetworkState, collect_real_state
from .outage import BOARD_NOTICE, board_lines, list_reports, outage_board, write_report
from .paths import load_saved_simulated_state, save_simulated_state
from .roaming import (
    ACCEPTED_MESSAGE,
    ACCEPT_LABEL,
    DECLINE_LABEL,
    DECLINED_MESSAGE,
    RESET_MESSAGE,
    ROAMING_NOTICE,
    TARIFF_BODY,
    TARIFF_DIALOG_TITLE,
    TARIFF_HEADER,
    RoamingCooldownError,
    RoamingState,
    accept_tariffs,
    cooldown_message,
    decline_tariffs,
    format_cooldown,
    request_us_roaming,
    reset_roaming,
    roaming_state,
)
from .signal import SignalReading, collect_signal_readings
from .simulated import (
    STATE_KEYS,
    SimulatedStatus,
    normalize_state_key,
    simulate_state,
)
from .speedtest import (
    COMMENTARY_NOTICE,
    SpeedTestError,
    SpeedTester,
    satirical_commentary,
)
from .support import (
    ISSUES,
    POINT_NEMO_LABEL,
    SupportSession,
    banner_lines,
    queue_by_id,
)
from .toast import run_toast

COMMANDS = ("status", "support", "signal", "outage", "speedtest", "toast", "about")

BIN_TO_COMMAND = {
    "votustel": None,
    "votustel-status": "status",
    "votustel-support": "support",
    "votustel-signal": "signal",
    "votustel-outage": "outage",
    "votustel-speedtest": "speedtest",
    "votustel-toast": "toast",
    "votustel-about": "about",
}

# ANSI colours are only used when writing to a terminal and NO_COLOR is absent.
_CODES = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "teal": "\033[38;5;37m",
    "amber": "\033[38;5;214m",
    "red": "\033[38;5;203m",
    "green": "\033[38;5;78m",
    "blue": "\033[38;5;75m",
    "white": "\033[97m",
}


def _color_enabled(args: argparse.Namespace, stream: Any = None) -> bool:
    stream = stream or sys.stdout
    if getattr(args, "no_color", False) or os.environ.get("NO_COLOR"):
        return False
    try:
        return bool(stream.isatty())
    except Exception:
        return False


def _c(text: object, style: str, enabled: bool) -> str:
    if not enabled:
        return str(text)
    return f"{_CODES[style]}{text}{_CODES['reset']}"


def _state_arg(value: str) -> str:
    key = normalize_state_key(value)
    if key is None:
        raise argparse.ArgumentTypeError(
            f"unknown state {value!r}; choose one of: {', '.join(STATE_KEYS)}"
        )
    return key


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return number


def _print_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _real_lines(real: RealNetworkState, color: bool) -> list[str]:
    active = real.active_interface
    lines = [
        _c("REAL CONNECTION (read from this computer)", "bold", color),
        f"  Assessment  : {real.summary_label}",
        f"  Checked     : {real.checked_at}",
    ]
    if active:
        medium = "Wi-Fi" if active.is_wireless else "wired"
        addrs = ", ".join(active.ipv4) or "no IPv4 address"
        lines.append(
            f"  Active      : {active.name} ({medium}, {active.operstate}) - {addrs}"
        )
    else:
        lines.append("  Active      : no active non-loopback interface detected")
    lines.append(f"  Gateway     : {real.gateway or 'none detected'}")
    if real.wifi:
        bits = [f'"{real.wifi.ssid}"']
        if real.wifi.signal_percent is not None:
            bits.append(f"signal {real.wifi.signal_percent}%")
        if real.wifi.signal_dbm is not None:
            bits.append(f"({real.wifi.signal_dbm} dBm)")
        lines.append("  Wi-Fi       : " + ", ".join(bits))
    else:
        lines.append("  Wi-Fi       : no active Wi-Fi details available")
    if real.nm_state or real.nm_connectivity:
        lines.append(
            f"  NetworkMgr  : state={real.nm_state or 'unknown'}, "
            f"connectivity={real.nm_connectivity or 'unknown'}"
        )
    else:
        lines.append("  NetworkMgr  : not available")
    lines.append(
        "  Data        : iproute2 JSON, NetworkManager and iw where available; no internet probe was run"
    )
    for note in real.notes:
        lines.append(f"  Note        : {note}")
    return lines


def _simulated_lines(sim: SimulatedStatus, color: bool, roaming: RoamingState) -> list[str]:
    sev_style = {
        "ok": "teal",
        "warning": "amber",
        "info": "blue",
        "error": "red",
    }.get(sim.severity, "white")
    state_text = _c(f"{sim.label} [SIMULATED]", sev_style, color)
    if roaming.cooldown_active:
        cooldown_text = (
            f"{format_cooldown(roaming.cooldown_remaining_seconds)} remaining (Simulated; "
            f"ends {roaming.cooldown_until})"
        )
    else:
        cooldown_text = "None (Simulated)"
    return [
        _c("SIMULATED VOTUSTEL STATUS - not your real connection", "bold", color),
        f"  State       : {state_text}",
        f"  Carrier     : {roaming.label}",
        f"  US Roaming  : {'On' if roaming.us_roaming_active else 'Off'} (Simulated)",
        f"  Cooldown    : {cooldown_text}",
        f"  Headline    : {sim.headline}",
        f"  Detail      : {sim.detail}",
        f"  ETA         : {sim.restoration}",
        f"  Reference   : {sim.reference} (fictional)",
        f"  Reminder    : {sim.notice}",
    ]


def _roaming_lines(state: RoamingState, color: bool) -> list[str]:
    lines = [
        _c("US Roaming status (Simulated)", "bold", color),
        f"  Simulated carrier : {state.label}",
        f"  US Roaming        : {'On' if state.us_roaming_active else 'Off'} (Simulated)",
    ]
    if state.cooldown_active:
        lines.append(
            f"  Cooldown          : {format_cooldown(state.cooldown_remaining_seconds)} remaining (Simulated)"
        )
        lines.append(f"  Cooldown ends     : {state.cooldown_until} (Simulated)")
    else:
        lines.append("  Cooldown          : None (Simulated)")
        lines.append("  Cooldown ends     : Not on cooldown (Simulated)")
    lines.append(f"  Config file       : {state.config_path}")
    lines.append(f"  Notice            : {state.notice}")
    return lines


def _tariff_lines(color: bool) -> list[str]:
    return [
        _c(TARIFF_DIALOG_TITLE, "bold", color),
        f"  Header  : {TARIFF_HEADER}",
        f"  Body    : {TARIFF_BODY}",
        f"  Buttons : {ACCEPT_LABEL} | {DECLINE_LABEL}",
        "  Notice  : (Simulated) Nothing is dialled and no real carrier is contacted.",
    ]


def _cmd_status(args: argparse.Namespace) -> int:
    if args.save and not args.state:
        print("votustel-status: --save needs --state (for example --state outage --save)", file=sys.stderr)
        return 2
    roaming_actions = [
        name
        for name, selected in (
            ("--us-roaming", args.us_roaming),
            ("--roaming-status", args.roaming_status),
            ("--reset-roaming", args.reset_roaming),
        )
        if selected
    ]
    if len(roaming_actions) > 1:
        print(
            "votustel-status: choose one roaming action at a time: " + ", ".join(roaming_actions),
            file=sys.stderr,
        )
        return 2
    if args.accept_tariffs and args.decline_tariffs:
        print(
            "votustel-status: choose --accept-tariffs or --decline-tariffs, not both",
            file=sys.stderr,
        )
        return 2
    if (args.accept_tariffs or args.decline_tariffs) and not args.us_roaming:
        option = "--accept-tariffs" if args.accept_tariffs else "--decline-tariffs"
        print(f"votustel-status: {option} needs --us-roaming", file=sys.stderr)
        return 2
    if roaming_actions and (args.state or args.save):
        print(
            "votustel-status: choose one action at a time: roaming options or --state/--save",
            file=sys.stderr,
        )
        return 2

    color = _color_enabled(args)

    if args.reset_roaming:
        state = reset_roaming()
        if args.json:
            _print_json(
                {
                    "tool": "votustel-status",
                    "simulated": True,
                    "notice": ROAMING_NOTICE,
                    "message": RESET_MESSAGE,
                    "roaming": state.to_dict(),
                }
            )
        else:
            print(_c("US Roaming reset (Simulated)", "bold", color))
            print(f"  {RESET_MESSAGE}")
            print(f"  Simulated carrier : {state.label}")
            print("  Cooldown          : Cleared (Simulated)")
            print(f"  Config file       : {state.config_path}")
        return 0

    if args.roaming_status:
        state = roaming_state()
        if args.json:
            _print_json(
                {
                    "tool": "votustel-status",
                    "simulated": True,
                    "notice": ROAMING_NOTICE,
                    "roaming": state.to_dict(),
                }
            )
        else:
            print("\n".join(_roaming_lines(state, color)))
        return 0

    if args.us_roaming:
        request = request_us_roaming()
        if not request.allowed:
            if args.json:
                _print_json(
                    {
                        "tool": "votustel-status",
                        "simulated": True,
                        "notice": ROAMING_NOTICE,
                        "allowed": False,
                        "message": request.message,
                        "roaming": request.state.to_dict(),
                    }
                )
            else:
                print(_c("US Roaming unavailable (Simulated)", "bold", color))
                print(f"  {request.message}")
                print(f"  Simulated carrier : {request.state.label}")
                print("  No tariff dialog was shown and nothing changed.")
            return 0
        if args.accept_tariffs:
            try:
                state = accept_tariffs()
            except RoamingCooldownError as exc:
                print(f"votustel-status: {exc}", file=sys.stderr)
                return 2
            if args.json:
                _print_json(
                    {
                        "tool": "votustel-status",
                        "simulated": True,
                        "notice": ROAMING_NOTICE,
                        "allowed": True,
                        "accepted": True,
                        "message": ACCEPTED_MESSAGE,
                        "roaming": state.to_dict(),
                    }
                )
            else:
                print(_c("US Roaming: tariffs accepted (Simulated)", "bold", color))
                print(f"  {ACCEPTED_MESSAGE}")
                print(f"  Simulated carrier : {state.label}")
                print("  US Roaming        : On (Simulated)")
                print(f"  Config file       : {state.config_path}")
            return 0
        if args.decline_tariffs:
            state = decline_tariffs()
            if args.json:
                _print_json(
                    {
                        "tool": "votustel-status",
                        "simulated": True,
                        "notice": ROAMING_NOTICE,
                        "allowed": True,
                        "declined": True,
                        "message": DECLINED_MESSAGE,
                        "roaming": state.to_dict(),
                    }
                )
            else:
                print(_c("US Roaming: tariffs declined (Simulated)", "bold", color))
                print(f"  {DECLINED_MESSAGE}")
                print(f"  Simulated carrier : {state.label}")
                print(
                    f"  Cooldown          : {format_cooldown(state.cooldown_remaining_seconds)} remaining (Simulated)"
                )
                print(f"  Cooldown ends     : {state.cooldown_until} (Simulated)")
                print(f"  Config file       : {state.config_path}")
            return 0
        if args.json:
            _print_json(
                {
                    "tool": "votustel-status",
                    "simulated": True,
                    "notice": ROAMING_NOTICE,
                    "allowed": True,
                    "message": request.message,
                    "tariff_dialog": request.dialog_dict(),
                    "roaming": request.state.to_dict(),
                }
            )
        else:
            print("\n".join(_tariff_lines(color)))
            print(f"  {request.message}")
            print(f"  Simulated carrier : {request.state.label}")
            print("  Nothing changed. Re-run with --accept-tariffs or --decline-tariffs.")
        return 0

    key = args.state or load_saved_simulated_state()
    if args.save:
        save_simulated_state(key)
    sim = simulate_state(key)
    roaming = roaming_state()
    real = collect_real_state()
    if args.json:
        _print_json(
            {
                "tool": "votustel-status",
                "version": identity.VERSION,
                "simulated": True,
                "notice": identity.SIMULATED_NOTICE,
                "real": real.to_dict(),
                "simulated_status": sim.to_dict(),
                "roaming": roaming.to_dict(),
            }
        )
        return 0
    print(_c(identity.version_line(), "bold", color))
    print()
    print("\n".join(_real_lines(real, color)))
    print()
    print("\n".join(_simulated_lines(sim, color, roaming)))
    print()
    print(
        _c(
            "The simulated block is parody for the VOTUSTEL desktop. It does not describe or change your real network.",
            "dim",
            color,
        )
    )
    if args.save:
        print(f"Saved simulated state: {sim.key}")
    else:
        print(f"Tip: choose a simulated state with: votustel-status --state {STATE_KEYS[3]} --save")
    return 0


def _cmd_support(args: argparse.Namespace) -> int:
    actions = [
        name
        for name, selected in (
            ("--join", args.join is not None),
            ("--message", args.message is not None),
            ("--chat", args.chat),
            ("--troubleshoot", args.troubleshoot is not None),
            ("--call-point-nemo", args.call_point_nemo),
        )
        if selected
    ]
    if len(actions) > 1:
        print(
            "votustel-support: choose one action at a time: " + ", ".join(actions),
            file=sys.stderr,
        )
        return 2
    if args.json and args.chat:
        print("votustel-support: --json cannot be used with --chat", file=sys.stderr)
        return 2

    session = SupportSession(seed=args.seed)
    color = _color_enabled(args)

    if args.json:
        if args.join is not None:
            try:
                payload = {
                    "tool": "votustel-support",
                    "simulated": True,
                    "notice": identity.SATIRE_NOTICE,
                    "ticket": session.join_queue(args.join).to_dict(),
                }
            except ValueError as exc:
                print(f"votustel-support: {exc}", file=sys.stderr)
                return 2
        elif args.message is not None:
            payload = {
                "tool": "votustel-support",
                "simulated": True,
                "notice": identity.SATIRE_NOTICE,
                "you": args.message,
                "reply": session.automated_reply(args.message),
            }
        elif args.troubleshoot is not None:
            try:
                plan = session.troubleshoot(args.troubleshoot)
            except ValueError as exc:
                print(f"votustel-support: {exc}", file=sys.stderr)
                return 2
            payload = {
                "tool": "votustel-support",
                "simulated": True,
                "notice": identity.SATIRE_NOTICE,
                "plan": plan.to_dict(),
            }
        elif args.call_point_nemo:
            call = session.call_point_nemo()
            payload = {
                "tool": "votustel-support",
                "simulated": True,
                "notice": call.notice,
                "call": call.to_dict(),
            }
        else:
            payload = {
                "tool": "votustel-support",
                "simulated": True,
                "notice": identity.SATIRE_NOTICE,
                "queues": [q.to_dict() for q in session.list_queues()],
            }
        _print_json(payload)
        return 0

    if args.chat:
        print("\n".join(banner_lines()))
        print()
        print("Fictional chat. Type 'quit' to leave the simulation. No real agent is contacted.")
        print("VOTUSTEL bot (fictional): " + session.automated_reply("hello"))
        while True:
            try:
                message = input("You: ")
            except (EOFError, KeyboardInterrupt):
                print("\nLeaving the fictional chat. Your pretend ticket has been closed.")
                return 0
            if message.strip().lower() in ("quit", "exit", "bye"):
                print("VOTUSTEL bot (fictional): Thank you for choosing VOTUSTEL. Please imagine a survey.")
                return 0
            print("VOTUSTEL bot (fictional): " + session.automated_reply(message))

    if args.call_point_nemo:
        call = session.call_point_nemo()
        print("\n".join(banner_lines()))
        print()
        print(_c(call.title, "bold", color))
        print(f"  {call.routing}")
        print(f"  {call.ping}")
        print(f"  {call.wait}")
        print(f"  Agent status: {call.agent_status}")
        print()
        print(_c(call.dropped, "amber", color))
        print(f"  {call.hang_up_label}")
        print(f"  {call.notice}")
        return 0

    if args.join is not None:
        try:
            ticket = session.join_queue(args.join)
        except ValueError as exc:
            print(f"votustel-support: {exc}", file=sys.stderr)
            return 2
        print("\n".join(banner_lines()))
        print()
        print(_c(f"Joined fictional queue: {ticket.queue_name}", "bold", color))
        print(f"  Queue position : {ticket.position} (imaginary)")
        print(f"  Estimated wait : {ticket.wait_minutes} minutes (made up)")
        print(f"  Reference      : {ticket.reference} (fictional)")
        print(f"  Notice         : {ticket.notice}")
        print("  We are experiencing high call volumes, as is traditional.")
        return 0

    if args.message is not None:
        print("\n".join(banner_lines()))
        print()
        print(f"You: {args.message}")
        print(f"VOTUSTEL bot (fictional): {session.automated_reply(args.message)}")
        return 0

    if args.troubleshoot is not None:
        try:
            plan = session.troubleshoot(args.troubleshoot)
        except ValueError as exc:
            print(f"votustel-support: {exc}", file=sys.stderr)
            return 2
        print("\n".join(banner_lines()))
        print()
        print(_c(plan.title, "bold", color))
        for number, step in enumerate(plan.steps, start=1):
            print(f"  {number}. {step}")
        print()
        print(plan.closing)
        print(f"Notice: {plan.notice}")
        return 0

    print("\n".join(banner_lines()))
    print()
    print(_c("Fictional support queues", "bold", color))
    for queue in session.list_queues():
        print(f"  {queue.id:<12} {queue.name}")
        print(f"  {'':<12} {queue.description}")
        print(f"  {'':<12} Simulated wait: {queue.min_wait}-{queue.max_wait} minutes")
    print()
    print("Try: votustel-support --join outages")
    print("     votustel-support --message 'my internet is slow'")
    print("     votustel-support --troubleshoot no-internet")
    print("     votustel-support --chat")
    print(f"     votustel-support --call-point-nemo   {POINT_NEMO_LABEL}")
    print()
    print(f"Available issues: {', '.join(ISSUES)}")
    return 0


def _reading_line(reading: SignalReading) -> str:
    label = {"wifi": "Wi-Fi", "ethernet": "Ethernet", "mobile": "Mobile"}.get(
        reading.kind, reading.kind.title()
    )
    return f"  {reading.interface:<12} {label:<9} {reading.summary}"


def _cmd_signal(args: argparse.Namespace) -> int:
    real = collect_real_state()
    readings = collect_signal_readings(real)
    if args.json:
        _print_json(
            {
                "tool": "votustel-signal",
                "simulated": False,
                "notice": "Real link/signal readings where the hardware and drivers expose them.",
                "checked_at": real.checked_at,
                "readings": [reading.to_dict() for reading in readings],
            }
        )
        return 0
    color = _color_enabled(args)
    print(_c("VOTUSTEL Signal Check - real data only", "bold", color))
    print(f"Checked at: {real.checked_at}")
    if readings:
        for reading in readings:
            print(_reading_line(reading))
        print()
        print("These readings come from your real interfaces. Signal bars in the VOTUSTEL apps are simulated.")
    else:
        print("No real signal readings are available on this system.")
        print("This can happen on virtual machines, containers, or when no wireless or mobile device is present.")
        print("No simulated values were substituted.")
    return 0


def _cmd_outage(args: argparse.Namespace) -> int:
    if args.list_reports and args.report:
        print("votustel-outage: choose --report or --list, not both", file=sys.stderr)
        return 2
    color = _color_enabled(args)

    if args.list_reports:
        reports = list_reports()
        if args.json:
            _print_json(
                {
                    "tool": "votustel-outage",
                    "simulated": True,
                    "notice": identity.SIMULATED_NOTICE,
                    "reports": [str(path) for path in reports],
                }
            )
        elif reports:
            print(_c("Local VOTUSTEL outage reports (all simulated)", "bold", color))
            for path in reports:
                print(f"  {path}")
        else:
            print("No local outage reports yet. Create one with: votustel-outage --report")
        return 0

    if args.report:
        key = args.state or load_saved_simulated_state()
        sim = simulate_state(key)
        real = collect_real_state()
        path = write_report(real, sim, note=args.note or "")
        if args.json:
            _print_json(
                {
                    "tool": "votustel-outage",
                    "simulated": True,
                    "notice": identity.SIMULATED_NOTICE,
                    "report_path": str(path),
                    "simulated_status": sim.to_dict(),
                    "real": real.to_dict(),
                }
            )
        else:
            print(_c("VOTUSTEL Outage Report created locally (SIMULATED)", "bold", color))
            print(f"  File          : {path}")
            print(f"  Simulated state: {sim.label} - {sim.reference}")
            print("  Real connection: included from this computer")
            print("  Uploaded      : nothing. The report stays on this computer.")
            print("  Reminder      : This is a satirical keepsake, not a real support ticket.")
        return 0

    incidents = outage_board(args.seed)
    if args.json:
        _print_json(
            {
                "tool": "votustel-outage",
                "simulated": True,
                "notice": BOARD_NOTICE,
                "incidents": [incident.to_dict() for incident in incidents],
            }
        )
        return 0
    print(_c("VOTUSTEL Outage Board (SIMULATED)", "bold", color))
    print(_c(BOARD_NOTICE, "amber", color))
    print()
    for line in board_lines(incidents):
        print(line)
    print()
    print("Real connection information is separate: run 'votustel-status'.")
    print("Write a local report with: votustel-outage --report [--note 'what you saw']")
    return 0


def _cmd_speedtest(args: argparse.Namespace) -> int:
    color = _color_enabled(args)

    def on_phase(message: str) -> None:
        if not args.json and not args.quiet:
            print(f"... {message}", file=sys.stderr, flush=True)

    tester = SpeedTester(
        base_url=args.server,
        download_bytes=args.download_bytes,
        upload_bytes=args.upload_bytes,
        latency_samples=args.latency_samples,
        on_phase=on_phase,
    )
    try:
        result = tester.run()
    except SpeedTestError as exc:
        if args.json:
            _print_json(
                {
                    "tool": "votustel-speedtest",
                    "simulated": False,
                    "ok": False,
                    "error": str(exc),
                    "notice": "No result was invented. The measurement failed.",
                }
            )
        else:
            print(f"Speed test failed: {exc}", file=sys.stderr)
            print("No result was invented. Check your real connection and try again.", file=sys.stderr)
        return 1
    commentary = None if args.no_commentary else satirical_commentary(result)
    if args.json:
        payload: dict[str, Any] = {
            "tool": "votustel-speedtest",
            "simulated": False,
            "ok": True,
            "notice": "REAL MEASUREMENT - these numbers came from a real HTTPS speed test.",
            "result": result.to_dict(),
        }
        if commentary is not None:
            payload["commentary_notice"] = COMMENTARY_NOTICE
            payload["satire_commentary"] = commentary
        _print_json(payload)
        return 0
    print(_c("VOTUSTEL Speed Test - REAL measurements", "bold", color))
    print(f"  Server          : {result.server}")
    print(f"  Measured at     : {result.measured_at}")
    print(f"  Download        : {result.download_mbps:.2f} Mbps ({result.download_bytes} bytes)")
    print(f"  Upload          : {result.upload_mbps:.2f} Mbps ({result.upload_bytes} bytes)")
    print(f"  Latency average : {result.latency_avg_ms:.2f} ms")
    print(f"  Latency minimum : {result.latency_min_ms:.2f} ms")
    print(f"  Jitter          : {result.jitter_ms:.2f} ms")
    print(
        "  Packet loss     : {:.1f}% ({} of {} HTTPS latency probes failed; not ICMP/UDP)".format(
            result.packet_loss_percent,
            result.latency_samples - result.successful_latency_probes,
            result.latency_samples,
        )
    )
    print()
    if commentary is not None:
        print(_c("FICTIONAL COMMENTARY (SATIRE)", "bold", color))
        print(f"  {commentary}")
        print(_c("  The commentary is a joke. It did not change the real numbers above.", "dim", color))
    else:
        print("Satirical commentary is disabled for this run.")
    return 0


def _cmd_toast(args: argparse.Namespace) -> int:
    status, plan = run_toast(login=args.login, dry_run=args.dry_run, force_send=args.force)
    payload = {
        "tool": "votustel-toast",
        "simulated": True,
        "notice": "FICTIONAL NOTIFICATION - low urgency, clearly labelled satire",
        "status": status,
        "summary": plan.summary,
        "body": plan.body,
        "urgency": plan.urgency,
        "expire_ms": plan.expire_ms,
    }
    if args.json:
        _print_json(payload)
        return 0
    if status == "dry-run":
        print("Fictional notification (dry run, nothing sent):")
        print(f"  Summary : {plan.summary}")
        print(f"  Body    : {plan.body}")
        print(f"  Urgency : {plan.urgency}, expires after {plan.expire_ms} ms")
    elif status == "already-shown":
        print("Fictional daily notification already shown today. Nothing sent.")
    elif status == "notify-send-missing":
        print("notify-send is not installed, so the fictional notification was skipped.")
    elif status == "failed":
        print("The desktop notification could not be sent. Real system alerts are unaffected.")
        return 0
    else:
        print("Sent a low-urgency fictional notification. Real system alerts are unaffected.")
    return 0


def _cmd_about(args: argparse.Namespace) -> int:
    payload = {
        "name": identity.NAME,
        "version": identity.VERSION,
        "display_version": identity.DISPLAY_VERSION,
        "codename": identity.CODENAME,
        "base": identity.BASE,
        "upstream": identity.UPSTREAM,
        "disclaimer": identity.DISCLAIMER,
        "licence": "MIT for original code; CC BY-SA 4.0 for original artwork; upstream licences apply to Ubuntu and GNOME components.",
        "data_safety_note": identity.DATA_SAFETY_NOTE,
        "commands": list(COMMANDS),
    }
    if args.json:
        _print_json(payload)
        return 0
    color = _color_enabled(args)
    print(_c(identity.version_line(), "bold", color))
    print(f"Base        : {identity.BASE}")
    print(f"Upstream    : {identity.UPSTREAM}")
    print()
    print(identity.DISCLAIMER)
    print()
    print("Original code is MIT licensed. Original artwork is CC BY-SA 4.0.")
    print("Ubuntu and GNOME components keep their own upstream licences.")
    print()
    print("Commands:")
    print("  votustel-status     Real connection details + simulated status and US Roaming (AT&TT)")
    print("  votustel-signal     Real Wi-Fi, Ethernet and mobile signal data where available")
    print("  votustel-support    Fictional support queues, replies, troubleshooting and Point Nemo (satire)")
    print("  votustel-outage     Simulated outage board and local report writer")
    print("  votustel-speedtest  Real download, upload, latency, jitter and probe-loss test")
    print("  votustel-toast      Low-urgency satirical desktop notification")
    print("  votustel-about      This text")
    print()
    print(identity.DATA_SAFETY_NOTE)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="votustel",
        description=(
            "VOTUSTEL Linux command-line tools. Simulated network content is always "
            "labelled; real measurements are kept separate."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=identity.version_line(),
    )
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    status = subparsers.add_parser("status", help="real connection + simulated VOTUSTEL status")
    status.add_argument("--state", type=_state_arg, metavar="STATE", help="simulated state to show")
    status.add_argument("--save", action="store_true", help="save the simulated state for apps and later runs")
    status.add_argument(
        "--us-roaming",
        action="store_true",
        help="try the simulated US Roaming (AT&TT) toggle and show the (Simulated) tariff dialog",
    )
    status.add_argument(
        "--accept-tariffs",
        action="store_true",
        help="with --us-roaming: accept the simulated tariffs; carrier becomes AT&TT (US Roaming)",
    )
    status.add_argument(
        "--decline-tariffs",
        action="store_true",
        help="with --us-roaming: decline; VOTUSTEL (No Signal) plus a 24-hour simulated cooldown",
    )
    status.add_argument(
        "--roaming-status",
        action="store_true",
        help="show the current simulated carrier state and US Roaming cooldown",
    )
    status.add_argument(
        "--reset-roaming",
        action="store_true",
        help="clear the simulated US Roaming cooldown and carrier state immediately",
    )
    status.add_argument("--json", action="store_true", help="machine-readable output")
    status.add_argument("--no-color", action="store_true", help="disable ANSI colour")
    status.set_defaults(func=_cmd_status)

    support = subparsers.add_parser("support", help="fictional VOTUSTEL support desk (satire)")
    support.add_argument("--join", metavar="QUEUE", help="join a fictional queue")
    support.add_argument("--message", metavar="TEXT", help="get one fictional automated reply")
    support.add_argument("--chat", action="store_true", help="interactive fictional chat")
    support.add_argument("--troubleshoot", metavar="ISSUE", help="fictional troubleshooting steps")
    support.add_argument(
        "--call-point-nemo",
        action="store_true",
        help=f"{POINT_NEMO_LABEL} (simulated call screen; nothing is dialled)",
    )
    support.add_argument("--seed", type=int, default=None, help="seed for repeatable jokes")
    support.add_argument("--json", action="store_true", help="machine-readable output")
    support.add_argument("--no-color", action="store_true", help="disable ANSI colour")
    support.set_defaults(func=_cmd_support)

    signal = subparsers.add_parser("signal", help="show real signal and link readings")
    signal.add_argument("--json", action="store_true", help="machine-readable output")
    signal.add_argument("--no-color", action="store_true", help="disable ANSI colour")
    signal.set_defaults(func=_cmd_signal)

    outage = subparsers.add_parser("outage", help="simulated outage board and local reports")
    outage.add_argument("--report", action="store_true", help="write a local simulated outage report")
    outage.add_argument("--state", type=_state_arg, metavar="STATE", help="simulated state to use in the report")
    outage.add_argument("--note", default="", metavar="TEXT", help="optional note for the report")
    outage.add_argument("--list", action="store_true", dest="list_reports", help="list local reports")
    outage.add_argument("--seed", type=int, default=None, help="seed for the simulated outage board")
    outage.add_argument("--json", action="store_true", help="machine-readable output")
    outage.add_argument("--no-color", action="store_true", help="disable ANSI colour")
    outage.set_defaults(func=_cmd_outage)

    speed = subparsers.add_parser("speedtest", help="run a real HTTPS speed test")
    speed.add_argument("--server", default=None, metavar="URL", help="base URL (default: Cloudflare speed test)")
    speed.add_argument("--download-bytes", type=_positive_int, default=10_000_000, metavar="N")
    speed.add_argument("--upload-bytes", type=_positive_int, default=2_000_000, metavar="N")
    speed.add_argument("--latency-samples", type=_positive_int, default=6, metavar="N")
    speed.add_argument("--no-commentary", action="store_true", help="omit the satirical commentary")
    speed.add_argument("--quiet", action="store_true", help="hide phase messages")
    speed.add_argument("--json", action="store_true", help="machine-readable output")
    speed.add_argument("--no-color", action="store_true", help="disable ANSI colour")
    speed.set_defaults(func=_cmd_speedtest)

    toast = subparsers.add_parser("toast", help="send a low-urgency satirical notification")
    toast.add_argument("--login", action="store_true", help="show at most one fictional notification per day")
    toast.add_argument("--dry-run", action="store_true", help="print the notification without sending it")
    toast.add_argument("--force", action="store_true", help="ignore the daily marker and send again")
    toast.add_argument("--json", action="store_true", help="machine-readable output")
    toast.set_defaults(func=_cmd_toast)

    about = subparsers.add_parser("about", help="project identity, licences and disclaimer")
    about.add_argument("--json", action="store_true", help="machine-readable output")
    about.add_argument("--no-color", action="store_true", help="disable ANSI colour")
    about.set_defaults(func=_cmd_about)

    return parser


def main(command: str | None = None, argv: Sequence[str] | None = None) -> int:
    """Run a VOTUSTEL command and return a process exit status."""
    args_list = list(sys.argv[1:] if argv is None else argv)
    if command is None:
        invoked = os.path.basename(sys.argv[0])
        command = BIN_TO_COMMAND.get(invoked)
        if command is None and args_list:
            first = args_list[0]
            if first in COMMANDS:
                command = first
                args_list.pop(0)
            elif first in ("-h", "--help"):
                command = None
            elif first in ("-V", "--version"):
                print(identity.version_line())
                return 0
    parser = _build_parser()
    if command is None:
        if not args_list:
            parser.print_help()
            return 0
        parsed = parser.parse_args(args_list)
    else:
        parsed = parser.parse_args([command, *args_list])
    if not hasattr(parsed, "func"):
        parser.print_help()
        return 0
    return int(parsed.func(parsed))


if __name__ == "__main__":
    raise SystemExit(main())

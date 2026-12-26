"""VOTUSTEL Quick Fix: real network details, refresh and restart networking.

All network values in the main card are real readings from this computer.
The "Display only" card explains that those readings are read-only and that
only the Restart network button changes anything, through pkexec.
"""

from __future__ import annotations

import subprocess
import threading
import time

from votustel_ui import (
    Adw,
    Gio,
    GLib,
    Gtk,
    load_css,
    make_banner,
    make_button,
    make_card,
    make_card_heading,
    make_header,
    make_kv_row,
    make_scrolled_content,
    make_text_label,
    set_votustel_dark,
)

from votustel_core.identity import version_line
from votustel_core.quickfix import (
    QuickFixState,
    collect_quickfix_state,
    restart_network_command,
)

APP_ID = "org.votustel.QuickFix"


class QuickFixWindow(Adw.ApplicationWindow):
    def __init__(self, application: Adw.Application) -> None:
        super().__init__(application=application, title="VOTUSTEL Quick Fix")
        self.set_default_size(640, 760)
        self.set_size_request(520, 540)

        self._state: QuickFixState | None = None
        self._busy = False
        self._restarting = False
        self._labels: dict[str, Gtk.Label] = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.append(
            make_header(
                "Quick Fix",
                "Real network details, ready to refresh or restart.",
            )
        )
        scroller, content = make_scrolled_content(640)
        root.append(scroller)
        self.set_content(root)

        content.append(
            make_banner(
                "REAL NETWORK DETAILS - Read live from this computer using iproute2, "
                "NetworkManager and systemd-resolved. Nothing in this window is simulated.",
                "real",
                "network-wired-symbolic",
            )
        )
        content.append(self._build_real_card())
        content.append(self._build_display_card())

        content.append(
            make_text_label(
                "Offline-friendly: no account, cloud service or telemetry. When the machine "
                "is offline, the internet check reports No instead of inventing a result.",
                classes=("vt-footer",),
            )
        )

        self._start_refresh()

    # ------------------------------------------------------------------
    # Cards
    # ------------------------------------------------------------------

    def _build_real_card(self) -> Gtk.Box:
        card = make_card("vt-card-real")
        card.append(make_card_heading("Real network details", "REAL", "real"))

        intro = make_text_label(
            "These rows show the current connection. Refresh reads them again; "
            "Restart network restarts NetworkManager and needs administrator approval.",
            classes=("vt-body",),
            wrap=True,
        )
        card.append(intro)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        controls.set_hexpand(True)
        self._refresh_button = make_button("Refresh", primary=True)
        self._refresh_button.connect("clicked", self._on_refresh_clicked)
        controls.append(self._refresh_button)
        self._restart_button = make_button("Restart network")
        self._restart_button.connect("clicked", self._on_restart_clicked)
        controls.append(self._restart_button)
        card.append(controls)

        status_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self._spinner = Gtk.Spinner()
        self._spinner.set_valign(Gtk.Align.CENTER)
        self._spinner.set_visible(False)
        status_row.append(self._spinner)
        status_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        status_box.set_hexpand(True)
        self._status_label = make_text_label(
            "Ready.", classes=("vt-body",), wrap=True
        )
        self._checked_label = make_text_label(
            "Last checked: not yet", classes=("vt-muted",), wrap=True
        )
        status_box.append(self._status_label)
        status_box.append(self._checked_label)
        status_row.append(status_box)
        card.append(status_row)

        rows = (
            ("connection", "Connection"),
            ("ip", "IP address"),
            ("gateway", "Gateway"),
            ("dns", "DNS servers"),
            ("wifi_name", "Wi-Fi name"),
            ("wifi_signal", "Wi-Fi signal"),
            ("internet", "Internet answers"),
        )
        for key, label in rows:
            row, value_label = make_kv_row(label, "Reading...")
            self._labels[key] = value_label
            card.append(row)

        self._notes_label = make_text_label("", classes=("vt-muted",), wrap=True)
        self._notes_label.set_visible(False)
        card.append(self._notes_label)
        return card

    def _build_display_card(self) -> Gtk.Box:
        card = make_card("vt-card-display")
        card.append(make_card_heading("Display only", "DISPLAY ONLY", "display"))
        text = make_text_label(
            "The network details above are display only: Quick Fix reads and shows them, "
            "but does not change your IP address, gateway, DNS servers or Wi-Fi settings. "
            "Only 'Restart network' changes anything - it runs 'systemctl restart NetworkManager' "
            "through pkexec, which asks for the admin password when needed.",
            classes=("vt-body",),
            wrap=True,
        )
        card.append(text)
        return card

    # ------------------------------------------------------------------
    # Refresh and restart
    # ------------------------------------------------------------------

    def _set_controls_busy(self, busy: bool) -> None:
        self._refresh_button.set_sensitive(not busy)
        self._restart_button.set_sensitive(not busy)
        if busy:
            self._spinner.set_visible(True)
            self._spinner.start()
        else:
            self._spinner.stop()
            self._spinner.set_visible(False)

    def _on_refresh_clicked(self, _button: Gtk.Button) -> None:
        self._start_refresh()

    def _start_refresh(self, message: str = "Reading real network details...") -> None:
        if self._busy or self._restarting:
            return
        self._busy = True
        self._set_controls_busy(True)
        self._status_label.set_label(message)
        threading.Thread(target=self._refresh_worker, daemon=True).start()

    def _refresh_worker(self) -> None:
        try:
            state = collect_quickfix_state()
        except Exception as exc:  # A probe failure must be shown, never faked.
            GLib.idle_add(self._finish_refresh_error, str(exc))
            return
        GLib.idle_add(self._finish_refresh, state)

    def _finish_refresh(self, state: QuickFixState) -> bool:
        self._busy = False
        self._state = state
        self._set_controls_busy(False)
        self._populate(state)
        self._status_label.set_label("Details refreshed from this computer.")
        return False

    def _finish_refresh_error(self, error: str) -> bool:
        self._busy = False
        self._set_controls_busy(False)
        for label in self._labels.values():
            label.set_label("Unavailable")
        self._checked_label.set_label("Last checked: just now")
        self._status_label.set_label(f"Could not read network details: {error}")
        self._notes_label.set_label("No simulated data was substituted.")
        self._notes_label.set_visible(True)
        return False

    def _populate(self, state: QuickFixState) -> None:
        self._labels["connection"].set_label(state.connection_label)
        self._labels["ip"].set_label(state.ip_label)
        self._labels["gateway"].set_label(state.gateway_label)
        self._labels["dns"].set_label(state.dns_label)
        self._labels["wifi_name"].set_label(state.wifi_name_label)
        self._labels["wifi_signal"].set_label(state.wifi_signal_label)
        self._labels["internet"].set_label(state.internet_label)
        self._checked_label.set_label(f"Last checked: {state.checked_at}")
        if state.notes:
            self._notes_label.set_label(" ".join(state.notes))
            self._notes_label.set_visible(True)
        else:
            self._notes_label.set_label("")
            self._notes_label.set_visible(False)

    def _on_restart_clicked(self, _button: Gtk.Button) -> None:
        if self._busy or self._restarting:
            return
        self._restarting = True
        self._set_controls_busy(True)
        self._status_label.set_label(
            "Waiting for administrator approval to restart NetworkManager..."
        )
        threading.Thread(target=self._restart_worker, daemon=True).start()

    def _restart_worker(self) -> None:
        try:
            proc = subprocess.run(
                list(restart_network_command()),
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            GLib.idle_add(self._finish_restart_failed, None, str(exc))
            return
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            if detail:
                detail = detail.splitlines()[-1]
            GLib.idle_add(self._finish_restart_failed, proc.returncode, detail)
            return
        # Give NetworkManager and DHCP a moment to come back before refreshing.
        time.sleep(2.0)
        try:
            state = collect_quickfix_state()
        except Exception as exc:
            GLib.idle_add(self._finish_restart_no_state, str(exc))
            return
        GLib.idle_add(self._finish_restart_success, state)

    def _finish_restart_success(self, state: QuickFixState) -> bool:
        self._restarting = False
        self._state = state
        self._set_controls_busy(False)
        self._populate(state)
        self._status_label.set_label("NetworkManager restarted. Details refreshed.")
        return False

    def _finish_restart_no_state(self, error: str) -> bool:
        self._restarting = False
        self._set_controls_busy(False)
        self._status_label.set_label(
            f"NetworkManager restarted, but details could not be refreshed: {error}"
        )
        return False

    def _finish_restart_failed(self, returncode: int | None, detail: str) -> bool:
        self._restarting = False
        self._set_controls_busy(False)
        if returncode in (126, 127):
            self._status_label.set_label(
                "Network restart was cancelled or not authorized. "
                "Administrator approval is required."
            )
        elif returncode is None:
            self._status_label.set_label(f"Could not run pkexec: {detail}")
        else:
            message = f"Network restart failed (exit {returncode})."
            if detail:
                message = f"{message} {detail}"
            self._status_label.set_label(message)
        return False


class QuickFixApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self._window: QuickFixWindow | None = None

    def do_activate(self) -> None:  # Gtk.Application vfunc
        set_votustel_dark()
        load_css()
        if self._window is None:
            self._window = QuickFixWindow(self)
        self._window.present()


def main() -> int:
    GLib.set_application_name("VOTUSTEL Quick Fix")
    app = QuickFixApplication()
    return int(app.run(None))


if __name__ == "__main__":
    raise SystemExit(main())

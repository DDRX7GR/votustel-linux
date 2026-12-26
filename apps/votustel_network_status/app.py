"""VOTUSTEL Network Status: simulated telco states beside real connection data.

Every simulated state shown by this window is labelled SIMULATED. The real
connection panel is read from this computer and never uses simulated values.
"""

from __future__ import annotations

from votustel_ui import (
    Adw,
    Gio,
    GLib,
    Gtk,
    add_classes,
    load_css,
    make_banner,
    make_button,
    make_card,
    make_card_heading,
    make_header,
    make_kv_row,
    make_pill,
    make_scrolled_content,
    make_text_label,
    set_votustel_dark,
)

from votustel_core.identity import SIMULATED_NOTICE, version_line
from votustel_core.netstate import RealNetworkState, collect_real_state
from votustel_core.paths import load_saved_simulated_state, save_simulated_state
from votustel_core.simulated import (
    STATE_KEYS,
    SimulatedStatus,
    simulate_state,
    state_labels,
)

APP_ID = "org.votustel.NetworkStatus"


class NetworkStatusWindow(Adw.ApplicationWindow):
    def __init__(self, application: Adw.Application) -> None:
        super().__init__(
            application=application,
            title="VOTUSTEL Network Status",
        )
        self.set_default_size(1000, 820)
        self.set_size_request(640, 520)

        self._sim_key = load_saved_simulated_state()
        if self._sim_key not in STATE_KEYS:
            self._sim_key = "connected"
        self._real: RealNetworkState | None = None

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.append(
            make_header(
                "Network Status",
                "A pretend telco status page, next to your real connection.",
            )
        )

        scroller, content = make_scrolled_content(980)
        root.append(scroller)
        self.set_content(root)

        content.append(
            make_banner(
                "SIMULATED STATUS - The VOTUSTEL state below is fictional and does not describe your real connection. "
                "The 'Your real connection' panel reads this computer.",
                "sim",
                "dialog-warning-symbolic",
            )
        )

        content.append(self._build_simulated_card())
        content.append(self._build_real_card())

        footer = make_text_label(
            "VOTUSTEL Network Status is a parody app. It does not throttle, repair, or diagnose your real network. "
            "Real connection data comes from iproute2, NetworkManager and iw when they are available.",
            classes=("vt-footer",),
        )
        content.append(footer)

        self._apply_simulated_state(self._sim_key)
        self._refresh_real()

    # ------------------------------------------------------------------
    # Simulated VOTUSTEL card
    # ------------------------------------------------------------------

    def _build_simulated_card(self) -> Gtk.Box:
        card = make_card("vt-card-sim")
        card.append(
            make_card_heading(
                "VOTUSTEL simulated network status", "SIMULATED", "sim"
            )
        )

        caption = make_text_label(
            "Choose a fictional state to preview. This is the only thing the dropdown changes.",
            classes=("vt-body",),
        )
        card.append(caption)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        controls.set_hexpand(True)
        self._state_dropdown = Gtk.DropDown.new_from_strings(state_labels())
        add_classes(self._state_dropdown, "vt-dropdown")
        self._state_dropdown.set_halign(Gtk.Align.START)
        try:
            self._state_dropdown.set_selected(STATE_KEYS.index(self._sim_key))
        except (ValueError, IndexError):
            self._state_dropdown.set_selected(0)
        self._state_dropdown.connect("notify::selected", self._on_state_selected)
        controls.append(self._state_dropdown)
        card.append(controls)

        state_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self._state_heading = make_text_label("", classes=("vt-heading",), wrap=True)
        self._state_heading.set_hexpand(True)
        state_row.append(self._state_heading)
        self._sim_pill = make_pill("SIMULATED - NOT REAL", "sim")
        state_row.append(self._sim_pill)
        card.append(state_row)

        row, self._sim_headline = make_kv_row("Headline")
        card.append(row)
        row, self._sim_detail = make_kv_row("Detail")
        card.append(row)
        row, self._sim_eta = make_kv_row("Restoration")
        card.append(row)
        row, self._sim_reference = make_kv_row("Reference")
        card.append(row)

        self._sim_notice = make_text_label(
            SIMULATED_NOTICE + ". This is satire for the VOTUSTEL desktop.",
            classes=("vt-muted",),
        )
        card.append(self._sim_notice)
        return card

    def _apply_simulated_state(self, key: str) -> None:
        status: SimulatedStatus = simulate_state(key)
        self._sim_key = status.key
        self._state_heading.set_label(status.label)
        self._sim_headline.set_label(status.headline)
        self._sim_detail.set_label(status.detail)
        self._sim_eta.set_label(status.restoration)
        self._sim_reference.set_label(f"{status.reference} (fictional)")

    def _on_state_selected(self, dropdown: Gtk.DropDown, _pspec: object) -> None:
        index = dropdown.get_selected()
        if index == Gtk.INVALID_LIST_POSITION or index < 0 or index >= len(STATE_KEYS):
            return
        key = STATE_KEYS[index]
        self._apply_simulated_state(key)
        try:
            save_simulated_state(key)
        except OSError:
            # A read-only home must not stop the preview from working.
            pass

    # ------------------------------------------------------------------
    # Real connection card
    # ------------------------------------------------------------------

    def _build_real_card(self) -> Gtk.Box:
        card = make_card("vt-card-real")
        top = make_card_heading("Your real connection", "REAL - from this computer", "real")
        self._refresh_button = make_button("", icon_name="view-refresh-symbolic")
        self._refresh_button.set_tooltip_text("Read the real connection state again")
        self._refresh_button.add_css_class("flat")
        self._refresh_button.connect("clicked", self._on_refresh_clicked)
        top.append(self._refresh_button)
        card.append(top)

        note = make_text_label(
            "This panel is not simulated. It reads the network interfaces on this computer and does not run an internet speed or reachability test.",
            classes=("vt-body",),
        )
        card.append(note)

        row, self._real_assessment = make_kv_row("Assessment")
        card.append(row)
        row, self._real_active = make_kv_row("Active interface")
        card.append(row)
        row, self._real_gateway = make_kv_row("Default gateway")
        card.append(row)
        row, self._real_wifi = make_kv_row("Wi-Fi")
        card.append(row)
        row, self._real_nm = make_kv_row("NetworkManager")
        card.append(row)
        row, self._real_checked = make_kv_row("Checked at")
        card.append(row)
        row, self._real_notes = make_kv_row("Probe notes")
        card.append(row)

        self._real_alert = make_banner("", "error", "dialog-warning-symbolic")
        self._real_alert.set_visible(False)
        self._real_alert_label = self._real_alert.get_first_child().get_next_sibling()
        card.append(self._real_alert)
        return card

    def _on_refresh_clicked(self, _button: Gtk.Button) -> None:
        self._refresh_real()

    def _refresh_real(self) -> None:
        try:
            real = collect_real_state()
        except Exception as exc:  # A probe failure must never look like a fake state.
            self._real_assessment.set_label(
                f"Unknown - the real network probe failed unexpectedly ({exc})."
            )
            self._real_active.set_label("Unavailable")
            self._real_gateway.set_label("Unavailable")
            self._real_wifi.set_label("Unavailable")
            self._real_nm.set_label("Unavailable")
            self._real_checked.set_label("Just now")
            self._real_notes.set_label("No simulated data was substituted.")
            self._real_alert.set_visible(False)
            return
        self._real = real

        self._real_assessment.set_label(real.summary_label)
        active = real.active_interface
        if active is not None:
            medium = "Wi-Fi" if active.is_wireless else "wired"
            addrs = ", ".join(active.ipv4) if active.ipv4 else "no IPv4 address"
            self._real_active.set_label(f"{active.name} ({medium}, {active.operstate}) - {addrs}")
        else:
            self._real_active.set_label("No active non-loopback interface detected")
        self._real_gateway.set_label(real.gateway or "None detected")

        if real.wifi is not None:
            bits = [f'"{real.wifi.ssid}"']
            if real.wifi.signal_percent is not None and real.wifi.signal_dbm is not None:
                bits.append(f"signal {real.wifi.signal_percent}% ({real.wifi.signal_dbm} dBm)")
            elif real.wifi.signal_percent is not None:
                bits.append(f"signal {real.wifi.signal_percent}%")
            elif real.wifi.signal_dbm is not None:
                bits.append(f"signal {real.wifi.signal_dbm} dBm")
            if real.wifi.interface:
                bits.append(f"[{real.wifi.interface}]")
            self._real_wifi.set_label(", ".join(bits))
        else:
            self._real_wifi.set_label("No active Wi-Fi details available")

        if real.nm_state is not None or real.nm_connectivity is not None:
            self._real_nm.set_label(
                f"state={real.nm_state or 'unknown'}, connectivity={real.nm_connectivity or 'unknown'}"
            )
        else:
            self._real_nm.set_label("Not available (nmcli missing or no state returned)")
        self._real_checked.set_label(real.checked_at)
        if real.notes:
            self._real_notes.set_label(" ".join(real.notes))
            self._real_notes.get_parent().set_visible(True)
        else:
            self._real_notes.set_label("")
            self._real_notes.get_parent().set_visible(False)

        if real.summary in ("no-internet", "no-route"):
            self._real_alert_label.set_label(
                "Your real connection appears to be unavailable. The simulated status above is unrelated and does not report this."
            )
            self._real_alert.set_visible(True)
        elif real.summary == "limited":
            self._real_alert_label.set_label(
                "NetworkManager reports limited connectivity on your real connection. The simulated status above is unrelated."
            )
            self._real_alert.set_visible(True)
        else:
            self._real_alert.set_visible(False)


class NetworkStatusApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self._window: NetworkStatusWindow | None = None

    def do_activate(self) -> None:  # Gtk.Application vfunc
        set_votustel_dark()
        load_css()
        if self._window is None:
            self._window = NetworkStatusWindow(self)
        self._window.present()


def main() -> int:
    GLib.set_application_name("VOTUSTEL Network Status")
    app = NetworkStatusApplication()
    return int(app.run(None))


if __name__ == "__main__":
    raise SystemExit(main())

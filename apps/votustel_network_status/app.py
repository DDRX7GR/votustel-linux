"""VOTUSTEL Network Status: simulated telco states beside real connection data.

Every simulated state shown by this window is labelled SIMULATED. The real
connection panel is read from this computer and never uses simulated values.
"""

from __future__ import annotations

import random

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
from votustel_core.roaming import (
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
    fee_alert_delay,
    format_cooldown,
    leave_us_roaming,
    maybe_fee_alert,
    request_us_roaming,
    reset_roaming,
    roaming_state,
)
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
        self._roaming_rng = random.Random()
        self._roaming_timer_id: int | None = None
        self._cooldown_timer_id: int | None = None
        self._tariff_window: Gtk.Window | None = None
        self._updating_roaming_switch = False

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
        content.append(self._build_roaming_card())
        content.append(self._build_real_card())

        footer = make_text_label(
            "VOTUSTEL Network Status is a parody app. It does not throttle, repair, or diagnose your real network. "
            "Real connection data comes from iproute2, NetworkManager and iw when they are available.",
            classes=("vt-footer",),
        )
        content.append(footer)

        self._apply_simulated_state(self._sim_key)
        self._refresh_roaming()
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
    # Simulated US Roaming (AT&TT) - local parody state only
    # ------------------------------------------------------------------

    def _build_roaming_card(self) -> Gtk.Box:
        card = make_card("vt-card-sim")
        card.append(make_card_heading("US Roaming (Simulated)", "SIMULATED", "sim"))
        card.append(
            make_text_label(
                "Optional parody toggle. It changes only the simulated carrier shown in VOTUSTEL apps. "
                "It never changes your real network, permissions, login, screen lock or desktop.",
                classes=("vt-body",),
            )
        )

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        controls.set_hexpand(True)
        controls.append(make_text_label("US Roaming", classes=("vt-kv-key",), wrap=False))
        self._roaming_switch = Gtk.Switch()
        self._roaming_switch.set_active(False)
        self._roaming_switch.set_valign(Gtk.Align.CENTER)
        self._roaming_switch.set_halign(Gtk.Align.START)
        self._roaming_switch.set_tooltip_text(
            "Simulated US Roaming toggle (AT&TT). Off by default; nothing real is changed."
        )
        self._roaming_switch.connect("notify::active", self._on_roaming_switch_toggled)
        controls.append(self._roaming_switch)
        controls.append(make_text_label("(Simulated)", classes=("vt-muted",), wrap=False))

        self._roaming_reset_button = make_button("Reset US Roaming (Simulated)")
        self._roaming_reset_button.add_css_class("vt-small-button")
        self._roaming_reset_button.set_halign(Gtk.Align.START)
        self._roaming_reset_button.set_tooltip_text(
            "Clear the simulated US Roaming cooldown and carrier state immediately for testing"
        )
        self._roaming_reset_button.connect("clicked", self._on_roaming_reset_clicked)
        controls.append(self._roaming_reset_button)
        card.append(controls)

        row, self._carrier_value = make_kv_row(
            "Simulated carrier", "VOTUSTEL (No Signal) (Simulated)"
        )
        card.append(row)
        row, self._roaming_value = make_kv_row("US Roaming", "Off (Simulated)")
        card.append(row)
        row, self._cooldown_value = make_kv_row("Cooldown", "None (Simulated)")
        card.append(row)

        self._roaming_message = make_banner("", "sim", "dialog-information-symbolic")
        self._roaming_message.set_visible(False)
        self._roaming_message_label = self._roaming_message.get_first_child().get_next_sibling()
        card.append(self._roaming_message)

        self._fee_alert_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._fee_alert_box.set_hexpand(True)
        self._fee_alert_banner = make_banner("", "sim", "dialog-information-symbolic")
        self._fee_alert_banner.set_hexpand(True)
        self._fee_alert_label = self._fee_alert_banner.get_first_child().get_next_sibling()
        self._fee_alert_box.append(self._fee_alert_banner)
        dismiss = make_button("Dismiss")
        dismiss.add_css_class("vt-small-button")
        dismiss.set_tooltip_text("Dismiss this simulated Surprise Roaming Fee alert")
        dismiss.connect("clicked", self._on_fee_alert_dismissed)
        self._fee_alert_box.append(dismiss)
        self._fee_alert_box.set_visible(False)
        card.append(self._fee_alert_box)

        card.append(
            make_text_label(
                "US Roaming state is stored in the local user config file "
                "~/.config/votustel/roaming.json. Nothing here contacts a real carrier or changes real settings.",
                classes=("vt-muted",),
            )
        )
        return card

    def _current_roaming_state(self) -> RoamingState:
        try:
            return roaming_state()
        except Exception:
            return RoamingState()

    def _refresh_roaming(self, *, message: str | None = None) -> RoamingState:
        state = self._current_roaming_state()
        self._updating_roaming_switch = True
        self._roaming_switch.set_active(state.us_roaming_active)
        self._updating_roaming_switch = False
        self._carrier_value.set_label(state.label)
        self._roaming_value.set_label(
            "On (Simulated)" if state.us_roaming_active else "Off (Simulated)"
        )
        if state.cooldown_active:
            self._cooldown_value.set_label(
                f"{format_cooldown(state.cooldown_remaining_seconds)} remaining "
                f"(Simulated; ends {state.cooldown_until})"
            )
            if message is None:
                message = cooldown_message(state)
        else:
            self._cooldown_value.set_label("None (Simulated)")
        if message is not None:
            self._show_roaming_message(message)
        self._sync_fee_timer(state)
        self._sync_cooldown_timer(state)
        return state

    def _show_roaming_message(self, text: str) -> None:
        self._roaming_message_label.set_label(text)
        self._roaming_message.set_visible(True)

    def _hide_roaming_message(self) -> None:
        self._roaming_message_label.set_label("")
        self._roaming_message.set_visible(False)

    def _sync_fee_timer(self, state: RoamingState) -> None:
        if not state.us_roaming_active:
            if self._roaming_timer_id is not None:
                GLib.source_remove(self._roaming_timer_id)
                self._roaming_timer_id = None
            self._fee_alert_box.set_visible(False)
            return
        if self._roaming_timer_id is None:
            delay = fee_alert_delay(self._roaming_rng)
            self._roaming_timer_id = GLib.timeout_add_seconds(delay, self._on_fee_alert_timeout)

    def _on_fee_alert_timeout(self) -> bool:
        self._roaming_timer_id = None
        state = self._current_roaming_state()
        if not state.us_roaming_active:
            self._fee_alert_box.set_visible(False)
            return False
        alert = maybe_fee_alert(state, self._roaming_rng)
        if alert is not None:
            self._fee_alert_label.set_label(f"{alert.title}: {alert.message}")
            self._fee_alert_box.set_visible(True)
        delay = fee_alert_delay(self._roaming_rng)
        self._roaming_timer_id = GLib.timeout_add_seconds(delay, self._on_fee_alert_timeout)
        return False

    def _on_fee_alert_dismissed(self, _button: Gtk.Button) -> None:
        self._fee_alert_box.set_visible(False)

    def _sync_cooldown_timer(self, state: RoamingState) -> None:
        if not state.cooldown_active:
            if self._cooldown_timer_id is not None:
                GLib.source_remove(self._cooldown_timer_id)
                self._cooldown_timer_id = None
            return
        if self._cooldown_timer_id is None:
            self._cooldown_timer_id = GLib.timeout_add_seconds(30, self._on_cooldown_tick)

    def _on_cooldown_tick(self) -> bool:
        self._cooldown_timer_id = None
        state = self._refresh_roaming()
        if not state.cooldown_active:
            self._hide_roaming_message()
        return False

    def _on_roaming_switch_toggled(self, switch: Gtk.Switch, _pspec: object) -> None:
        if self._updating_roaming_switch:
            return
        if switch.get_active():
            request = request_us_roaming()
            if not request.allowed:
                self._refresh_roaming(message=request.message)
                return
            self._show_tariff_dialog()
            return
        # Turning the switch off also cancels an open tariff dialog, so a stale
        # Accept click cannot turn roaming on after the switch is off.
        self._close_tariff_dialog()
        try:
            leave_us_roaming()
        except OSError:
            pass
        self._refresh_roaming()
        self._hide_roaming_message()

    def _on_roaming_reset_clicked(self, _button: Gtk.Button) -> None:
        try:
            reset_roaming()
        except OSError:
            pass
        self._refresh_roaming(message=RESET_MESSAGE)

    def _show_tariff_dialog(self) -> None:
        if self._tariff_window is not None:
            self._tariff_window.present()
            return
        dialog = Gtk.Window(title=TARIFF_DIALOG_TITLE)
        dialog.set_transient_for(self)
        dialog.set_modal(False)
        dialog.set_default_size(560, -1)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(20)
        box.set_margin_bottom(20)
        box.set_margin_start(22)
        box.set_margin_end(22)
        box.append(make_pill("(Simulated)", "sim"))
        box.append(make_text_label(TARIFF_HEADER, classes=("vt-card-title",)))
        box.append(make_text_label(TARIFF_BODY, classes=("vt-body",)))
        box.append(make_text_label(ROAMING_NOTICE, classes=("vt-muted",)))

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        buttons.set_halign(Gtk.Align.END)
        decline = make_button(DECLINE_LABEL)
        decline.connect("clicked", self._on_tariffs_declined)
        buttons.append(decline)
        accept = make_button(ACCEPT_LABEL, primary=True)
        accept.connect("clicked", self._on_tariffs_accepted)
        buttons.append(accept)
        box.append(buttons)

        dialog.set_child(box)
        dialog.connect("close-request", self._on_tariff_dialog_closed)
        self._tariff_window = dialog
        dialog.present()

    def _close_tariff_dialog(self) -> None:
        dialog = self._tariff_window
        self._tariff_window = None
        if dialog is not None:
            dialog.destroy()

    def _on_tariff_dialog_closed(self, _window: Gtk.Window) -> bool:
        if self._tariff_window is None:
            return False
        self._tariff_window = None
        # Closing without a choice leaves US Roaming off and nothing stored.
        self._refresh_roaming()
        return False

    def _on_tariffs_accepted(self, _button: Gtk.Button) -> None:
        if self._tariff_window is None:
            return
        self._close_tariff_dialog()
        try:
            accept_tariffs()
        except RoamingCooldownError as exc:
            self._refresh_roaming(message=str(exc))
            return
        except OSError:
            self._refresh_roaming()
            return
        self._refresh_roaming(message=ACCEPTED_MESSAGE)

    def _on_tariffs_declined(self, _button: Gtk.Button) -> None:
        if self._tariff_window is None:
            return
        self._close_tariff_dialog()
        try:
            decline_tariffs()
        except RoamingCooldownError as exc:
            self._refresh_roaming(message=str(exc))
            return
        except OSError:
            self._refresh_roaming()
            return
        self._refresh_roaming(message=DECLINED_MESSAGE)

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

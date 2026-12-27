"""VOTUSTEL Support Centre: fictional queues, chat and troubleshooting (satire).

Nothing in this app contacts a real support service. Every section is local,
template-driven, and marked as fictional.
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

from votustel_core.identity import SATIRE_NOTICE
from votustel_core.support import (
    ISSUES,
    POINT_NEMO_LABEL,
    QueueTicket,
    SupportSession,
    queue_by_id,
)

APP_ID = "org.votustel.SupportCentre"

ISSUE_LABELS: dict[str, str] = {
    "no-internet": "No internet (imaginary)",
    "slow-speeds": "Slow speeds (imaginary)",
    "mobile-signal": "Mobile signal (imaginary)",
    "bill-shock": "Bill shock (imaginary)",
    "cancel": "I want to cancel (imaginary)",
}


class SupportCentreWindow(Adw.ApplicationWindow):
    def __init__(self, application: Adw.Application) -> None:
        super().__init__(application=application, title="VOTUSTEL Support Centre")
        self.set_default_size(1000, 900)
        self.set_size_request(640, 560)

        self._session = SupportSession()
        self._queues = self._session.list_queues()
        self._ticket: QueueTicket | None = None
        self._point_nemo_window: Gtk.Window | None = None

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.append(
            make_header(
                "Support Centre",
                "Fictional queues. Imaginary hold music. Real satire.",
            )
        )
        scroller, content = make_scrolled_content(980)
        root.append(scroller)
        self.set_content(root)

        content.append(
            make_banner(
                "SATIRE ONLY - This is a fictional support desk. It cannot open, change, or fix a real service request. "
                "If you have a real problem, contact your real provider's official support channels.",
                "satire",
                "dialog-warning-symbolic",
            )
        )

        content.append(self._build_queue_card())
        content.append(self._build_chat_card())
        content.append(self._build_troubleshooting_card())
        content.append(self._build_point_nemo_card())

        content.append(
            make_text_label(
                "Responses, queues, wait times and the Point Nemo easter egg are generated locally from templates. "
                "No real support agent, call centre, telephone service or AI service is contacted.",
                classes=("vt-footer",),
            )
        )

        greeting = self._session.automated_reply("hello")
        self._append_chat("VOTUSTEL bot (fictional)", greeting)

    # ------------------------------------------------------------------
    # Simulated queues
    # ------------------------------------------------------------------

    def _build_queue_card(self) -> Gtk.Box:
        card = make_card()
        card.append(make_card_heading("Simulated call queues", "SATIRE", "satire"))
        card.append(
            make_text_label(
                "Join an imaginary queue and receive a random but repeatable-feeling wait. "
                "We are always experiencing high fictional call volumes.",
                classes=("vt-body",),
            )
        )

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        controls.set_hexpand(True)
        self._queue_dropdown = Gtk.DropDown.new_from_strings([q.name for q in self._queues])
        add_classes(self._queue_dropdown, "vt-dropdown")
        self._queue_dropdown.set_hexpand(True)
        self._queue_dropdown.set_selected(2 if len(self._queues) > 2 else 0)
        controls.append(self._queue_dropdown)

        self._join_button = make_button("Join fictional queue", primary=True)
        self._join_button.connect("clicked", self._on_join_clicked)
        controls.append(self._join_button)

        self._again_button = make_button("Check queue again")
        self._again_button.set_sensitive(False)
        self._again_button.connect("clicked", self._on_again_clicked)
        controls.append(self._again_button)
        card.append(controls)

        row, self._queue_name = make_kv_row("Queue", "Not in a fictional queue yet")
        card.append(row)
        row, self._queue_position = make_kv_row("Position", "-")
        card.append(row)
        row, self._queue_wait = make_kv_row("Estimated wait", "-")
        card.append(row)
        row, self._queue_reference = make_kv_row("Reference", "-")
        card.append(row)
        row, self._queue_update = make_kv_row("Update", "Press 'Join fictional queue' to begin.")
        card.append(row)
        return card

    def _update_ticket_rows(self, ticket: QueueTicket) -> None:
        self._queue_name.set_label(ticket.queue_name)
        self._queue_position.set_label(f"{ticket.position} (imaginary)")
        self._queue_wait.set_label(f"{ticket.wait_minutes} minutes (made up)")
        self._queue_reference.set_label(f"{ticket.reference} (fictional)")

    def _on_join_clicked(self, _button: Gtk.Button) -> None:
        index = self._queue_dropdown.get_selected()
        if index == Gtk.INVALID_LIST_POSITION or index < 0 or index >= len(self._queues):
            index = 0
        queue = self._queues[index]
        try:
            ticket = self._session.join_queue(queue.id)
        except ValueError:
            return
        self._ticket = ticket
        self._update_ticket_rows(ticket)
        self._queue_update.set_label(
            "You joined a fictional queue. Please imagine holding music with a saxophone."
        )
        self._again_button.set_sensitive(True)

    def _on_again_clicked(self, _button: Gtk.Button) -> None:
        if self._ticket is None:
            return
        self._ticket = self._session.refresh_ticket(self._ticket)
        self._update_ticket_rows(self._ticket)
        notice = self._ticket.notice.split(" | ")[-1]
        self._queue_update.set_label(notice)

    # ------------------------------------------------------------------
    # Fictional chat
    # ------------------------------------------------------------------

    def _build_chat_card(self) -> Gtk.Box:
        card = make_card()
        card.append(make_card_heading("Fictional chat", "SATIRE", "satire"))
        note = make_text_label(
            "Replies come from a local template script. There is no real agent and no AI on the other end. "
            "Do not send personal information.",
            classes=("vt-body",),
        )
        card.append(note)

        self._chat_scroller = Gtk.ScrolledWindow()
        self._chat_scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._chat_scroller.set_min_content_height(230)
        self._chat_scroller.set_hexpand(True)
        self._chat_scroller.set_vexpand(True)

        self._chat_view = Gtk.TextView()
        self._chat_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._chat_view.set_editable(False)
        self._chat_view.set_cursor_visible(False)
        self._chat_view.set_left_margin(10)
        self._chat_view.set_right_margin(10)
        self._chat_view.set_top_margin(10)
        self._chat_view.set_bottom_margin(10)
        add_classes(self._chat_view, "vt-chat")
        self._chat_buffer = self._chat_view.get_buffer()
        self._chat_scroller.set_child(self._chat_view)
        card.append(self._chat_scroller)

        entry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        entry_row.set_hexpand(True)
        self._chat_entry = Gtk.Entry()
        self._chat_entry.set_placeholder_text("Type a message for the fictional bot...")
        self._chat_entry.set_hexpand(True)
        self._chat_entry.connect("activate", self._on_chat_send)
        entry_row.append(self._chat_entry)
        send = make_button("Send", primary=True)
        send.connect("clicked", self._on_chat_send)
        entry_row.append(send)
        card.append(entry_row)
        return card

    def _append_chat(self, speaker: str, text: str) -> None:
        self._chat_buffer.insert(
            self._chat_buffer.get_end_iter(), f"{speaker}: {text}\n\n"
        )
        GLib.idle_add(self._scroll_chat_to_end)

    def _scroll_chat_to_end(self) -> bool:
        adjustment = self._chat_scroller.get_vadjustment()
        adjustment.set_value(adjustment.get_upper())
        return False

    def _on_chat_send(self, _widget: Gtk.Widget) -> None:
        message = self._chat_entry.get_text().strip()
        if not message:
            return
        self._chat_entry.set_text("")
        self._append_chat("You", message)
        self._append_chat("VOTUSTEL bot (fictional)", self._session.automated_reply(message))
        self._chat_entry.grab_focus()

    # ------------------------------------------------------------------
    # Fictional troubleshooting assistant
    # ------------------------------------------------------------------

    def _build_troubleshooting_card(self) -> Gtk.Box:
        card = make_card()
        card.append(
            make_card_heading("Fictional troubleshooting assistant", "SATIRE", "satire")
        )
        card.append(
            make_text_label(
                "Pick an imaginary problem. The assistant will generate satirical steps; it does not run any real diagnostics.",
                classes=("vt-body",),
            )
        )
        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        controls.set_hexpand(True)
        self._issue_dropdown = Gtk.DropDown.new_from_strings(
            [ISSUE_LABELS[key] for key in ISSUES]
        )
        add_classes(self._issue_dropdown, "vt-dropdown")
        self._issue_dropdown.set_hexpand(True)
        controls.append(self._issue_dropdown)
        generate = make_button("Generate fictional steps", primary=True)
        generate.connect("clicked", self._on_generate_steps)
        controls.append(generate)
        card.append(controls)

        self._steps_label = make_text_label(
            "Choose an imaginary problem and press the button.",
            classes=("vt-body",),
            selectable=True,
        )
        card.append(self._steps_label)
        return card

    def _on_generate_steps(self, _button: Gtk.Button) -> None:
        index = self._issue_dropdown.get_selected()
        if index == Gtk.INVALID_LIST_POSITION or index < 0 or index >= len(ISSUES):
            index = 0
        try:
            plan = self._session.troubleshoot(ISSUES[index])
        except ValueError:
            return
        lines = [plan.title, ""]
        for number, step in enumerate(plan.steps, start=1):
            lines.append(f"{number}. {step}")
        lines.extend(["", plan.closing, "", plan.notice])
        self._steps_label.set_label("\n".join(lines))

    # ------------------------------------------------------------------
    # Easter egg: Call International Call Centre (Point Nemo)
    # ------------------------------------------------------------------

    def _build_point_nemo_card(self) -> Gtk.Box:
        card = make_card("vt-card-sim")
        card.append(
            make_card_heading("International Call Centre (Point Nemo)", "SIMULATED", "sim")
        )
        card.append(
            make_text_label(
                "An easter egg. Nothing is dialled and no real call, network or telephone service is used.",
                classes=("vt-body",),
            )
        )
        self._point_nemo_button = make_button(POINT_NEMO_LABEL)
        self._point_nemo_button.set_halign(Gtk.Align.START)
        self._point_nemo_button.connect("clicked", self._on_point_nemo_clicked)
        card.append(self._point_nemo_button)
        return card

    def _on_point_nemo_clicked(self, _button: Gtk.Button) -> None:
        if self._point_nemo_window is not None:
            self._point_nemo_window.present()
            return
        call = self._session.call_point_nemo()

        window = Gtk.Window(title=call.title)
        window.set_transient_for(self)
        window.set_modal(False)
        window.set_default_size(680, -1)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(20)
        box.set_margin_bottom(20)
        box.set_margin_start(22)
        box.set_margin_end(22)
        box.append(make_pill("(Simulated)", "sim"))
        box.append(make_text_label(call.title, classes=("vt-card-title",)))
        box.append(make_text_label(call.routing, classes=("vt-body",), selectable=True))
        box.append(make_text_label(call.ping, classes=("vt-body",), selectable=True))
        box.append(make_text_label(call.wait, classes=("vt-body",), selectable=True))
        status_label = make_text_label(
            f"Agent status: {call.agent_status}", classes=("vt-satire-text",)
        )
        box.append(status_label)
        dropped_banner = make_banner(call.dropped, "sim", "dialog-warning-symbolic")
        dropped_banner.set_visible(False)
        box.append(dropped_banner)
        box.append(make_text_label(call.notice, classes=("vt-muted",)))

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        buttons.set_halign(Gtk.Align.END)
        hang_up = make_button(call.hang_up_label)
        hang_up.set_tooltip_text("Close this simulated call screen")
        hang_up.connect("clicked", lambda _button, w=window: w.close())
        buttons.append(hang_up)
        box.append(buttons)
        window.set_child(box)

        timers: dict[str, int | None] = {"drop": None}

        def show_drop() -> bool:
            timers["drop"] = None
            dropped_banner.set_visible(True)
            return False

        def on_close(_window: Gtk.Window) -> bool:
            if timers["drop"] is not None:
                GLib.source_remove(timers["drop"])
                timers["drop"] = None
            self._point_nemo_window = None
            return False

        window.connect("close-request", on_close)
        self._point_nemo_window = window
        timers["drop"] = GLib.timeout_add_seconds(4, show_drop)
        window.present()


class SupportCentreApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self._window: SupportCentreWindow | None = None

    def do_activate(self) -> None:  # Gtk.Application vfunc
        set_votustel_dark()
        load_css()
        if self._window is None:
            self._window = SupportCentreWindow(self)
        self._window.present()


def main() -> int:
    GLib.set_application_name("VOTUSTEL Support Centre")
    app = SupportCentreApplication()
    return int(app.run(None))


if __name__ == "__main__":
    raise SystemExit(main())

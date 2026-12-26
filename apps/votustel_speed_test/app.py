"""VOTUSTEL Speed Test: real speed measurements with a separate satire card.

The KPI tiles show only real measurements from SpeedTester. The joke lives in
its own amber card and never edits the numbers.
"""

from __future__ import annotations

import threading
from typing import Callable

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
    make_pill,
    make_scrolled_content,
    make_text_label,
    set_votustel_dark,
)

from votustel_core.speedtest import (
    DEFAULT_BASE_URL,
    SpeedTester,
    SpeedTestResult,
    satirical_commentary,
)

APP_ID = "org.votustel.SpeedTest"

PRESETS: tuple[tuple[str, int, int, int], ...] = (
    ("Quick - 3 MB down / 1 MB up / 4 probes", 3_000_000, 1_000_000, 4),
    ("Standard - 10 MB down / 2 MB up / 6 probes", 10_000_000, 2_000_000, 6),
    ("Thorough - 25 MB down / 5 MB up / 8 probes", 25_000_000, 5_000_000, 8),
)

DASH = "\u2014"


class SpeedTestWindow(Adw.ApplicationWindow):
    def __init__(self, application: Adw.Application) -> None:
        super().__init__(application=application, title="VOTUSTEL Speed Test")
        self.set_default_size(1000, 860)
        self.set_size_request(640, 560)

        self._running = False
        self._pulse_id: int | None = None
        self._kpi_values: dict[str, Gtk.Label] = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.append(
            make_header(
                "Speed Test",
                "Real numbers first. Jokes clearly separated.",
            )
        )
        scroller, content = make_scrolled_content(980)
        root.append(scroller)
        self.set_content(root)

        content.append(
            make_banner(
                "REAL MEASUREMENTS - This app tests your actual connection over HTTPS using Cloudflare's public "
                "speed-test endpoints. The test transfers data and contacts speed.cloudflare.com.",
                "real",
                "network-transmit-receive-symbolic",
            )
        )
        content.append(self._build_real_card())
        content.append(self._build_commentary_card())

        content.append(
            make_text_label(
                "Packet loss here is the share of HTTPS latency probes that failed. It is not an ICMP or UDP measurement. "
                "VOTUSTEL does not upload your results anywhere; the test requests go directly to the server shown above.",
                classes=("vt-footer",),
            )
        )

    # ------------------------------------------------------------------
    # Real measurements card
    # ------------------------------------------------------------------

    def _build_real_card(self) -> Gtk.Box:
        card = make_card("vt-card-real")
        card.append(make_card_heading("Real measurements", "REAL", "real"))

        intro = make_text_label(
            "Latency probes run first, then one download and one upload. If the network cannot be reached, "
            "the test reports a failure and does not invent a result.",
            classes=("vt-body",),
        )
        card.append(intro)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        controls.set_hexpand(True)
        self._preset_dropdown = Gtk.DropDown.new_from_strings([preset[0] for preset in PRESETS])
        add_classes(self._preset_dropdown, "vt-dropdown")
        self._preset_dropdown.set_hexpand(True)
        self._preset_dropdown.set_selected(1)
        controls.append(self._preset_dropdown)
        self._start_button = make_button("Start real speed test", primary=True)
        self._start_button.connect("clicked", self._on_start_clicked)
        controls.append(self._start_button)
        card.append(controls)

        status_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self._spinner = Gtk.Spinner()
        self._spinner.set_visible(False)
        self._spinner.set_valign(Gtk.Align.CENTER)
        status_row.append(self._spinner)
        status_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        status_box.set_hexpand(True)
        self._status_label = make_text_label(
            "Ready. No test is running.", classes=("vt-body",), wrap=True
        )
        self._server_label = make_text_label(
            f"Server: {DEFAULT_BASE_URL}", classes=("vt-muted",), wrap=True
        )
        status_box.append(self._status_label)
        status_box.append(self._server_label)
        status_row.append(status_box)
        card.append(status_row)

        self._progress = Gtk.ProgressBar()
        self._progress.set_pulse_step(0.07)
        self._progress.set_visible(False)
        self._progress.set_hexpand(True)
        card.append(self._progress)

        self._error_label = make_text_label("", classes=("vt-banner-error",), wrap=True)
        self._error_label.set_margin_top(4)
        self._error_label.set_visible(False)
        card.append(self._error_label)

        grid = Gtk.Grid()
        grid.set_column_homogeneous(True)
        grid.set_row_homogeneous(True)
        grid.set_column_spacing(12)
        grid.set_row_spacing(12)
        grid.set_hexpand(True)

        kpis = (
            ("download", "Download · Mbps", "real download"),
            ("upload", "Upload · Mbps", "real upload"),
            ("latency_avg", "Latency (avg) · ms", "real HTTPS probes"),
            ("latency_min", "Latency (min) · ms", "real HTTPS probes"),
            ("jitter", "Jitter · ms", "between consecutive probes"),
            ("loss", "Packet loss · %", "failed HTTPS probes"),
        )
        for index, (key, caption, _note) in enumerate(kpis):
            tile, value = self._make_kpi(caption, DASH)
            self._kpi_values[key] = value
            grid.attach(tile, index % 3, index // 3, 1, 1)
        card.append(grid)
        return card

    def _make_kpi(self, caption: str, initial: str) -> tuple[Gtk.Box, Gtk.Label]:
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        add_classes(tile, "vt-kpi")
        tile.set_hexpand(True)
        tile.set_valign(Gtk.Align.FILL)
        label = make_text_label(caption, classes=("vt-kpi-label",), wrap=False)
        value = make_text_label(initial, classes=("vt-kpi-value",), wrap=False, selectable=True)
        tile.append(label)
        tile.append(value)
        return tile, value

    def _reset_kpis(self) -> None:
        for value in self._kpi_values.values():
            value.set_label(DASH)

    def _set_results(self, result: SpeedTestResult) -> None:
        self._kpi_values["download"].set_label(f"{result.download_mbps:.2f}")
        self._kpi_values["upload"].set_label(f"{result.upload_mbps:.2f}")
        self._kpi_values["latency_avg"].set_label(f"{result.latency_avg_ms:.2f}")
        self._kpi_values["latency_min"].set_label(f"{result.latency_min_ms:.2f}")
        self._kpi_values["jitter"].set_label(f"{result.jitter_ms:.2f}")
        self._kpi_values["loss"].set_label(f"{result.packet_loss_percent:.1f}")

    def _set_phase(self, message: str) -> bool:
        if self._running:
            self._status_label.set_label(message)
        return False

    def _pulse_tick(self) -> bool:
        if not self._running:
            self._pulse_id = None
            return False
        self._progress.pulse()
        return True

    def _on_start_clicked(self, _button: Gtk.Button) -> None:
        if self._running:
            return
        index = self._preset_dropdown.get_selected()
        if index == Gtk.INVALID_LIST_POSITION or index < 0 or index >= len(PRESETS):
            index = 1
        _label, download_bytes, upload_bytes, latency_samples = PRESETS[index]

        self._running = True
        self._reset_kpis()
        self._start_button.set_sensitive(False)
        self._preset_dropdown.set_sensitive(False)
        self._error_label.set_visible(False)
        self._status_label.set_label("Starting real speed test...")
        self._server_label.set_label(f"Server: {DEFAULT_BASE_URL}")
        self._spinner.set_visible(True)
        self._spinner.start()
        self._progress.set_visible(True)
        self._commentary_label.set_label(
            "A real test is running. The fictional comment will appear only after real numbers exist."
        )
        self._pulse_id = GLib.timeout_add(110, self._pulse_tick)

        def phase_from_worker(message: str) -> None:
            GLib.idle_add(self._set_phase, message)

        def worker() -> None:
            try:
                tester = SpeedTester(
                    download_bytes=download_bytes,
                    upload_bytes=upload_bytes,
                    latency_samples=latency_samples,
                    on_phase=phase_from_worker,
                )
                result = tester.run()
            except Exception as exc:  # reported honestly in the window
                message = str(exc) or exc.__class__.__name__
                if not message.lower().startswith(("all ", "download ", "upload ")):
                    message = f"Unexpected speed test error: {message}"
                GLib.idle_add(self._finish_error, message)
            else:
                GLib.idle_add(self._finish_ok, result)

        threading.Thread(target=worker, name="votustel-speedtest", daemon=True).start()

    def _stop_activity(self) -> None:
        self._running = False
        if self._pulse_id is not None:
            try:
                GLib.source_remove(self._pulse_id)
            except Exception:
                pass
            self._pulse_id = None
        self._spinner.stop()
        self._spinner.set_visible(False)
        self._progress.set_visible(False)
        self._start_button.set_sensitive(True)
        self._preset_dropdown.set_sensitive(True)

    def _finish_ok(self, result: SpeedTestResult) -> bool:
        self._stop_activity()
        self._set_results(result)
        self._status_label.set_label(
            f"Finished at {result.measured_at}. These are real measurements."
        )
        self._server_label.set_label(
            f"Server: {result.server} | {result.download_bytes:,} bytes down, {result.upload_bytes:,} bytes up, "
            f"{result.successful_latency_probes}/{result.latency_samples} latency probes succeeded"
        )
        self._error_label.set_visible(False)
        self._commentary_label.set_label(satirical_commentary(result))
        return False

    def _finish_error(self, message: str) -> bool:
        self._stop_activity()
        self._reset_kpis()
        self._status_label.set_label("Speed test failed. No result was invented.")
        self._error_label.set_label(message)
        self._error_label.set_visible(True)
        self._commentary_label.set_label(
            "No real result exists, so there is no fictional comment about it yet. Check your connection and try again."
        )
        return False

    # ------------------------------------------------------------------
    # Satire card (kept visually and logically separate)
    # ------------------------------------------------------------------

    def _build_commentary_card(self) -> Gtk.Box:
        card = make_card("vt-card-satire")
        card.append(make_card_heading("VOTUSTEL commentary", "SATIRE", "satire"))
        note = make_text_label(
            "This card is a joke about the real result above. It never changes, replaces, or hides the measurements.",
            classes=("vt-body",),
        )
        card.append(note)
        self._commentary_label = make_text_label(
            "Run a real speed test. A fictional comment about the real result will appear here.",
            classes=("vt-satire-text",),
            selectable=True,
        )
        card.append(self._commentary_label)
        return card


class SpeedTestApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self._window: SpeedTestWindow | None = None

    def do_activate(self) -> None:  # Gtk.Application vfunc
        set_votustel_dark()
        load_css()
        if self._window is None:
            self._window = SpeedTestWindow(self)
        self._window.present()


def main() -> int:
    GLib.set_application_name("VOTUSTEL Speed Test")
    app = SpeedTestApplication()
    return int(app.run(None))


if __name__ == "__main__":
    raise SystemExit(main())

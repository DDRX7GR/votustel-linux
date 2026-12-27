"""GTK 4 / libadwaita window for the VOTUSTEL Updater."""

from __future__ import annotations

import shutil
import sys
import tempfile
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from .core import (  # noqa: E402
    ALL_SOURCES_FAILED_MESSAGE,
    DISCLAIMER_LINE,
    PROJECT_URL,
    RESUME_MESSAGE,
    ROUTINE_UPDATE_INTERVAL_DAYS,
    V1_RELEASE_URL,
    AllSourcesFailed,
    ChecksumMismatch,
    DownloadError,
    InstallResult,
    InstalledVersion,
    ReleaseInfo,
    ResumeResult,
    SecurityUpdateStatus,
    UpdateCheck,
    UpdateError,
    UpdaterCliOptions,
    check_for_update,
    check_ubuntu_security_updates,
    clear_pending_update,
    decide_app_update_check,
    discard_invalid_pending_update,
    dismiss_iso_reminder,
    download_update,
    has_pending_update,
    install_verified_update,
    installed_votustel_version,
    iso_age_reminder,
    load_peripheral_answers,
    parse_cli_options,
    record_check_time,
    resume_pending_update,
    save_pending_update,
    save_peripheral_answer,
    security_alert_message,
)  # noqa: E402
from .drivers import (  # noqa: E402
    CHASSIS_DESKTOP,
    CHASSIS_LAPTOP,
    MODE_DESKTOP_LABEL,
    MODE_LABELS,
    MODE_LAPTOP_LABEL,
    brand_question,
    build_driver_queue,
    detect_chassis,
    detect_internal_hardware,
    entries_for_brand,
    hardware_summary,
    initial_optional_selection,
    peripheral_brands,
    uncheck_all_optional,
)

APP_ID = "org.votustel.Updater"
ICON_NAME = "org.votustel.Updater"
ALIAS_ICON_NAME = "votustel-updater"


def _add_classes(widget: Gtk.Widget, *names: str) -> Gtk.Widget:
    for name in names:
        if name:
            widget.add_css_class(name)
    return widget


def _label(
    text: str = "",
    *,
    classes: tuple[str, ...] = (),
    wrap: bool = True,
    selectable: bool = False,
    xalign: float = 0.0,
) -> Gtk.Label:
    widget = Gtk.Label(label=text)
    widget.set_xalign(xalign)
    widget.set_wrap(wrap)
    widget.set_selectable(selectable)
    _add_classes(widget, *classes)
    return widget


def _card(*classes: str) -> Gtk.Box:
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    _add_classes(card, "vt-card", *classes)
    return card


class UpdaterWindow(Adw.ApplicationWindow):
    def __init__(
        self,
        application: Adw.Application,
        options: UpdaterCliOptions | None = None,
    ) -> None:
        super().__init__(application=application, title="VOTUSTEL Updater")
        self.set_default_size(960, 900)
        self.set_size_request(640, 560)

        self._options = options or UpdaterCliOptions()
        self._installed: InstalledVersion | None = None
        self._pending_release: ReleaseInfo | None = None
        self._pending_source = ""
        self._working = False
        self._temp_dir: Path | None = None
        self._resume_temp_dir: Path | None = None
        self._resumed_pending = None
        self._resumed_deb_path: Path | None = None
        self._resumed_verified = False
        self._iso_reminder = None
        self._updating_driver_widgets = False

        # Chassis and internal hardware are detected with zero clicks.
        self._chassis = detect_chassis(force=self._options.force_chassis)
        self._devices = detect_internal_hardware()
        self._answers = load_peripheral_answers()
        self._optional_checked = initial_optional_selection(
            self._chassis.mode, self._answers
        )
        self._brand_buttons: dict[str, tuple[Gtk.Button, Gtk.Button]] = {}
        self._driver_checkbuttons: dict[str, Gtk.CheckButton] = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.append(self._build_header())
        root.append(self._build_toolbar())
        scroller, content = self._make_scroller()
        root.append(scroller)
        self.set_content(root)

        self._build_banners(content)
        self._build_installed_card(content)
        self._build_update_card(content)
        self._build_driver_card(content)
        self._build_links_card(content)

        self._refresh_driver_widgets()
        self.connect("close-request", self._on_close_request)
        self._load_installed_version()
        self._startup_tasks()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build_header(self) -> Gtk.Box:
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        _add_classes(header, "vt-header")

        image = Gtk.Image.new_from_icon_name(ICON_NAME)
        image.set_pixel_size(48)
        image.set_valign(Gtk.Align.CENTER)
        header.append(image)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        text_box.set_valign(Gtk.Align.CENTER)
        text_box.set_hexpand(True)
        text_box.append(_label("VOTUSTEL Updater", classes=("vt-title",), wrap=False))
        text_box.append(
            _label(
                "Smart anti-bloat update checks for VOTUSTEL Linux. No background service runs while the window is closed.",
                classes=("vt-subtitle",),
            )
        )
        header.append(text_box)
        return header

    def _build_toolbar(self) -> Gtk.Box:
        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        _add_classes(toolbar, "vt-toolbar")

        toolbar.append(
            _label("Chassis mode", classes=("vt-kv-key",), wrap=False)
        )
        self._mode_dropdown = Gtk.DropDown.new_from_strings(list(MODE_LABELS))
        self._mode_dropdown.set_valign(Gtk.Align.CENTER)
        self._mode_dropdown.set_selected(
            0 if self._chassis.mode == CHASSIS_LAPTOP else 1
        )
        self._mode_dropdown.set_tooltip_text(
            "Switch between Laptop (Mobility Mode) and Desktop (Anti-Bloat Mode) for testing."
        )
        self._mode_dropdown.connect("notify::selected", self._on_mode_changed)
        toolbar.append(self._mode_dropdown)

        self._mode_detail_label = _label(
            self._chassis.detail, classes=("vt-muted",)
        )
        self._mode_detail_label.set_hexpand(True)
        toolbar.append(self._mode_detail_label)

        self._uncheck_button = Gtk.Button(label="Uncheck Drivers")
        _add_classes(
            self._uncheck_button, "destructive-action", "vt-uncheck-button"
        )
        self._uncheck_button.set_valign(Gtk.Align.CENTER)
        self._uncheck_button.set_tooltip_text(
            "Clear all optional external and network peripheral drivers in one click."
        )
        self._uncheck_button.connect("clicked", self._on_uncheck_drivers)
        toolbar.append(self._uncheck_button)
        return toolbar

    def _make_scroller(self) -> tuple[Gtk.ScrolledWindow, Gtk.Box]:
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(980)
        clamp.set_tightening_threshold(720)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        content.set_margin_top(22)
        content.set_margin_bottom(26)
        content.set_margin_start(22)
        content.set_margin_end(22)
        clamp.set_child(content)
        scroller.set_child(clamp)
        return scroller, content

    def _build_banners(self, content: Gtk.Box) -> None:
        # Soft ISO age reminder: dismissible and never blocks anything.
        self._iso_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        _add_classes(self._iso_box, "vt-banner", "vt-banner-warning")
        self._iso_label = _label("", classes=("vt-banner-label",))
        self._iso_label.set_hexpand(True)
        self._iso_box.append(self._iso_label)
        iso_dismiss = Gtk.Button(label="Dismiss")
        iso_dismiss.set_valign(Gtk.Align.CENTER)
        iso_dismiss.connect("clicked", self._on_dismiss_iso)
        self._iso_box.append(iso_dismiss)
        self._iso_box.set_visible(False)
        content.append(self._iso_box)

        # Ubuntu security warning banner. Read-only: never installs anything.
        self._security_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        _add_classes(self._security_box, "vt-banner", "vt-banner-warning")
        self._security_label = _label("", classes=("vt-banner-label",), selectable=True)
        self._security_label.set_hexpand(True)
        self._security_box.append(self._security_label)
        self._security_box.set_visible(False)
        content.append(self._security_box)

        # Queued update resume banner.
        self._resume_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        _add_classes(self._resume_box, "vt-banner", "vt-banner-ok")
        self._resume_label = _label("", classes=("vt-banner-label",))
        self._resume_label.set_hexpand(True)
        self._resume_box.append(self._resume_label)
        self._resume_box.set_visible(False)
        content.append(self._resume_box)

    def _build_installed_card(self, content: Gtk.Box) -> None:
        card = _card()
        card.append(_label("Installed VOTUSTEL version", classes=("vt-card-title",), wrap=False))

        self._installed_label = _label(
            "Reading installed version...",
            classes=("vt-heading",),
            wrap=False,
            selectable=True,
        )
        card.append(self._installed_label)
        self._source_label = _label("", classes=("vt-muted",))
        card.append(self._source_label)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self._check_button = Gtk.Button(label="Check for updates")
        self._check_button.add_css_class("suggested-action")
        self._check_button.set_valign(Gtk.Align.CENTER)
        self._check_button.connect("clicked", self._on_check_clicked)
        controls.append(self._check_button)

        self._spinner = Gtk.Spinner()
        self._spinner.set_visible(False)
        self._spinner.set_valign(Gtk.Align.CENTER)
        controls.append(self._spinner)

        self._status_label = _label(
            "Ready. Click Check for updates to check the update sources for the latest VOTUSTEL update package.",
            classes=("vt-body",),
        )
        self._status_label.set_hexpand(True)
        controls.append(self._status_label)
        card.append(controls)

        self._answer_label = _label("", classes=("vt-muted",), selectable=True)
        card.append(self._answer_label)

        self._error_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        _add_classes(self._error_box, "vt-banner", "vt-banner-error")
        self._error_label = _label("", classes=("vt-banner-label",), selectable=True)
        self._error_label.set_hexpand(True)
        self._error_box.append(self._error_label)
        self._error_box.set_visible(False)
        card.append(self._error_box)

        self._security_status_label = _label(
            f"Ubuntu security updates are checked immediately on every run, with no delay. "
            f"VOTUSTEL Updater only reports them and leaves installing to Ubuntu's own updater.",
            classes=("vt-muted",),
        )
        card.append(self._security_status_label)
        card.append(
            _label(
                "The version comes from the installed VOTUSTEL package or the VOTUSTEL identity module. "
                f"Routine VOTUSTEL checks run at most once every {ROUTINE_UPDATE_INTERVAL_DAYS} days; "
                "a manual check always runs now.",
                classes=("vt-footer",),
            )
        )
        content.append(card)

    def _build_update_card(self, content: Gtk.Box) -> None:
        self._update_card = _card()
        heading_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        heading_row.append(_label("Update available", classes=("vt-card-title",), wrap=False))
        heading_row.append(self._make_pill("NEWER VERSION"))
        self._update_card.append(heading_row)

        self._update_heading = _label("", classes=("vt-heading",), selectable=True)
        self._update_card.append(self._update_heading)

        self._notes_caption = _label("Release notes", classes=("vt-kv-key",), wrap=False)
        self._update_card.append(self._notes_caption)
        self._notes_label = _label("", classes=("vt-notes",), selectable=True)
        self._update_card.append(self._notes_label)

        self._checksum_label = _label("", classes=("vt-muted",), selectable=True)
        self._update_card.append(self._checksum_label)

        self._update_card.append(
            _label(
                "After you agree, the updater downloads this release's .deb and checks its SHA-256 "
                "before installing it. Only that VOTUSTEL .deb is installed. Ubuntu packages, "
                "Ubuntu repositories and security updates are left to the system updater.",
                classes=("vt-muted",),
            )
        )

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self._install_button = Gtk.Button(label="Download and install update")
        self._install_button.add_css_class("suggested-action")
        self._install_button.connect("clicked", self._on_install_clicked)
        actions.append(self._install_button)

        self._resume_install_button = Gtk.Button(label="Install update")
        self._resume_install_button.add_css_class("suggested-action")
        self._resume_install_button.connect("clicked", self._on_resume_install_clicked)
        self._resume_install_button.set_visible(False)
        actions.append(self._resume_install_button)

        self._dismiss_button = Gtk.Button(label="Dismiss")
        self._dismiss_button.connect("clicked", self._on_dismiss_update)
        self._dismiss_button.set_visible(False)
        actions.append(self._dismiss_button)

        self._update_card.append(actions)
        self._update_card.set_visible(False)
        content.append(self._update_card)

    def _build_driver_card(self, content: Gtk.Box) -> None:
        self._driver_card = _card()
        heading_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        heading_row.append(_label("Driver queue", classes=("vt-card-title",), wrap=False))
        heading_row.append(self._make_pill("ZERO-CLICK INTERNAL"))
        self._driver_card.append(heading_row)

        self._chassis_label = _label("", classes=("vt-kv-value",))
        self._driver_card.append(self._chassis_label)

        self._hardware_label = _label("", classes=("vt-body",), selectable=True)
        self._driver_card.append(self._hardware_label)

        self._internal_label = _label("", classes=("vt-body",), selectable=True)
        self._driver_card.append(self._internal_label)

        self._driver_card.append(
            _label(
                "External and network peripherals (printers, USB adapters, VoIP / Bluetooth). "
                "These are optional choices. They are not detected automatically.",
                classes=("vt-kv-key",),
            )
        )

        self._peripheral_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for brand in peripheral_brands():
            group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            _add_classes(group, "vt-driver-group")
            question_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            question = _label(
                brand_question(brand), classes=("vt-body",), wrap=False
            )
            question.set_hexpand(True)
            question_row.append(question)
            yes_button = Gtk.Button(label="Yes")
            yes_button.connect("clicked", self._on_brand_answer, brand, True)
            question_row.append(yes_button)
            no_button = Gtk.Button(label="No")
            no_button.connect("clicked", self._on_brand_answer, brand, False)
            question_row.append(no_button)
            self._brand_buttons[brand] = (yes_button, no_button)
            group.append(question_row)
            for entry in entries_for_brand(brand):
                checkbox = Gtk.CheckButton(label=entry.name)
                checkbox.set_tooltip_text(entry.detail)
                checkbox.connect("toggled", self._on_driver_toggled, entry.id)
                self._driver_checkbuttons[entry.id] = checkbox
                group.append(checkbox)
            self._peripheral_box.append(group)
        self._driver_card.append(self._peripheral_box)

        self._queue_label = _label("", classes=("vt-body",), selectable=True)
        self._driver_card.append(self._queue_label)

        self._driver_status_label = _label("", classes=("vt-banner-label",))
        self._driver_status_label.set_visible(False)
        self._driver_card.append(self._driver_status_label)

        self._driver_card.append(
            _label(
                "Driver entries are a checklist only. VOTUSTEL Updater never installs drivers or "
                "Ubuntu packages; install Ubuntu packages with Ubuntu's own tools. The updater "
                "installs only the VOTUSTEL update .deb, and only after its SHA-256 check passes.",
                classes=("vt-footer",),
            )
        )
        content.append(self._driver_card)

    def _build_links_card(self, content: Gtk.Box) -> None:
        card = _card()
        card.append(_label("Project", classes=("vt-card-title",), wrap=False))

        project_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        project_caption = _label("Project link", classes=("vt-kv-key",), wrap=False)
        project_caption.set_size_request(120, -1)
        project_row.append(project_caption)
        project_link = Gtk.LinkButton.new_with_label(PROJECT_URL, PROJECT_URL)
        _add_classes(project_link, "vt-link")
        project_row.append(project_link)
        card.append(project_row)

        release_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        release_caption = _label("v1.1.0 release", classes=("vt-kv-key",), wrap=False)
        release_caption.set_size_request(120, -1)
        release_row.append(release_caption)
        release_link = Gtk.LinkButton.new_with_label(V1_RELEASE_URL, V1_RELEASE_URL)
        _add_classes(release_link, "vt-link")
        release_row.append(release_link)
        card.append(release_row)

        disclaimer = _label(
            DISCLAIMER_LINE,
            classes=("vt-disclaimer",),
            selectable=True,
        )
        card.append(disclaimer)
        card.append(
            _label(
                "No background service and no persistent daemon. Routine VOTUSTEL checks are paced "
                f"to at most once every {ROUTINE_UPDATE_INTERVAL_DAYS} days; a manual check runs at "
                "once. Ubuntu security updates are checked on every run and are never installed by "
                "the updater. The admin password is requested only when you install a verified "
                "VOTUSTEL update.",
                classes=("vt-footer",),
            )
        )
        content.append(card)

    @staticmethod
    def _make_pill(text: str) -> Gtk.Label:
        pill = Gtk.Label(label=text)
        pill.set_halign(Gtk.Align.START)
        pill.set_valign(Gtk.Align.CENTER)
        _add_classes(pill, "vt-pill")
        return pill

    # ------------------------------------------------------------------
    # Startup: ISO reminder, security check, pending resume, paced check
    # ------------------------------------------------------------------

    def _startup_tasks(self) -> None:
        self._load_iso_reminder()
        self._start_security_check()
        if discard_invalid_pending_update():
            self._status_label.set_label(
                "A stale or unreadable queued update file was removed."
            )
        if has_pending_update():
            self._start_resume_pending()
            return
        decision = decide_app_update_check(manual=False)
        if not decision.check:
            self._status_label.set_label(decision.reason)
            return
        if self._installed is not None:
            self._start_check(manual=False)

    def _load_iso_reminder(self) -> None:
        reminder = iso_age_reminder()
        self._iso_reminder = reminder
        if reminder is None:
            self._iso_box.set_visible(False)
            return
        self._iso_label.set_label(reminder.message)
        self._iso_box.set_visible(True)

    def _on_dismiss_iso(self, _button: Gtk.Button) -> None:
        reminder = self._iso_reminder
        if reminder is not None:
            dismiss_iso_reminder(reminder.build_date)
        self._iso_box.set_visible(False)

    def _start_security_check(self) -> None:
        def worker() -> None:
            try:
                status = check_ubuntu_security_updates()
            except Exception:  # noqa: BLE001 - never break the window
                status = SecurityUpdateStatus(
                    False,
                    message="Ubuntu security updates could not be checked on this system.",
                )
            GLib.idle_add(self._finish_security_check, status)

        threading.Thread(
            target=worker, name="votustel-updater-security", daemon=True
        ).start()

    def _finish_security_check(self, status: SecurityUpdateStatus) -> bool:
        if status.has_security_updates:
            self._security_label.set_label(security_alert_message(status))
            self._security_box.set_visible(True)
            self._security_status_label.set_label(
                f"{status.security_count} Ubuntu security "
                f"{'patch is' if status.security_count == 1 else 'patches are'} available. "
                "Install them with Ubuntu's own updater. VOTUSTEL Updater never installs Ubuntu packages."
            )
        else:
            self._security_box.set_visible(False)
            if status.checked:
                self._security_status_label.set_label(
                    "No Ubuntu security updates are pending. Ubuntu security updates are checked "
                    "immediately on every run and are never installed by VOTUSTEL Updater."
                )
            else:
                self._security_status_label.set_label(
                    status.message
                    or "Ubuntu security updates could not be checked on this system."
                )
        return False

    # ------------------------------------------------------------------
    # Installed version and status
    # ------------------------------------------------------------------

    def _load_installed_version(self) -> None:
        try:
            installed = installed_votustel_version()
        except UpdateError as exc:
            self._installed = None
            self._installed_label.set_label("Unknown")
            self._source_label.set_label("")
            self._show_error(str(exc))
            self._check_button.set_sensitive(False)
            return
        self._installed = installed
        self._installed_label.set_label(installed.raw)
        if installed.source == "dpkg":
            source_text = "Read from the installed VOTUSTEL package."
        else:
            source_text = "Read from the VOTUSTEL identity module."
        self._source_label.set_label(source_text)

    def _show_error(self, message: str) -> None:
        self._error_label.set_label(message)
        self._error_box.set_visible(True)

    def _hide_error(self) -> None:
        self._error_label.set_label("")
        self._error_box.set_visible(False)

    def _set_status_from_thread(self, text: str) -> bool:
        self._status_label.set_label(text)
        return False

    def _set_working(self, working: bool) -> None:
        self._working = working
        self._check_button.set_sensitive(not working and self._installed is not None)
        can_install = (
            not working
            and self._pending_release is not None
            and bool(self._pending_release.checksum)
            and self._resumed_pending is None
        )
        self._install_button.set_sensitive(can_install)
        can_resume = (
            not working
            and self._resumed_pending is not None
            and self._resumed_verified
            and self._resumed_deb_path is not None
        )
        self._resume_install_button.set_sensitive(can_resume)
        self._spinner.set_visible(working)
        if working:
            self._spinner.start()
        else:
            self._spinner.stop()

    # ------------------------------------------------------------------
    # Check for updates (manual always now; routine paced)
    # ------------------------------------------------------------------

    def _on_check_clicked(self, _button: Gtk.Button) -> None:
        self._start_check(manual=True)

    def _start_check(self, *, manual: bool) -> None:
        if self._working or self._installed is None:
            return
        decision = decide_app_update_check(manual=manual)
        if not decision.check:
            self._status_label.set_label(decision.reason)
            return
        self._hide_error()
        self._update_card.set_visible(False)
        self._pending_release = None
        self._answer_label.set_label("")
        self._set_working(True)
        self._status_label.set_label("Checking update sources...")

        installed = self._installed

        def worker() -> None:
            try:
                result = check_for_update(installed)
            except AllSourcesFailed:
                GLib.idle_add(self._finish_check_error, ALL_SOURCES_FAILED_MESSAGE)
            except Exception as exc:  # noqa: BLE001 - shown in the window
                GLib.idle_add(self._finish_check_error, str(exc) or exc.__class__.__name__)
            else:
                GLib.idle_add(self._finish_check, result)

        threading.Thread(
            target=worker, name="votustel-updater-check", daemon=True
        ).start()

    def _finish_check_error(self, message: str) -> bool:
        self._set_working(False)
        self._answer_label.set_label("")
        self._status_label.set_label("The update check failed.")
        self._show_error(message)
        return False

    def _reset_resume_state(self) -> None:
        self._resumed_pending = None
        self._resumed_deb_path = None
        self._resumed_verified = False
        self._resume_install_button.set_visible(False)
        self._install_button.set_visible(True)
        self._resume_box.set_visible(False)
        self._cleanup_resume_temp()

    def _finish_check(self, result: UpdateCheck) -> bool:
        self._set_working(False)
        try:
            record_check_time()
        except OSError:
            pass
        self._answer_label.set_label(
            f"Answer from {result.source}." if result.source else ""
        )
        self._pending_source = result.source
        if result.status == "up_to_date":
            self._pending_release = None
            self._update_card.set_visible(False)
            self._status_label.set_label("You are up to date")
            clear_pending_update()
            self._reset_resume_state()
            self._hide_error()
            return False
        if result.status == "no_update_asset":
            self._pending_release = None
            self._update_card.set_visible(False)
            clear_pending_update()
            self._reset_resume_state()
            self._status_label.set_label(result.message)
            return False
        if result.status != "update_available" or result.latest is None:
            self._status_label.set_label("No update information was returned.")
            return False

        release = result.latest
        self._reset_resume_state()
        self._pending_release = release
        self._dismiss_button.set_visible(True)
        self._update_heading.set_label(f"Version {release.version_text} is available")
        notes = release.notes.strip() or "This release has no release notes."
        self._notes_label.set_label(notes)
        if release.checksum:
            self._checksum_label.set_label(f"SHA-256: {release.checksum}")
            self._checksum_label.set_visible(True)
            self._status_label.set_label(
                "Review the release notes, then choose Download and install update."
            )
            self._install_button.set_sensitive(True)
            self._hide_error()
            try:
                save_pending_update(
                    release, reason="update_found", source=result.source
                )
            except (UpdateError, OSError):
                pass
        else:
            self._checksum_label.set_label("")
            self._checksum_label.set_visible(False)
            self._status_label.set_label(
                "The release notes do not contain a SHA-256 checksum."
            )
            self._install_button.set_sensitive(False)
            self._show_error(
                "No SHA-256 checksum was found in the release notes. "
                "The update cannot be downloaded or installed."
            )
        self._update_card.set_visible(True)
        return False

    # ------------------------------------------------------------------
    # Pending queue resume (no daemon: login autostart / NM dispatcher)
    # ------------------------------------------------------------------

    def request_pending_resume(self) -> None:
        """Resume a queued update when --resume-pending reaches an open window."""

        if self._working:
            return
        if discard_invalid_pending_update():
            self._status_label.set_label(
                "A stale or unreadable queued update file was removed."
            )
            return
        if not has_pending_update():
            return
        self._reset_resume_state()
        self._start_resume_pending()

    def _start_resume_pending(self) -> None:
        self._resume_label.set_label(RESUME_MESSAGE)
        self._resume_box.set_visible(True)
        self._set_working(True)
        self._status_label.set_label(
            f"{RESUME_MESSAGE}. Checking the queued update and its SHA-256..."
        )

        def worker() -> None:
            try:
                result = resume_pending_update()
            except Exception as exc:  # noqa: BLE001 - shown in the window
                GLib.idle_add(self._finish_resume_error, str(exc) or exc.__class__.__name__)
            else:
                GLib.idle_add(self._finish_resume, result)

        threading.Thread(
            target=worker, name="votustel-updater-resume", daemon=True
        ).start()

    def _finish_resume_error(self, message: str) -> bool:
        self._set_working(False)
        self._resume_label.set_label(RESUME_MESSAGE)
        self._resume_box.set_visible(True)
        self._status_label.set_label("The queued update could not be resumed yet.")
        self._show_error(message)
        return False

    def _finish_resume(self, result: ResumeResult) -> bool:
        pending = result.pending
        if pending is None:
            self._resume_box.set_visible(False)
            self._status_label.set_label("No queued update is pending.")
            self._set_working(False)
            return False

        self._resume_label.set_label(RESUME_MESSAGE)
        self._resume_box.set_visible(True)
        self._resumed_pending = pending
        self._resumed_verified = result.verified
        self._resumed_deb_path = result.deb_path
        if result.deb_path is not None:
            self._resume_temp_dir = result.deb_path.parent
        try:
            release = pending.to_release()
        except UpdateError as exc:
            self._pending_release = None
            self._update_heading.set_label("Queued update cannot be installed")
            self._notes_label.set_label(str(exc))
            self._checksum_label.set_label(f"SHA-256: {pending.checksum}")
            self._checksum_label.set_visible(True)
            self._install_button.set_visible(False)
            self._resume_install_button.set_visible(False)
            self._dismiss_button.set_visible(True)
            self._update_card.set_visible(True)
            self._status_label.set_label(
                "The queued update is not valid. Click Dismiss to clear it."
            )
            self._show_error(str(exc))
            self._set_working(False)
            return False
        self._pending_release = release
        self._pending_source = pending.source
        self._update_heading.set_label(f"Version {release.version_text} is available")
        self._notes_label.set_label(
            release.notes.strip() or "This release has no release notes."
        )
        self._checksum_label.set_label(f"SHA-256: {release.checksum}")
        self._checksum_label.set_visible(True)
        self._install_button.set_visible(False)
        self._resume_install_button.set_visible(True)
        self._resume_install_button.set_sensitive(result.verified)
        self._dismiss_button.set_visible(True)
        self._update_card.set_visible(True)

        if result.verified:
            self._hide_error()
            self._status_label.set_label(f"{RESUME_MESSAGE}. {result.message}")
        else:
            self._status_label.set_label(
                f"{RESUME_MESSAGE}. The queued update is not verified yet."
            )
            self._show_error(
                f"{result.message} The queued update stays saved and will resume when the network returns."
                if result.network_error
                else result.message
            )
        self._set_working(False)
        return False

    def _on_resume_install_clicked(self, _button: Gtk.Button) -> None:
        pending = self._resumed_pending
        deb_path = self._resumed_deb_path
        if self._working or pending is None or deb_path is None:
            return
        if not self._resumed_verified:
            self._show_error(
                "The queued update has not passed its SHA-256 check. It cannot be installed."
            )
            return
        self._hide_error()
        self._set_working(True)
        self._status_label.set_label(
            "Checking SHA-256 again and starting the package installer. "
            "Enter your admin password in the system prompt."
        )
        checksum = pending.checksum
        path = Path(deb_path)

        def worker() -> None:
            try:
                result = install_verified_update(path, checksum)
            except Exception as exc:  # noqa: BLE001 - shown in the window
                GLib.idle_add(
                    self._finish_install_error,
                    str(exc) or exc.__class__.__name__,
                    False,
                )
            else:
                GLib.idle_add(self._finish_install, result)

        threading.Thread(
            target=worker, name="votustel-updater-resume-install", daemon=True
        ).start()

    # ------------------------------------------------------------------
    # Download, verify, install
    # ------------------------------------------------------------------

    def _on_install_clicked(self, _button: Gtk.Button) -> None:
        if self._working or self._pending_release is None:
            return
        release = self._pending_release
        if not release.checksum:
            self._show_error(
                "No SHA-256 checksum was found in the release notes. "
                "The update cannot be downloaded or installed."
            )
            return
        self._hide_error()
        self._set_working(True)
        self._status_label.set_label("Downloading update and checking its SHA-256...")

        temp_dir = Path(tempfile.mkdtemp(prefix="votustel-updater-"))
        self._temp_dir = temp_dir
        source = self._pending_source

        def worker() -> None:
            try:
                deb_path = download_update(release, temp_dir)
            except ChecksumMismatch as exc:
                clear_pending_update()
                GLib.idle_add(self._finish_install_error, str(exc), True)
                return
            except DownloadError as exc:
                try:
                    save_pending_update(
                        release, reason="download_interrupted", source=source
                    )
                except (UpdateError, OSError):
                    pass
                GLib.idle_add(
                    self._finish_install_error,
                    f"{exc} The update is queued and will resume when the network returns.",
                    False,
                )
                return
            except Exception as exc:  # noqa: BLE001 - shown in the window
                GLib.idle_add(
                    self._finish_install_error,
                    str(exc) or exc.__class__.__name__,
                    False,
                )
                return

            GLib.idle_add(
                self._set_status_from_thread,
                "Checksum verified. Starting the package installer. "
                "Enter your admin password in the system prompt.",
            )
            try:
                result = install_verified_update(deb_path, release.checksum or "")
            except Exception as exc:  # noqa: BLE001 - shown in the window
                GLib.idle_add(
                    self._finish_install_error,
                    str(exc) or exc.__class__.__name__,
                    False,
                )
            else:
                GLib.idle_add(self._finish_install, result)

        threading.Thread(
            target=worker, name="votustel-updater-install", daemon=True
        ).start()

    def _cleanup_temp(self) -> None:
        if self._temp_dir is not None:
            shutil.rmtree(self._temp_dir, ignore_errors=True)
            self._temp_dir = None

    def _cleanup_resume_temp(self) -> None:
        if self._resume_temp_dir is not None:
            shutil.rmtree(self._resume_temp_dir, ignore_errors=True)
            self._resume_temp_dir = None

    def _finish_install_error(self, message: str, checksum_failed: bool) -> bool:
        self._set_working(False)
        if checksum_failed:
            self._status_label.set_label("Update stopped: checksum mismatch.")
            self._show_error(message)
            self._pending_release = None
            self._install_button.set_sensitive(False)
            self._reset_resume_state()
        else:
            self._status_label.set_label("The update was not installed.")
            self._show_error(message)
            self._set_working(False)
        self._cleanup_temp()
        return False

    def _finish_install(self, result: InstallResult) -> bool:
        if result.ok:
            clear_pending_update()
            self._status_label.set_label(
                "Update installed. Reopen VOTUSTEL Updater to see the new version."
            )
            self._hide_error()
            self._pending_release = None
            self._update_card.set_visible(False)
            self._reset_resume_state()
            self._load_installed_version()
            self._cleanup_resume_temp()
        else:
            self._status_label.set_label("The update was not installed.")
            self._show_error(result.message)
            if "SHA-256 mismatch" in result.message:
                clear_pending_update()
                self._pending_release = None
                self._update_card.set_visible(False)
                self._reset_resume_state()
            elif self._resumed_pending is not None:
                self._resumed_verified = self._resumed_deb_path is not None
        self._cleanup_temp()
        self._set_working(False)
        return False

    def _on_dismiss_update(self, _button: Gtk.Button) -> None:
        if self._working:
            return
        clear_pending_update()
        self._pending_release = None
        self._update_card.set_visible(False)
        self._reset_resume_state()
        self._status_label.set_label("Update dismissed. The queued update was cleared.")
        self._hide_error()
        self._set_working(False)

    def _on_close_request(self, _window: Gtk.Window) -> bool:
        self._cleanup_temp()
        self._cleanup_resume_temp()
        return False

    # ------------------------------------------------------------------
    # Hardware, chassis and driver queue
    # ------------------------------------------------------------------

    def _on_mode_changed(self, dropdown: Gtk.DropDown, _pspec) -> None:
        if self._updating_driver_widgets:
            return
        index = int(dropdown.get_selected())
        mode = CHASSIS_LAPTOP if index == 0 else CHASSIS_DESKTOP
        if mode == self._chassis.mode:
            return
        self._chassis = detect_chassis(force=mode)
        self._optional_checked = initial_optional_selection(mode, self._answers)
        self._driver_status_label.set_visible(False)
        self._refresh_driver_widgets()

    def _on_brand_answer(self, _button: Gtk.Button, brand: str, owns: bool) -> None:
        self._answers = save_peripheral_answer(brand, owns)
        for entry in entries_for_brand(brand):
            self._optional_checked[entry.id] = bool(owns)
        self._driver_status_label.set_label(
            f"Saved: {'Yes' if owns else 'No'} for {brand}. "
            + ("Those driver entries are checked." if owns else "Those driver entries are unchecked.")
        )
        self._driver_status_label.set_visible(True)
        self._refresh_driver_widgets()

    def _on_driver_toggled(self, checkbox: Gtk.CheckButton, entry_id: str) -> None:
        if self._updating_driver_widgets:
            return
        self._optional_checked[entry_id] = bool(checkbox.get_active())
        self._refresh_driver_widgets()

    def _on_uncheck_drivers(self, _button: Gtk.Button) -> None:
        self._optional_checked = uncheck_all_optional(self._optional_checked)
        self._driver_status_label.set_label(
            "Uncheck Drivers: all optional external and network peripheral drivers are unchecked."
        )
        self._driver_status_label.set_visible(True)
        self._refresh_driver_widgets()

    def _refresh_driver_widgets(self) -> None:
        self._updating_driver_widgets = True
        try:
            for entry_id, checkbox in self._driver_checkbuttons.items():
                checkbox.set_active(bool(self._optional_checked.get(entry_id, False)))
            for brand, (yes_button, no_button) in self._brand_buttons.items():
                answer = self._answers.get(brand)
                for button, selected in (
                    (yes_button, answer is True),
                    (no_button, answer is False),
                ):
                    if selected:
                        button.add_css_class("vt-choice-selected")
                    else:
                        button.remove_css_class("vt-choice-selected")
        finally:
            self._updating_driver_widgets = False

        mode = self._chassis.mode
        mode_text = MODE_LAPTOP_LABEL if mode == CHASSIS_LAPTOP else MODE_DESKTOP_LABEL
        self._chassis_label.set_label(f"Chassis: {mode_text}")
        self._mode_detail_label.set_label(self._chassis.detail)
        self._hardware_label.set_label(
            f"Detected internal hardware: {hardware_summary(self._devices)}"
        )
        queue = build_driver_queue(
            self._devices,
            self._chassis,
            self._answers,
            optional_checked=self._optional_checked,
        )
        if queue.internal:
            internal_names = ", ".join(entry.name for entry in queue.internal)
        else:
            internal_names = "none — no driver entry matches the detected internal hardware"
        self._internal_label.set_label(f"Internal drivers queued: {internal_names}")
        queued_names = ", ".join(entry.name for entry in queue.queued) or "none"
        self._queue_label.set_label(
            f"Queued drivers ({len(queue.queued)}): {queued_names}. "
            f"Internal: {len(queue.internal)}; optional selected: {len(queue.queued_optional)}."
        )

        # Keep the dropdown in sync when the mode is changed by tests or flags.
        expected_index = 0 if mode == CHASSIS_LAPTOP else 1
        if int(self._mode_dropdown.get_selected()) != expected_index:
            self._updating_driver_widgets = True
            try:
                self._mode_dropdown.set_selected(expected_index)
            finally:
                self._updating_driver_widgets = False


class UpdaterApplication(Adw.Application):
    def __init__(self, options: UpdaterCliOptions | None = None) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self._window: UpdaterWindow | None = None
        self._options = options or UpdaterCliOptions()

    def do_activate(self) -> None:  # Gtk.Application vfunc
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        self._load_css()
        if self._window is None:
            self._window = UpdaterWindow(self, self._options)
            self._window.present()
            if self._options.resume_pending:
                self._window.request_pending_resume()
            return
        self._window.present()
        # A second launch (for example the NetworkManager dispatcher with
        # --resume-pending) reaches the open single-instance window here.
        self._window.request_pending_resume()

    @staticmethod
    def _load_css() -> None:
        display = Gdk.Display.get_default()
        if display is None:
            return
        css_path = Path(__file__).resolve().with_name("app.css")
        if not css_path.is_file():
            return
        provider = Gtk.CssProvider()
        provider.load_from_path(str(css_path))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1
        )


def main(argv: list[str] | None = None) -> int:
    options = parse_cli_options(sys.argv[1:] if argv is None else argv)
    GLib.set_application_name("VOTUSTEL Updater")
    for icon_name in (ICON_NAME, ALIAS_ICON_NAME):
        try:
            Gtk.Window.set_default_icon_name(icon_name)
            break
        except Exception:
            pass
    app = UpdaterApplication(options)
    return int(app.run([sys.argv[0]]))


if __name__ == "__main__":
    raise SystemExit(main())

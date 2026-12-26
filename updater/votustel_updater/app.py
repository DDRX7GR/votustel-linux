"""GTK 4 / libadwaita window for the VOTUSTEL Updater."""

from __future__ import annotations

import shutil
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
    V1_RELEASE_URL,
    AllSourcesFailed,
    ChecksumMismatch,
    InstallResult,
    InstalledVersion,
    ReleaseInfo,
    UpdateCheck,
    UpdateError,
    check_for_update,
    download_update,
    install_update,
    installed_votustel_version,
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
    def __init__(self, application: Adw.Application) -> None:
        super().__init__(application=application, title="VOTUSTEL Updater")
        self.set_default_size(960, 820)
        self.set_size_request(640, 520)

        self._installed: InstalledVersion | None = None
        self._pending_release: ReleaseInfo | None = None
        self._working = False
        self._temp_dir: Path | None = None

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.append(self._build_header())
        scroller, content = self._make_scroller()
        root.append(scroller)
        self.set_content(root)

        self._build_installed_card(content)
        self._build_update_card(content)
        self._build_links_card(content)

        self.connect("close-request", self._on_close_request)
        self._load_installed_version()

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
                "Manual update checks for VOTUSTEL Linux. Nothing runs in the background.",
                classes=("vt-subtitle",),
            )
        )
        header.append(text_box)
        return header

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

        card.append(
            _label(
                "The version comes from the installed votustel-desktop package or the VOTUSTEL identity module.",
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

        self._install_button = Gtk.Button(label="Download and install update")
        self._install_button.add_css_class("suggested-action")
        self._install_button.set_halign(Gtk.Align.START)
        self._install_button.connect("clicked", self._on_install_clicked)
        self._update_card.append(self._install_button)

        self._update_card.set_visible(False)
        content.append(self._update_card)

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
        release_caption = _label("v1.0.1 release", classes=("vt-kv-key",), wrap=False)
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
                "No background service. No automatic checks. No automatic installs. "
                "The admin password is requested only when you install a verified update.",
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
            source_text = "Read from the installed votustel-desktop package."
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
        )
        self._install_button.set_sensitive(can_install)
        self._spinner.set_visible(working)
        if working:
            self._spinner.start()
        else:
            self._spinner.stop()

    # ------------------------------------------------------------------
    # Check for updates
    # ------------------------------------------------------------------

    def _on_check_clicked(self, _button: Gtk.Button) -> None:
        if self._working or self._installed is None:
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

    def _finish_check(self, result: UpdateCheck) -> bool:
        self._set_working(False)
        self._answer_label.set_label(
            f"Answer from {result.source}." if result.source else ""
        )
        if result.status == "up_to_date":
            self._pending_release = None
            self._update_card.set_visible(False)
            self._status_label.set_label("You are up to date")
            self._hide_error()
            return False
        if result.status == "no_update_asset":
            self._pending_release = None
            self._update_card.set_visible(False)
            self._status_label.set_label(result.message)
            return False
        if result.status != "update_available" or result.latest is None:
            self._status_label.set_label("No update information was returned.")
            return False

        release = result.latest
        self._pending_release = release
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

        def worker() -> None:
            try:
                deb_path = download_update(release, temp_dir)
            except ChecksumMismatch as exc:
                GLib.idle_add(self._finish_install_error, str(exc), True)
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
                result = install_update(deb_path)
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

    def _finish_install_error(self, message: str, checksum_failed: bool) -> bool:
        self._set_working(False)
        if checksum_failed:
            self._status_label.set_label("Update stopped: checksum mismatch.")
            self._show_error(message)
            self._pending_release = None
            self._install_button.set_sensitive(False)
        else:
            self._status_label.set_label("The update was not installed.")
            self._show_error(message)
            self._install_button.set_sensitive(
                self._pending_release is not None
                and bool(self._pending_release.checksum)
            )
        self._cleanup_temp()
        return False

    def _finish_install(self, result: InstallResult) -> bool:
        self._set_working(False)
        if result.ok:
            self._status_label.set_label(
                "Update installed. Reopen VOTUSTEL Updater to see the new version."
            )
            self._hide_error()
            self._pending_release = None
            self._update_card.set_visible(False)
            self._load_installed_version()
        else:
            self._status_label.set_label("The update was not installed.")
            self._show_error(result.message)
            self._install_button.set_sensitive(
                self._pending_release is not None
                and bool(self._pending_release.checksum)
            )
        self._cleanup_temp()
        return False

    def _on_close_request(self, _window: Gtk.Window) -> bool:
        self._cleanup_temp()
        return False


class UpdaterApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self._window: UpdaterWindow | None = None

    def do_activate(self) -> None:  # Gtk.Application vfunc
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        self._load_css()
        if self._window is None:
            self._window = UpdaterWindow(self)
        self._window.present()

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


def main() -> int:
    GLib.set_application_name("VOTUSTEL Updater")
    for icon_name in (ICON_NAME, ALIAS_ICON_NAME):
        try:
            Gtk.Window.set_default_icon_name(icon_name)
            break
        except Exception:
            pass
    app = UpdaterApplication()
    return int(app.run(None))


if __name__ == "__main__":
    raise SystemExit(main())

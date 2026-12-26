"""Shared GTK 4 / libadwaita helpers for the VOTUSTEL desktop apps.

Imports PyGObject only when a GTK app is launched, so command-line tools and
unit tests never need GTK installed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

__all__ = [
    "Adw",
    "Gdk",
    "Gio",
    "GLib",
    "Gtk",
    "asset_path",
    "brand_logo_widget",
    "load_css",
    "make_banner",
    "make_button",
    "make_card",
    "make_header",
    "make_kv_row",
    "make_pill",
    "make_scrolled_content",
    "make_text_label",
    "set_votustel_dark",
]

_CSS_LOADED: set[int] = set()


def asset_path(*parts: str) -> Path | None:
    """Locate a branding asset in the source tree or the installed image."""
    module_dir = Path(__file__).resolve().parent
    candidates = (
        module_dir.parent / "branding" / Path(*parts),
        Path("/usr/share/votustel/branding") / Path(*parts),
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def set_votustel_dark() -> None:
    """Ask libadwaita for the dark palette used by the VOTUSTEL theme."""
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)


def load_css() -> None:
    """Load the VOTUSTEL app stylesheet once per display."""
    display = Gdk.Display.get_default()
    if display is None:
        return
    key = hash(display)
    if key in _CSS_LOADED:
        return
    css_path = Path(__file__).resolve().with_name("votustel_apps.css")
    if css_path.exists():
        provider = Gtk.CssProvider()
        provider.load_from_path(str(css_path))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1
        )
    _CSS_LOADED.add(key)


def add_classes(widget: Gtk.Widget, *classes: str) -> Gtk.Widget:
    for name in classes:
        if name:
            widget.add_css_class(name)
    return widget


def make_text_label(
    text: str = "",
    *,
    classes: Iterable[str] = (),
    wrap: bool = True,
    xalign: float = 0.0,
    selectable: bool = False,
) -> Gtk.Label:
    label = Gtk.Label(label=text)
    label.set_xalign(xalign)
    label.set_wrap(wrap)
    label.set_selectable(selectable)
    add_classes(label, *classes)
    return label


def make_pill(text: str, kind: str) -> Gtk.Label:
    label = Gtk.Label(label=text)
    label.set_halign(Gtk.Align.START)
    label.set_valign(Gtk.Align.CENTER)
    add_classes(label, "vt-pill", f"vt-pill-{kind}")
    return label


def make_banner(text: str, kind: str, icon_name: str = "dialog-information-symbolic") -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    add_classes(box, "vt-banner", f"vt-banner-{kind}")
    icon = Gtk.Image.new_from_icon_name(icon_name)
    icon.set_valign(Gtk.Align.START)
    box.append(icon)
    label = make_text_label(text, classes=("vt-banner-label",))
    label.set_hexpand(True)
    box.append(label)
    return box


def make_card(*classes: str) -> Gtk.Box:
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    add_classes(card, "vt-card", *classes)
    return card


def make_card_heading(title: str, pill_text: str | None = None, pill_kind: str = "real") -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    heading = make_text_label(title, classes=("vt-card-title",), wrap=False)
    heading.set_hexpand(True)
    row.append(heading)
    if pill_text:
        row.append(make_pill(pill_text, pill_kind))
    return row


def make_kv_row(key: str, value: str = "", *, selectable: bool = True) -> tuple[Gtk.Box, Gtk.Label]:
    """Return (row, value_label) so callers can update the value later."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    key_label = make_text_label(key, classes=("vt-kv-key",), wrap=False)
    key_label.set_size_request(168, -1)
    key_label.set_valign(Gtk.Align.START)
    value_label = make_text_label(value, classes=("vt-kv-value",), selectable=selectable)
    value_label.set_hexpand(True)
    value_label.set_valign(Gtk.Align.START)
    row.append(key_label)
    row.append(value_label)
    return row, value_label


def brand_logo_widget(height: int = 46) -> Gtk.Widget:
    path = asset_path("generated", "logo", "votustel-logo-480.png")
    if path is not None:
        picture = Gtk.Picture.new_for_filename(str(path))
        picture.set_content_fit(Gtk.ContentFit.CONTAIN)
        picture.set_can_shrink(True)
        picture.set_size_request(int(height * 4.0), height)
        picture.set_halign(Gtk.Align.START)
        picture.set_valign(Gtk.Align.CENTER)
        return picture
    image = Gtk.Image.new_from_icon_name("votustel-logo")
    image.set_pixel_size(height)
    image.set_valign(Gtk.Align.CENTER)
    return image


def make_header(title: str, subtitle: str) -> Gtk.Box:
    header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    header.add_css_class("vt-header")
    header.append(brand_logo_widget(44))
    text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
    text_box.set_valign(Gtk.Align.CENTER)
    text_box.set_hexpand(True)
    text_box.append(make_text_label(title, classes=("vt-title",), wrap=False))
    text_box.append(make_text_label(subtitle, classes=("vt-subtitle",)))
    header.append(text_box)
    return header


def make_scrolled_content(max_width: int = 960) -> tuple[Gtk.ScrolledWindow, Gtk.Box]:
    """Return (scrolled_window, content_box) with margins and a readable width."""
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroller.set_hexpand(True)
    scroller.set_vexpand(True)

    clamp = Adw.Clamp()
    clamp.set_maximum_size(max_width)
    clamp.set_tightening_threshold(min(720, max_width))

    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
    content.set_margin_top(22)
    content.set_margin_bottom(26)
    content.set_margin_start(22)
    content.set_margin_end(22)
    clamp.set_child(content)
    scroller.set_child(clamp)
    return scroller, content


def make_button(label: str, *, primary: bool = False, icon_name: str | None = None) -> Gtk.Button:
    if icon_name is not None and not label:
        button = Gtk.Button.new_from_icon_name(icon_name)
    elif icon_name is not None:
        button = Gtk.Button(label=label)
        button.set_icon_name(icon_name)
    else:
        button = Gtk.Button(label=label)
    if primary:
        button.add_css_class("suggested-action")
    button.set_valign(Gtk.Align.CENTER)
    return button


def make_section_caption(text: str) -> Gtk.Label:
    return make_text_label(text, classes=("vt-prompt",), wrap=False)

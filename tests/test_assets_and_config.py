"""Static checks for VOTUSTEL branding assets, configs, package lists and overlays.

These tests do not need root, GTK or an Ubuntu archive connection. They verify
the repository is internally consistent and that the overlay builders produce
the expected layouts.
"""
from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GEN = ROOT / "branding" / "generated"


def _sh(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(ROOT / script), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


# ---------------------------------------------------------------------------
# Layout and licence files
# ---------------------------------------------------------------------------


def test_required_top_level_directories_exist() -> None:
    for name in ("branding", "packages", "apps", "config", "scripts", "iso", "docs"):
        assert (ROOT / name).is_dir(), f"missing required directory: {name}"


def test_project_documents_exist() -> None:
    for name in (
        "README.md",
        "BUILDING.md",
        "LICENSE",
        "LICENSE-ARTWORK",
        "THIRD_PARTY_NOTICES.md",
        "docs/ARCHITECTURE.md",
        "docs/TESTING.md",
        "docs/UPSTREAM-LICENCES.md",
        "docs/SECURITY-TOOLS.md",
        "docs/BRANDING-AUDIT.md",
        "iso/README.md",
    ):
        path = ROOT / name
        assert path.is_file(), f"missing document: {name}"
        assert path.stat().st_size > 200, f"document looks empty: {name}"


# ---------------------------------------------------------------------------
# Generated artwork
# ---------------------------------------------------------------------------


def test_generated_png_assets_exist_and_are_real_pngs() -> None:
    expected = [
        "logo/votustel-logo-480.png",
        "logo/votustel-logo-960.png",
        "logo/votustel-mark-64.png",
        "logo/votustel-mark-128.png",
        "logo/votustel-mark-256.png",
        "logo/votustel-mark-512.png",
        "wallpapers/votustel-no-signal-night.png",
        "wallpapers/votustel-south-west-dusk.png",
        "wallpapers/votustel-signal-grid.png",
        "grub/background.png",
        "calamares/welcome.png",
        "calamares/icon.png",
        "calamares/logo.png",
        "gdm/logo.png",
        "pixmaps/ubuntu-logo-text.png",
        "pixmaps/ubuntu-logo-text-dark.png",
        "plymouth/watermark.png",
        *(f"plymouth/animation-{i:04d}.png" for i in range(1, 13)),
    ]
    for rel in expected:
        path = GEN / rel
        assert path.is_file(), f"missing generated asset: branding/generated/{rel}"
        data = path.read_bytes()
        assert data.startswith(b"\x89PNG\r\n\x1a\n"), f"not a PNG: {rel}"
        assert len(data) > 500, f"PNG suspiciously small: {rel}"


def test_original_svg_sources_exist() -> None:
    svgs = sorted((ROOT / "branding").rglob("*.svg"))
    assert len(svgs) >= 26, f"expected at least 26 SVG sources, found {len(svgs)}"
    for path in svgs:
        text = path.read_text(encoding="utf-8")
        assert "<svg" in text and "</svg>" in text, f"invalid SVG: {path}"
    for rel in (
        "logo/votustel-mark.svg",
        "logo/votustel-logo.svg",
        "logo/votustel-wordmark.svg",
        "pixmaps/votustel-logo-light.svg",
        "pixmaps/votustel-logo-dark.svg",
        "pixmaps/ubuntu-logo.svg",
        "icons/org.votustel.NetworkStatus.svg",
        "icons/org.votustel.SupportCentre.svg",
        "icons/org.votustel.SpeedTest.svg",
        "icons/org.votustel.QuickFix.svg",
        "icons/org.gnome.Epiphany.svg",
        "icons/org.gnome.Nautilus.svg",
        "icons/org.gnome.Terminal.svg",
        "icons/org.gnome.TextEditor.svg",
        "icons/org.gnome.Software.svg",
        "icons/org.gnome.Settings.svg",
        "icons/user-home.svg",
        "icons/user-trash.svg",
        "icons/folder.svg",
        "icons/folder-open.svg",
        "icons/folder-download.svg",
        "icons/distributor-logo.svg",
        "icons/start-here.svg",
        "icons/show-apps-symbolic.svg",
        "plymouth/votustel.plymouth",
    ):
        assert (ROOT / "branding" / rel).is_file(), f"missing branding source: {rel}"


def test_branding_contains_no_real_telco_names_or_marks() -> None:
    """The artwork and theme must not reference real Australian telcos."""
    forbidden = ("vodafone", "optus", "telstra")
    checked = [p for p in (ROOT / "branding").rglob("*") if p.suffix in {".svg", ".css", ".plymouth"}]
    checked += [ROOT / "branding" / "grub" / "theme.txt"]
    for path in checked:
        if not path.is_file():
            continue
        if path.name == "COPYING-GPL-3":
            continue
        if "themes/Votustel-Dark/gnome-shell" in str(path):
            continue  # upstream Yaru CSS is GPL code, not VOTUSTEL artwork
        text = path.read_text(encoding="utf-8", errors="ignore").lower()
        for word in forbidden:
            assert word not in text, f"{path.relative_to(ROOT)} mentions a real telco: {word}"


def test_theme_palette_is_navy_teal_amber() -> None:
    shell_css = (ROOT / "branding/themes/Votustel-Dark/gnome-shell/gnome-shell.css").read_text(
        encoding="utf-8"
    )
    lower = shell_css.lower()
    for colour in ("#071426", "#2dd4bf", "#f59e0b"):
        assert colour in lower, f"VOTUSTEL shell override colour {colour} missing"
    assert "VOTUSTEL overrides" in shell_css
    notice = ROOT / "branding/themes/Votustel-Dark/NOTICE.md"
    assert notice.is_file() and "GPL-3.0-or-later" in notice.read_text(encoding="utf-8")
    assert (ROOT / "branding/themes/Votustel-Dark/COPYING-GPL-3").is_file()


# ---------------------------------------------------------------------------
# Desktop entries, dconf, identity and installer config
# ---------------------------------------------------------------------------


def test_desktop_entries_are_valid_and_point_at_real_commands() -> None:
    desktop_dir = ROOT / "config/applications"
    expected = {
        "org.votustel.NetworkStatus.desktop": ("/usr/bin/votustel-network-status", "org.votustel.NetworkStatus"),
        "org.votustel.SupportCentre.desktop": ("/usr/bin/votustel-support-centre", "org.votustel.SupportCentre"),
        "org.votustel.SpeedTest.desktop": ("/usr/bin/votustel-speed-test", "org.votustel.SpeedTest"),
        "org.votustel.QuickFix.desktop": ("/usr/bin/votustel-quick-fix", "org.votustel.QuickFix"),
        "org.votustel.Installer.desktop": ("/usr/libexec/votustel-installer", "org.votustel.Installer"),
    }
    for filename, (exec_fragment, icon) in expected.items():
        path = desktop_dir / filename
        assert path.is_file(), f"missing desktop entry: {filename}"
        lines = path.read_text(encoding="utf-8").splitlines()
        assert lines[0] == "[Desktop Entry]"
        fields = dict(line.split("=", 1) for line in lines[1:] if "=" in line)
        assert fields["Type"] == "Application"
        assert exec_fragment in fields["Exec"], f"{filename}: bad Exec"
        assert fields["Icon"] == icon
        assert fields["Terminal"] == "false"
        assert (ROOT / "branding/icons" / f"{icon}.svg").is_file(), f"missing icon for {filename}"
        if filename.startswith("org.votustel.Installer"):
            assert fields["TryExec"] == "calamares"
        else:
            command = Path(fields["Exec"]).name
            assert (ROOT / "bin" / command).exists(), f"{filename}: Exec command bin/{command} does not exist"
            assert os.access(ROOT / "bin" / command, os.X_OK), f"bin/{command} is not executable"


def test_installer_shortcut_exec_has_no_shell_variables_and_uses_wrapper() -> None:
    path = ROOT / "config/applications/org.votustel.Installer.desktop"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "[Desktop Entry]"
    fields = dict(line.split("=", 1) for line in lines[1:] if "=" in line)

    exec_line = fields["Exec"]
    assert exec_line.split() == ["/usr/bin/pkexec", "/usr/libexec/votustel-installer"]
    assert "$" not in exec_line, "desktop Exec must not rely on $VAR expansion"
    assert "sh -c" not in exec_line
    assert fields["TryExec"] == "calamares"
    assert fields["Terminal"] == "false"

    wrapper = ROOT / "config/overlay/usr/libexec/votustel-installer"
    assert wrapper.is_file(), "installer wrapper is missing from the live overlay"
    assert wrapper.stat().st_mode & stat.S_IXUSR, "installer wrapper must be executable"
    assert os.access(wrapper, os.X_OK)
    wrapper_text = wrapper.read_text(encoding="utf-8")
    assert wrapper_text.startswith("#!/bin/sh\n")
    assert "PKEXEC_UID" in wrapper_text
    assert "DISPLAY=" in wrapper_text and "XAUTHORITY=" in wrapper_text
    assert "/run/user/" in wrapper_text and "gdm/Xauthority" in wrapper_text
    assert "QT_QPA_PLATFORM=xcb" in wrapper_text
    assert "exec calamares" in wrapper_text


def test_icon_theme_index_inherits_yaru_and_hicolor() -> None:
    index = (ROOT / "branding/icons/index.theme").read_text(encoding="utf-8")
    assert "[Icon Theme]" in index
    assert "Name=Votustel" in index
    assert "Inherits=Yaru,Adwaita,hicolor" in index
    assert "Directories=scalable/apps,scalable/actions,scalable/places" in index


def test_os_identity_files() -> None:
    os_release = (ROOT / "config/overlay/etc/os-release").read_text(encoding="utf-8")
    assert 'PRETTY_NAME="VOTUSTEL Linux 1.1.0 \\"Global Roaming\\""' in os_release
    assert "ID=votustel" in os_release
    assert 'ID_LIKE="ubuntu debian"' in os_release
    assert "UBUNTU_CODENAME=noble" in os_release
    assert "VERSION_CODENAME=noble" in os_release
    assert 'VERSION="1.1.0 \\"Global Roaming\\""' in os_release
    assert 'VERSION_ID="1.1.0"' in os_release
    assert "http" not in os_release, "os-release should not advertise non-existent URLs"
    # Ubuntu repositories and unattended security updates use these origins.
    unattended = (ROOT / "config/overlay/etc/apt/apt.conf.d/51unattended-upgrades-votustel").read_text(
        encoding="utf-8"
    )
    assert "#clear Unattended-Upgrade::Allowed-Origins;" in unattended
    assert '"Ubuntu:noble"' in unattended
    assert '"Ubuntu:noble-security"' in unattended
    assert 'Unattended-Upgrade::DevRelease "false"' in unattended

    lsb = (ROOT / "config/overlay/etc/lsb-release").read_text(encoding="utf-8")
    assert "DISTRIB_ID=VOTUSTEL" in lsb
    assert "DISTRIB_RELEASE=1.1.0" in lsb
    assert 'DISTRIB_CODENAME="Global Roaming"' in lsb
    assert "1.1.0" in lsb and "Global Roaming" in lsb

    casper = (ROOT / "config/overlay/etc/casper.conf").read_text(encoding="utf-8")
    for key in ("USERNAME", "USERFULLNAME", "HOST", "BUILD_SYSTEM", "FLAVOUR"):
        assert f"export {key}=" in casper
    assert 'USERNAME="votustel"' in casper
    # casper-helpers only sets its modprobe quiet flag when BUILD_SYSTEM is
    # Ubuntu or Debian; any other value breaks loading the overlay module.
    assert 'export BUILD_SYSTEM="Ubuntu"' in casper
    assert (ROOT / "config/overlay/etc/hostname").read_text(encoding="utf-8").strip() == "votustel"
    assert (ROOT / "config/overlay/etc/issue").read_text(encoding="utf-8").startswith("VOTUSTEL Linux 1.1.0 \"Global Roaming\"")
    assert (ROOT / "config/overlay/etc/votustel/release").is_file()


def test_live_network_manager_and_installer_polkit_rules() -> None:
    # Ubuntu's network-manager drop-in leaves wired Ethernet unmanaged; the live
    # desktop must override it or the live session has no network.
    nm = ROOT / "config/overlay/etc/NetworkManager/conf.d/10-globally-managed-devices.conf"
    assert nm.is_file()
    nm_text = nm.read_text(encoding="utf-8")
    assert "[keyfile]" in nm_text
    assert "except:type:ethernet" in nm_text
    assert "unmanaged-devices" in nm_text
    # casper's .pkla rule is ignored by polkitd on Ubuntu 24.04, so a JS rule
    # must let the live user start Calamares through pkexec without a prompt.
    rule = ROOT / "config/overlay/etc/polkit-1/rules.d/44-votustel-live.rules"
    assert rule.is_file()
    rule_text = rule.read_text(encoding="utf-8")
    assert 'subject.user == "votustel"' in rule_text
    assert 'action.id == "com.github.calamares.calamares.pkexec.run"' in rule_text
    assert 'action.id == "org.freedesktop.policykit.exec"' in rule_text
    assert "polkit.Result.YES" in rule_text
    # systemd-resolved provides DNS for NetworkManager in the live session.
    desktop = (ROOT / "packages/lists/10-desktop.list").read_text(encoding="utf-8")
    assert "\nsystemd-resolved\n" in desktop


def test_dconf_defaults_reference_installed_theme_and_wallpapers() -> None:
    local = (ROOT / "config/overlay/etc/dconf/db/local.d/00-votustel").read_text(encoding="utf-8")
    assert "icon-theme='Votustel'" in local
    assert "gtk-theme='Votustel-Dark'" in local
    assert "name='Votustel-Dark'" in local
    assert "user-theme@gnome-shell-extensions.gcampax.github.com" in local
    assert "org.votustel.NetworkStatus.desktop" in local
    assert "org.votustel.Installer.desktop" in local
    assert "org.votustel.Updater.desktop" in local
    assert "org.votustel.QuickFix.desktop" in local
    assert "homepage-url='file:///usr/share/votustel/start/index.html'" in local
    assert "visible-name='VOTUSTEL'" in local
    assert "background-color='#071426'" in local
    assert "monospace-font-name='DejaVu Sans Mono 12'" in local

    gtk3 = (ROOT / "branding/themes/Votustel-Dark/gtk-3.0/gtk.css").read_text(encoding="utf-8")
    gtk4 = (ROOT / "branding/themes/Votustel-Dark/gtk-4.0/gtk.css").read_text(encoding="utf-8")
    for css, version in ((gtk3, "3.0"), (gtk4, "4.0")):
        assert f"resource:///com/ubuntu/themes/Yaru-dark/{version}/gtk.css" in css
        assert "@define-color theme_selected_bg_color #2dd4bf;" in css
    assert (ROOT / "branding/themes/Votustel-Dark/index.theme").is_file()

    for uri in (
        "file:///usr/share/backgrounds/votustel/votustel-no-signal-night.png",
        "file:///usr/share/backgrounds/votustel/votustel-no-signal-night.png",
    ):
        assert uri in local
    for rel in (
        "votustel-no-signal-night.png",
        "votustel-south-west-dusk.png",
        "votustel-signal-grid.png",
    ):
        assert (GEN / "wallpapers" / rel).is_file()

    gdm = (ROOT / "config/overlay/etc/dconf/db/gdm.d/00-votustel").read_text(encoding="utf-8")
    assert "/usr/share/votustel/branding/generated/logo/votustel-mark-128.png" in gdm
    assert "logo-text='VOTUSTEL Linux'" in gdm
    assert "[org/gnome/desktop/screensaver]" in gdm
    shell_css = (ROOT / "branding/themes/Votustel-Dark/gnome-shell/gnome-shell.css").read_text(encoding="utf-8")
    assert 'background-image: url("gdm-background.png")' in shell_css
    gdm_theme = (ROOT / "scripts/brand-gdm-theme.sh").read_text(encoding="utf-8")
    assert os.access(ROOT / "scripts/brand-gdm-theme.sh", os.X_OK)
    assert 'resource:///org/gnome/shell/theme/Yaru/gdm-background.png' in gdm_theme
    assert 'update-alternatives --install' in gdm_theme and 'gdm-theme.gresource' in gdm_theme
    build = (ROOT / "scripts/build-iso.sh").read_text(encoding="utf-8")
    assert 'scripts/brand-gdm-theme.sh" "$CHROOT"' in build
    assert "glib-compile-resources" in build and "gresource" in build
    assert "/usr/share/votustel/branding/gdm-theme.gresource" in build
    assert "gtk-theme='Votustel-Dark'" in gdm
    assert "gtk-theme='Votustel-Dark'" in (ROOT / "config/overlay/etc/gdm3/greeter.dconf-defaults").read_text(
        encoding="utf-8"
    )
    assert "user-db:user" in (ROOT / "config/overlay/etc/dconf/profile/user").read_text(encoding="utf-8")
    assert "system-db:gdm" in (ROOT / "config/overlay/etc/dconf/profile/gdm").read_text(encoding="utf-8")


def test_autostart_toast_is_satirical_low_priority_and_gnome_only() -> None:
    text = (ROOT / "config/overlay/etc/xdg/autostart/votustel-toast.desktop").read_text(encoding="utf-8")
    assert "Exec=/usr/bin/votustel-toast --login" in text
    assert "OnlyShowIn=GNOME" in text
    assert "X-GNOME-Autostart-Delay=25" in text
    assert "NoDisplay=true" in text


def test_branding_integration_points() -> None:
    # GRUB footer must not tell the user the base is Ubuntu.
    grub_theme = (ROOT / "branding/grub/theme.txt").read_text(encoding="utf-8")
    assert "Real Ubuntu" not in grub_theme
    assert "base underneath" not in grub_theme
    assert "VOTUSTEL Linux" in grub_theme
    assert 'text = "VOTUSTEL Linux 1.1.0 - select an entry or wait 8 seconds."' in grub_theme

    # chroot-setup installs the Yaru gresources, renames Ubuntu session entries
    # and hides the upstream Calamares launcher.
    setup = (ROOT / "scripts/chroot-setup.sh").read_text(encoding="utf-8")
    assert "/usr/share/themes/Yaru-dark/gtk-$version/gtk.gresource" in setup
    assert "Name=VOTUSTEL Linux on Wayland" in setup
    assert "Name=VOTUSTEL Linux on Xorg" in setup
    assert "NoDisplay=true" in setup and "calamares.desktop" in setup

    # Default browser: VOTUSTEL start page, desktop launcher and bookmarks.
    index = (ROOT / "config/start/index.html").read_text(encoding="utf-8")
    assert "votustel-logo-480.png" in index
    for page in ("network.html", "support.html", "speedtest.html", "about.html"):
        assert f'href="{page}"' in index
        text = (ROOT / "config/start" / page).read_text(encoding="utf-8")
        assert "<title>" in text and "VOTUSTEL" in text
        assert "style.css" in text
        assert 'href="index.html"' in text
    for html in (ROOT / "config/start").glob("*.html"):
        text = html.read_text(encoding="utf-8")
        # Local-only assets and links: no remote scripts, styles or images.
        assert 'src="http' not in text and 'href="http' not in text
        assert 'src="https' not in text and 'href="https' not in text

    epiphany = (ROOT / "config/overlay/usr/share/applications/org.gnome.Epiphany.desktop").read_text(
        encoding="utf-8"
    )
    assert "Exec=epiphany --new-window %U" in epiphany
    bookmarks = (ROOT / "config/overlay/usr/share/epiphany-browser/default-bookmarks.rdf").read_text(
        encoding="utf-8"
    )
    for page in ("index", "network", "support", "speedtest", "about"):
        assert f"file:///usr/share/votustel/start/{page}.html" in bookmarks

    # Wallpaper picker entries for the three VOTUSTEL wallpapers.
    wallpapers = (ROOT / "config/overlay/usr/share/gnome-background-properties/00-votustel.xml").read_text(
        encoding="utf-8"
    )
    for name in ("votustel-no-signal-night.png", "votustel-south-west-dusk.png", "votustel-signal-grid.png"):
        assert f"/usr/share/backgrounds/votustel/{name}" in wallpapers

    # GNOME Settings sidebar title and dock extension name.
    panel = (ROOT / "config/overlay/usr/share/applications/gnome-ubuntu-panel.desktop").read_text(
        encoding="utf-8"
    )
    assert "Name=VOTUSTEL Desktop" in panel
    assert "Name=Ubuntu Desktop" not in panel
    dock = (ROOT / "config/overlay/usr/share/gnome-shell/extensions/ubuntu-dock@ubuntu.com/metadata.json").read_text(
        encoding="utf-8"
    )
    assert '"name": "VOTUSTEL Dock"' in dock
    assert '"uuid": "ubuntu-dock@ubuntu.com"' in dock

    # Login MOTD is VOTUSTEL-branded and does not fetch Ubuntu news feeds.
    motd = (ROOT / "config/overlay/etc/update-motd.d/10-help-text").read_text(encoding="utf-8")
    assert "VOTUSTEL Linux" in motd and "ubuntu.com" not in motd.lower()
    assert (ROOT / "config/overlay/etc/update-motd.d/50-motd-news").read_text(
        encoding="utf-8"
    ).rstrip().endswith("exit 0")


def test_calamares_config_is_consistent_with_our_branding() -> None:
    settings = (ROOT / "config/overlay/etc/calamares/settings.conf").read_text(encoding="utf-8")
    for token in (
        "branding: votustel",
        "prompt-install: true",
        "dont-chroot: false",
        "- unpackfs",
        "- bootloader",
        "- displaymanager",
        "- packages",
        "- finished",
        "modules-search: [ local, /usr/lib/x86_64-linux-gnu/calamares/modules ]",
    ):
        assert token in settings, f"settings.conf missing: {token}"
    # modules-search must not use the old /usr/lib/calamares path on amd64 multiarch.
    assert "/usr/lib/calamares/modules" not in settings

    branding = (ROOT / "config/overlay/etc/calamares/branding/votustel/branding.desc").read_text(
        encoding="utf-8"
    )
    assert "componentName: votustel" in branding
    assert 'versionedName:       VOTUSTEL Linux 1.1.0 "Global Roaming"' in branding
    assert "productUrl" not in branding and "supportUrl" not in branding
    # Calamares 3.3 treats a missing slideshow key as a fatal branding error.
    # Use the built-in image slideshow with the generated welcome image.
    assert "slideshow:" in branding
    assert '"/etc/calamares/branding/votustel/welcome.png"' in branding
    for image in ("logo.png", "icon.png", "welcome.png"):
        assert image in branding
        assert (GEN / "calamares" / image).is_file()

    modules = ROOT / "config/overlay/etc/calamares/modules"
    unpack = (modules / "unpackfs.conf").read_text(encoding="utf-8")
    assert 'source: "/cdrom/casper/filesystem.squashfs"' in unpack
    assert 'sourcefs: "squashfs"' in unpack
    packages = (modules / "packages.conf").read_text(encoding="utf-8")
    assert "backend: apt" in packages and "- calamares" in packages
    partition = (modules / "partition.conf").read_text(encoding="utf-8")
    assert "partitionLayout:" in partition
    assert "mountPoint: \"/\"" in partition
    assert "size: 100%" in partition
    assert "gdm3" in (modules / "displaymanager.conf").read_text(encoding="utf-8")
    assert "Australia" in (modules / "locale.conf").read_text(encoding="utf-8")
    assert "Sydney" in (modules / "locale.conf").read_text(encoding="utf-8")
    assert 'efiBootloaderId: "votustel"' in (modules / "bootloader.conf").read_text(encoding="utf-8")


def test_iso_grub_config_has_live_entries_and_efi_extras() -> None:
    grub = (ROOT / "config/iso/grub.cfg").read_text(encoding="utf-8")
    assert "linux  /casper/vmlinuz boot=casper quiet splash ---" in grub
    assert "nomodeset" in grub
    assert "boot=casper persistent quiet splash ---" in grub
    assert "initrd /casper/initrd" in grub
    assert 'if [ "$grub_platform" = "efi" ]' in grub
    assert "fwsetup" in grub
    assert "themes/votustel/theme.txt" in grub

    loopback = (ROOT / "config/iso/loopback.cfg").read_text(encoding="utf-8")
    assert "iso-scan/filename=" in loopback
    assert "VOTUSTEL-Linux-1.1.0-amd64.iso" in loopback


# ---------------------------------------------------------------------------
# Package lists and control metadata
# ---------------------------------------------------------------------------


def _read_list(name: str) -> list[str]:
    out: list[str] = []
    for line in (ROOT / "packages/lists" / name).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def test_package_lists_are_clean_and_dev_tools_stay_optional() -> None:
    list_files = sorted((ROOT / "packages/lists").glob("*.list"))
    names = [p.name for p in list_files]
    assert names == [
        "00-base.list",
        "10-desktop.list",
        "20-hardware.list",
        "30-live-installer.list",
        "90-dev-cyber.list",
    ]
    # 90-dev-cyber.list is validated separately below and by validate-package-lists.py.
    all_packages: list[str] = []
    default_packages: list[str] = []
    for path in list_files:
        packages = _read_list(path.name)
        assert packages, f"{path.name} is empty"
        assert len(packages) == len(set(packages)), f"{path.name} has duplicates"
        all_packages.extend(packages)
        if not path.name.startswith("90-"):
            default_packages.extend(packages)
    # Default lists must not overlap each other. The optional 90-dev-cyber list may
    # intentionally repeat a tool that is already in the default image (python3).
    assert len(default_packages) == len(set(default_packages)), "a package appears in more than one default list"
    dev_names = set(_read_list("90-dev-cyber.list"))
    overlaps = {p for p in all_packages if all_packages.count(p) > 1}
    assert overlaps <= dev_names, f"unexpected overlap outside the optional list: {sorted(overlaps - dev_names)}"

    base_and_desktop = set(_read_list("00-base.list") + _read_list("10-desktop.list"))
    for required in (
        "ubuntu-minimal", "gnome-shell", "gdm3", "network-manager", "pipewire-audio",
        "linux-firmware", "python3", "python3-gi", "gir1.2-gtk-4.0", "gir1.2-adw-1",
        "casper", "calamares", "shim-signed", "grub-efi-amd64-signed", "plymouth-themes",
        "intel-microcode", "amd64-microcode", "wpasupplicant", "bluez", "power-profiles-daemon",
        "unattended-upgrades", "pkexec", "gnome-shell-extensions", "gnome-backgrounds",
        "xserver-xorg", "xserver-xorg-video-all", "libgl1-mesa-dri",
    ):
        assert required in all_packages, f"required package missing from lists: {required}"

    dev = set(_read_list("90-dev-cyber.list"))
    for tool in ("python3", "git", "openssh-client", "wireshark", "nmap", "tcpdump",
                 "docker.io", "docker-compose-v2", "virtualbox-guest-utils", "virtualbox-guest-x11"):
        assert tool in dev
    assert not any(tool in base_and_desktop for tool in ("wireshark", "nmap", "tcpdump", "docker.io", "binwalk")), (
        "security/dev tools must not be in the default package lists"
    )
    assert "virtualbox-guest-dkms" not in dev, "virtualbox-guest-dkms does not exist in noble"
    assert "virtualbox-guest-dkms" not in all_packages

    dev_list_text = (ROOT / "packages/lists/90-dev-cyber.list").read_text(encoding="utf-8")
    assert "permission" in dev_list_text.lower()
    assert "moderation" in dev_list_text.lower()


def _control_fields(path: Path) -> dict[str, str]:
    fields: dict[str, str] = {}
    last = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line[:1] in (" ", "\t") and last:
            fields[last] += "\n" + line.strip()
        elif ": " in line:
            key, value = line.split(": ", 1)
            fields[key] = value
            last = key
    return fields


def test_package_metadata_is_consistent_with_lists() -> None:
    desktop = _control_fields(ROOT / "packages/votustel-desktop/DEBIAN/control")
    assert desktop["Package"] == "votustel-desktop-kit"
    assert desktop["Version"] == "1.1.0"
    assert desktop["Architecture"] == "all"
    for dep in (
        "python3", "python3-gi", "gir1.2-gtk-4.0", "gir1.2-adw-1",
        "network-manager", "libnotify-bin", "pkexec", "apt",
    ):
        assert dep in desktop["Depends"], f"votustel-desktop Depends missing {dep}"
    assert "preview" in desktop["Description"].lower()
    # Desktop 1.1.0 keeps the votustel-desktop-kit package name introduced in
    # 1.0.2. Updater 1.0.1 runs apt-get with --no-upgrade, which skips an
    # installed package with the same name. Breaks/Replaces removes the old
    # desktop and updater packages in the same apt step.
    assert desktop["Breaks"] == "votustel-desktop (<= 1.0.2), votustel-updater (<= 1.0.2)"
    assert desktop["Replaces"] == "votustel-desktop (<= 1.0.2), votustel-updater (<= 1.0.2)"
    assert desktop["Provides"] == "votustel-desktop (= 1.1.0), votustel-updater (= 1.1.0)"
    assert "Updater" in desktop["Description"]
    assert "Version 1.1.0 (Global Roaming)" in desktop["Description"]

    postinst = ROOT / "packages/votustel-desktop/DEBIAN/postinst"
    assert postinst.is_file()
    assert os.stat(postinst).st_mode & stat.S_IXUSR
    assert postinst.read_text(encoding="utf-8").startswith("#!/bin/sh")

    dev = _control_fields(ROOT / "packages/votustel-dev-cyber/DEBIAN/control")
    assert dev["Package"] == "votustel-dev-cyber"
    dev_depends = {d.strip() for d in dev["Depends"].split(",")}
    assert dev_depends == set(_read_list("90-dev-cyber.list")), (
        "votustel-dev-cyber Depends must match packages/lists/90-dev-cyber.list"
    )
    description = dev["Description"].lower()
    assert "permission" in description and "moderation" in description
    assert (ROOT / "packages/votustel-dev-cyber/usr/share/doc/votustel-dev-cyber/README").is_file()


# ---------------------------------------------------------------------------
# Build scripts and overlays
# ---------------------------------------------------------------------------


def test_shell_scripts_pass_bash_syntax_check() -> None:
    scripts = sorted((ROOT / "scripts").glob("*.sh"))
    assert len(scripts) >= 5
    for script in scripts:
        result = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        assert result.returncode == 0, f"bash -n failed for {script.name}: {result.stderr}"
    wrapper = ROOT / "config/overlay/usr/libexec/votustel-installer"
    result = subprocess.run(["sh", "-n", str(wrapper)], capture_output=True, text=True)
    assert result.returncode == 0, f"sh -n failed for installer wrapper: {result.stderr}"


def test_build_iso_prepare_runs_without_root(tmp_path: Path) -> None:
    result = _sh("scripts/build-iso.sh", "--prepare", "--no-render")
    assert result.returncode == 0, result.stdout + result.stderr
    overlay = ROOT / "build/overlay"
    assert (overlay / "usr/lib/votustel/bin/votustel").is_file()
    assert (overlay / "etc/casper.conf").is_file()
    assert "prepare stage complete" in result.stdout.lower()


@pytest.mark.skipif(os.geteuid() == 0, reason="a full build would run as root; covered by --prepare test")
def test_full_iso_build_refuses_to_run_as_non_root() -> None:
    result = _sh("scripts/build-iso.sh")
    assert result.returncode != 0
    combined = (result.stdout + result.stderr).lower()
    assert "needs root" in combined
    assert "--prepare" in combined


def test_package_overlay_is_safe_and_contains_apps_and_assets(tmp_path: Path) -> None:
    dest = tmp_path / "pkg-overlay"
    result = _sh("scripts/assemble-overlay.sh", str(dest), "--package")
    assert result.returncode == 0, result.stdout + result.stderr

    assert not (dest / "etc").exists(), "--package must never install /etc files"
    assert not (dest / "usr/share/applications/org.votustel.Installer.desktop").exists()
    assert not (dest / "usr/libexec/votustel-installer").exists(), "--package must not install installer wrapper"
    for app in ("org.votustel.NetworkStatus.desktop", "org.votustel.SupportCentre.desktop",
                "org.votustel.SpeedTest.desktop", "org.votustel.QuickFix.desktop"):
        assert (dest / "usr/share/applications" / app).is_file()

    for command in ("votustel", "votustel-status", "votustel-support", "votustel-signal",
                    "votustel-outage", "votustel-speedtest", "votustel-toast", "votustel-about",
                    "votustel-network-status", "votustel-support-centre", "votustel-speed-test",
                    "votustel-quick-fix"):
        link = dest / "usr/bin" / command
        assert link.is_symlink(), f"/usr/bin/{command} should be a symlink"
        assert os.readlink(link) == f"/usr/lib/votustel/bin/{command}"
        target = dest / "usr/lib/votustel/bin" / command
        assert target.exists(), f"symlink target missing for {command}"

    for exe in ("votustel", "votustel-network-status", "votustel-support-centre", "votustel-speed-test",
                "votustel-quick-fix"):
        mode = os.stat(dest / "usr/lib/votustel/bin" / exe).st_mode
        assert mode & stat.S_IXUSR, f"{exe} should be executable"

    apps_dir = dest / "usr/lib/votustel/apps"
    for rel in ("votustel_core/identity.py", "votustel_core/roaming.py", "votustel_core/speedtest.py", "votustel_ui.py",
                "votustel_apps.css", "votustel_network_status/app.py",
                "votustel_support_centre/app.py", "votustel_speed_test/app.py",
                "votustel_core/quickfix.py", "votustel_quick_fix/app.py"):
        assert (apps_dir / rel).is_file(), f"missing app file in overlay: {rel}"
    assert not list(apps_dir.rglob("__pycache__")), "overlay must not ship __pycache__"
    assert not list(apps_dir.rglob("*.pyc"))

    for rel in (
        "usr/share/themes/Votustel-Dark/gnome-shell/gnome-shell.css",
        "usr/share/themes/Votustel-Dark/NOTICE.md",
        "usr/share/icons/Votustel/index.theme",
        "usr/share/icons/Votustel/scalable/apps/org.votustel.NetworkStatus.svg",
        "usr/share/icons/hicolor/scalable/apps/org.votustel.SpeedTest.svg",
        "usr/share/icons/hicolor/scalable/apps/org.votustel.QuickFix.svg",
        "usr/share/applications/org.votustel.QuickFix.desktop",
        "usr/share/metainfo/org.votustel.NetworkStatus.metainfo.xml",
        "usr/share/metainfo/org.votustel.SupportCentre.metainfo.xml",
        "usr/share/metainfo/org.votustel.SpeedTest.metainfo.xml",
        "usr/share/metainfo/org.votustel.QuickFix.metainfo.xml",
        "usr/share/doc/votustel-desktop/copyright",
        "usr/share/backgrounds/votustel/votustel-no-signal-night.png",
        "usr/share/backgrounds/votustel/votustel-south-west-dusk.png",
        "usr/share/backgrounds/votustel/votustel-signal-grid.png",
        "usr/share/votustel/branding/logo/votustel-logo.svg",
        "usr/share/votustel/branding/generated/logo/votustel-logo-480.png",
        "usr/share/doc/votustel-desktop/LICENSE",
        "usr/share/doc/votustel-desktop/LICENSE-ARTWORK",
        "usr/share/doc/votustel-desktop/THIRD_PARTY_NOTICES.md",
    ):
        assert (dest / rel).is_file(), f"missing package overlay file: {rel}"

    # Stock GNOME app icons live only in the Votustel icon theme; shipping
    # them in hicolor would overwrite files owned by Ubuntu packages such as
    # epiphany-browser-data.
    assert (dest / "usr/share/icons/Votustel/scalable/apps/org.gnome.Epiphany.svg").is_file()
    assert not (dest / "usr/share/icons/hicolor/scalable/apps/org.gnome.Epiphany.svg").exists()
    assert not (dest / "usr/share/icons/hicolor/scalable/apps/org.gnome.Nautilus.svg").exists()

    assert not (dest / "usr/share/plymouth").exists(), "--package does not install Plymouth"
    assert not (dest / "build").exists()


def test_live_overlay_includes_live_config_theme_and_installer(tmp_path: Path) -> None:
    dest = tmp_path / "live-overlay"
    result = _sh("scripts/assemble-overlay.sh", str(dest), "--live")
    assert result.returncode == 0, result.stdout + result.stderr

    for rel in (
        "etc/os-release",
        "etc/lsb-release",
        "etc/issue",
        "etc/issue.net",
        "etc/hostname",
        "etc/hosts",
        "etc/casper.conf",
        "etc/votustel/release",
        "etc/dconf/profile/user",
        "etc/dconf/db/local.d/00-votustel",
        "etc/dconf/profile/gdm",
        "etc/dconf/db/gdm.d/00-votustel",
        "etc/gdm3/greeter.dconf-defaults",
        "etc/update-manager/release-upgrades",
        "etc/default/grub.d/votustel.cfg",
        "etc/xdg/autostart/votustel-toast.desktop",
        "etc/xdg/mimeapps.list",
        "etc/apt/apt.conf.d/20auto-upgrades",
        "etc/calamares/settings.conf",
        "etc/calamares/branding/votustel/branding.desc",
        "etc/calamares/branding/votustel/logo.png",
        "etc/calamares/branding/votustel/icon.png",
        "etc/calamares/branding/votustel/welcome.png",
        "etc/calamares/modules/unpackfs.conf",
        "etc/calamares/modules/bootloader.conf",
        "usr/share/applications/org.votustel.Installer.desktop",
        "usr/share/applications/org.votustel.QuickFix.desktop",
        "usr/share/metainfo/org.votustel.NetworkStatus.metainfo.xml",
        "usr/share/metainfo/org.votustel.SupportCentre.metainfo.xml",
        "usr/share/metainfo/org.votustel.SpeedTest.metainfo.xml",
        "usr/share/metainfo/org.votustel.QuickFix.metainfo.xml",
        "usr/libexec/votustel-installer",
        "usr/share/plymouth/themes/votustel/votustel.plymouth",
        "usr/share/plymouth/themes/votustel/watermark.png",
        "usr/share/plymouth/themes/votustel/animation-0001.png",
        "usr/share/plymouth/themes/votustel/animation-0012.png",
        "usr/share/grub/themes/votustel/theme.txt",
        "usr/share/grub/themes/votustel/background.png",
        "boot/grub/themes/votustel/theme.txt",
        "boot/grub/themes/votustel/background.png",
        "usr/share/votustel/branding/generated/gdm/logo.png",
        "etc/skel/.local/share/epiphany/bookmarks.gvdb",
        "etc/update-motd.d/10-help-text",
        "etc/update-motd.d/50-motd-news",
        "etc/update-motd.d/91-contract-ua-esm-status",
        "etc/apt/apt.conf.d/51unattended-upgrades-votustel",
        "usr/share/applications/gnome-ubuntu-panel.desktop",
        "usr/share/applications/org.gnome.Epiphany.desktop",
        "usr/share/epiphany-browser/default-bookmarks.rdf",
        "usr/share/gnome-background-properties/00-votustel.xml",
        "usr/share/gnome-shell/extensions/ubuntu-dock@ubuntu.com/metadata.json",
        "usr/share/pixmaps/ubuntu-logo-text.png",
        "usr/share/pixmaps/ubuntu-logo-text-dark.png",
        "usr/share/pixmaps/ubuntu-logo.svg",
        "usr/share/themes/Votustel-Dark/index.theme",
        "usr/share/themes/Votustel-Dark/gtk-3.0/gtk.css",
        "usr/share/themes/Votustel-Dark/gtk-4.0/gtk.css",
        "usr/share/themes/Votustel-Dark/gnome-shell/gdm-background.png",
        "usr/share/votustel/start/index.html",
        "usr/share/votustel/start/network.html",
        "usr/share/votustel/start/support.html",
        "usr/share/votustel/start/speedtest.html",
        "usr/share/votustel/start/about.html",
        "usr/share/votustel/start/style.css",
        "usr/share/doc/votustel-desktop/BRANDING-AUDIT.md",
        "usr/share/icons/Votustel/scalable/apps/org.gnome.Epiphany.svg",
        "usr/share/icons/Votustel/scalable/apps/org.gnome.Nautilus.svg",
        "usr/share/icons/Votustel/scalable/apps/org.gnome.Terminal.svg",
        "usr/share/icons/Votustel/scalable/apps/org.gnome.Settings.svg",
        "usr/share/icons/Votustel/scalable/apps/user-home.svg",
        "usr/share/icons/Votustel/scalable/apps/user-trash.svg",
        "usr/share/icons/Votustel/scalable/apps/folder.svg",
        "usr/share/icons/Votustel/scalable/actions/view-app-grid-ubuntu-symbolic.svg",
        "usr/share/icons/Votustel/scalable/actions/view-app-grid-symbolic.svg",
        "usr/share/icons/Votustel/scalable/places/start-here-symbolic.svg",
    ):
        assert (dest / rel).is_file(), f"missing live overlay file: {rel}"
    for motd in ("10-help-text", "50-motd-news", "91-contract-ua-esm-status"):
        mode = (dest / "etc/update-motd.d" / motd).stat().st_mode
        assert mode & stat.S_IXUSR, f"MOTD fragment {motd} should be executable"
    wrapper_mode = (dest / "usr/libexec/votustel-installer").stat().st_mode
    assert wrapper_mode & stat.S_IXUSR, "live installer wrapper should be executable"
    assert (dest / "etc/skel/.local/share/epiphany/bookmarks.gvdb").read_bytes().startswith(b"GVariant")

    plymouth = list((dest / "usr/share/plymouth/themes/votustel").glob("animation-*.png"))
    assert len(plymouth) == 12
    assert "ModuleName=two-step" in (dest / "usr/share/plymouth/themes/votustel/votustel.plymouth").read_text(
        encoding="utf-8"
    )
    # No build system or repository noise should leak into the overlay.
    for junk in ("node_modules", ".venv", ".git", "tests", "package-lock.json"):
        assert not (dest / junk).exists(), f"overlay should not contain {junk}"
    assert not list((dest / "usr/lib/votustel/apps").rglob("__pycache__"))


def test_assemble_overlay_rejects_missing_destination_and_unknown_options() -> None:
    assert _sh("scripts/assemble-overlay.sh").returncode != 0
    assert _sh("scripts/assemble-overlay.sh", "/tmp/whatever", "--bogus").returncode != 0
    assert _sh("scripts/assemble-overlay.sh", "/", "--package").returncode != 0

def test_overlay_etc_is_readable_by_system_users() -> None:
    # Regression: a 0700 checkout mode on config/overlay/etc was copied onto
    # the image's /etc, so polkitd (user polkitd) could not read its rules and
    # polkit.service failed at boot, breaking GDM autologin and Calamares.
    etc = ROOT / "config/overlay/etc"
    assert stat.S_IMODE(etc.stat().st_mode) == 0o755
    chroot_setup = (ROOT / "scripts/chroot-setup.sh").read_text(encoding="utf-8")
    assert "chown root:root /etc\nchmod 0755 /etc" in chroot_setup
    assert "chown root:root /etc/polkit-1\nchmod 0755 /etc/polkit-1" in chroot_setup
    hosts = (ROOT / "config/overlay/etc/hosts").read_text(encoding="utf-8")
    assert "127.0.1.1" in hosts and "votustel-global-roaming" in hosts


def test_build_deb_bundles_updater_into_desktop_and_keeps_standalone_build() -> None:
    build = (ROOT / "scripts/build-deb.sh").read_text(encoding="utf-8")
    assert 'VERSION="1.1.0"' in build
    assert 'UPDATER_VERSION="1.1.0"' in build
    assert "install_updater_tree()" in build
    assert 'bash "$ROOT/scripts/assemble-overlay.sh" "$STAGE" --package' in build
    assert 'install_updater_tree "$STAGE"' in build
    assert 'install_updater_tree "$UP_STAGE"' in build
    assert "packages/votustel-desktop-kit/usr/share/doc/votustel-desktop-kit/copyright" in build
    assert 'votustel-desktop_${VERSION}_all.deb' in build
    assert 'votustel-dev-cyber_${VERSION}_all.deb' in build
    assert 'votustel-updater_${UPDATER_VERSION}_all.deb' in build
    assert "--updater-only" in build
    for needle in (
        "$ROOT/updater/votustel-updater",
        "$ROOT/updater/votustel_updater/$module",
        "$ROOT/updater/org.votustel.Updater.metainfo.xml",
        "$ROOT/updater/org.votustel.Updater.desktop",
        "$ROOT/updater/README.md",
        "$ROOT/packages/votustel-updater/usr/share/doc/votustel-updater/copyright",
    ):
        assert needle in build, f"build-deb must install updater file: {needle}"


def test_build_iso_bundles_updater_and_quickfix_and_uses_1_0_2_names() -> None:
    build = (ROOT / "scripts/build-iso.sh").read_text(encoding="utf-8")
    assert 'VERSION="1.1.0"' in build
    assert 'ISO_NAME="VOTUSTEL-Linux-1.1.0-amd64.iso"' in build
    assert 'ISO_LABEL="VOTUSTEL 1.1.0 amd64"' in build
    assert 'scripts/build-deb.sh" --no-render' in build
    assert "votustel-desktop_1.1.0_all.deb" in build
    # The 1.1.0 desktop package contains the Updater, so the ISO build must
    # not install the standalone updater package beside it.
    assert "votustel-updater_1.1.0_all.deb" not in build
    assert "apt-get install -y --no-install-recommends" in build
    assert "org.votustel.QuickFix.desktop" in build
    assert "org.votustel.Updater.desktop" in build
    assert "usr/bin/votustel-quick-fix usr/bin/votustel-updater" in build
    assert "VOTUSTEL-Linux-1.1.0-amd64.manifest" in build
    assert 'VOTUSTEL Linux 1.1.0 "Global Roaming"' in build

    updater = _control_fields(ROOT / "packages/votustel-updater/DEBIAN/control")
    assert updater["Version"] == "1.1.0"
    assert "Vodafone, Optus or Telstra" in updater["Description"]
    dev = _control_fields(ROOT / "packages/votustel-dev-cyber/DEBIAN/control")
    assert dev["Version"] == "1.1.0"

    identity = (ROOT / "apps/votustel_core/identity.py").read_text(encoding="utf-8")
    assert 'VERSION = "1.1.0"' in identity
    assert 'CODENAME = "Global Roaming"' in identity
    assert 'DISPLAY_VERSION = "1.1.0"' in identity

    release = (ROOT / "config/overlay/etc/votustel/release").read_text(encoding="utf-8")
    assert 'VERSION="1.1.0"' in release and 'CODENAME="Global Roaming"' in release
    casper = (ROOT / "config/overlay/etc/casper.conf").read_text(encoding="utf-8")
    assert 'export HOST="votustel-global-roaming"' in casper


def test_readme_disclaimer_and_provider_names() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    intro = text[: text.index("## ")]
    intro_flat = " ".join(intro.replace(">", " ").split())
    assert "VOTUSTEL Linux is a non-commercial" in intro_flat
    assert (
        "parody project and is not affiliated with, endorsed by, or connected "
        "to any real-world telecommunications provider anywhere in the world"
    ) in intro_flat
    for name in ("Vodafone", "Optus", "Telstra"):
        assert name in intro, f"README disclaimer must keep naming {name}"
    assert "AT&T" in intro and "AT&TT" in intro
    assert "NBN" not in text
    for other in ("TPG", "Verizon", "T-Mobile", "Vodacom", "Three UK", "Spark NZ"):
        assert other not in text, f"README names an unexpected real provider: {other}"
    roaming_part = text[text.index("US Roaming Mode"):]
    assert "AT&T" in roaming_part and "AT&TT" in roaming_part
    for required in (
        "votustel-status --reset-roaming",
        "Call International Call Centre (Point Nemo)",
        "Deported from US Roaming",
        "Surprise Roaming Fee",
    ):
        assert required in text


def test_disclaimer_and_start_pages_cover_new_features() -> None:
    import sys

    sys.path.insert(0, str(ROOT / "apps"))
    from votustel_core.identity import DISCLAIMER

    flat = " ".join(DISCLAIMER.split())
    assert "non-commercial parody" in flat
    assert (
        "not affiliated with, endorsed by, or connected to any real-world "
        "telecommunications provider anywhere in the world"
    ) in flat
    assert "AT&T" in DISCLAIMER and "AT&TT" in DISCLAIMER
    for other in ("NBN", "TPG", "Verizon", "T-Mobile", "Vodacom"):
        assert other not in DISCLAIMER, f"disclaimer names an unexpected provider: {other}"
    network_html = (ROOT / "config/start/network.html").read_text(encoding="utf-8")
    assert "US Roaming (Simulated)" in network_html
    assert "--reset-roaming" in network_html
    support_html = (ROOT / "config/start/support.html").read_text(encoding="utf-8")
    assert "Call International Call Centre (Point Nemo)" in support_html
    assert "--call-point-nemo" in support_html


def test_1_1_0_codename_is_global_roaming_and_older_kit_history_stays() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert 'VOTUSTEL Linux 1.1.0 "Global Roaming"' in readme
    assert '1.1.0 "kit"' not in readme
    assert "VOTUSTEL Linux 1.0.2" in readme

    for page in ("index.html", "about.html", "network.html", "support.html", "speedtest.html"):
        html = (ROOT / "config/start" / page).read_text(encoding="utf-8")
        assert "1.1.0 &ldquo;Global Roaming&rdquo;" in html, page
        assert "&ldquo;kit&rdquo;" not in html, page

    updater_readme = (ROOT / "updater/README.md").read_text(encoding="utf-8")
    assert "v1.1.0 release (Global Roaming)" in updater_readme
    assert "v1.0.2 release (kit)" in updater_readme
    assert "v1.0.1 release (kit)" in updater_readme

    architecture = (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")
    assert 'VOTUSTEL Linux 1.1.0 "Global Roaming"' in architecture
    assert 'VOTUSTEL Linux 1.0.1 "kit"' in architecture
    assert 'VOTUSTEL Linux 1.0.2 "kit"' in architecture
    assert "votustel-global-roaming" in architecture

    testing = (ROOT / "docs/TESTING.md").read_text(encoding="utf-8")
    assert 'VOTUSTEL Linux 1.1.0 "Global Roaming"' in testing
    assert 'VOTUSTEL Linux 1.0.2 "kit"' in testing

    iso_readme = (ROOT / "iso/README.md").read_text(encoding="utf-8")
    assert '1.1.0 "Global Roaming"' in iso_readme
    assert '1.0.1 "kit"' in iso_readme

    grub_theme = (ROOT / "branding/grub/theme.txt").read_text(encoding="utf-8")
    assert 'VOTUSTEL Linux 1.1.0 - Global Roaming' in grub_theme
    make_brand = (ROOT / "scripts/make_brand_svgs.py").read_text(encoding="utf-8")
    assert 'VOTUSTEL Linux 1.1.0 - Global Roaming' in make_brand
    assert "Name=VOTUSTEL Global Roaming" in make_brand
    plymouth = (ROOT / "branding/plymouth/votustel.plymouth").read_text(encoding="utf-8")
    assert "Name=VOTUSTEL Global Roaming" in plymouth

    for rel in (
        "config/overlay/etc/issue",
        "config/overlay/etc/issue.net",
        "config/overlay/etc/update-motd.d/10-help-text",
        "config/overlay/etc/os-release",
        "config/overlay/usr/lib/os-release",
        "config/overlay/etc/lsb-release",
        "config/overlay/etc/votustel/release",
        "config/iso/grub.cfg",
        "config/iso/loopback.cfg",
        "config/iso/README",
        "config/applications/org.votustel.Installer.desktop",
        "config/overlay/etc/calamares/settings.conf",
        "Makefile",
        "scripts/build-iso.sh",
    ):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "Global Roaming" in text, f"{rel} must name the 1.1.0 codename"
        assert '1.1.0 "kit"' not in text and '1.1.0 \\"kit\\"' not in text, rel

#!/usr/bin/env bash
# Assemble the VOTUSTEL file overlay used by the live image and the preview .deb.
#
# Usage:
#   scripts/assemble-overlay.sh DEST [--live]      full root filesystem overlay
#   scripts/assemble-overlay.sh DEST --package     safe desktop preview overlay
#
# --package installs apps, CLI tools, artwork, themes and icons only. It never
# writes /etc files, display-manager configuration, or boot files.
# --live also adds the live-session overlay from config/overlay/ (os-release,
# casper, dconf defaults, GDM, GRUB defaults, Plymouth and Calamares).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODE="live"
DEST=""

usage() {
    sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

die() {
    echo "assemble-overlay: $*" >&2
    exit 1
}

for arg in "$@"; do
    case "$arg" in
        --package) MODE="package" ;;
        --live) MODE="live" ;;
        -h|--help) usage; exit 0 ;;
        -*) die "unknown option: $arg" ;;
        *)
            [[ -z "$DEST" ]] || die "only one destination may be given"
            DEST="$arg"
            ;;
    esac
done

[[ -n "$DEST" ]] || { usage >&2; exit 2; }
case "$DEST" in
    /|.|..) die "refusing to use unsafe destination: $DEST" ;;
esac

GEN="$ROOT/branding/generated"
required=(
    "$GEN/logo/votustel-logo-480.png"
    "$GEN/logo/votustel-mark-256.png"
    "$GEN/wallpapers/votustel-no-signal-night.png"
    "$GEN/wallpapers/votustel-south-west-dusk.png"
    "$GEN/wallpapers/votustel-signal-grid.png"
    "$GEN/grub/background.png"
    "$GEN/calamares/welcome.png"
    "$GEN/calamares/icon.png"
    "$GEN/calamares/logo.png"
    "$GEN/plymouth/watermark.png"
    "$GEN/plymouth/animation-0012.png"
    "$GEN/pixmaps/ubuntu-logo-text.png"
    "$GEN/pixmaps/ubuntu-logo-text-dark.png"
    "$ROOT/branding/pixmaps/ubuntu-logo.svg"
    "$ROOT/branding/themes/Votustel-Dark/gnome-shell/gnome-shell.css"
    "$ROOT/branding/themes/Votustel-Dark/gtk-3.0/gtk.css"
    "$ROOT/branding/themes/Votustel-Dark/gtk-4.0/gtk.css"
)
for file in "${required[@]}"; do
    [[ -f "$file" ]] || die "missing $file; run scripts/render-assets.sh first"
done

rm -rf -- "$DEST"
mkdir -p "$DEST"

# ---------------------------------------------------------------------------
# Everything in this section is safe for both --package and --live.
# ---------------------------------------------------------------------------

install -d "$DEST/usr/lib/votustel/apps" "$DEST/usr/lib/votustel/bin" "$DEST/usr/bin"
cp -a "$ROOT/apps/." "$DEST/usr/lib/votustel/apps/"
find "$DEST/usr/lib/votustel/apps" -type d -name '__pycache__' -prune -exec rm -rf {} +
find "$DEST/usr/lib/votustel/apps" -type f -name '*.pyc' -delete
cp -a "$ROOT/bin/." "$DEST/usr/lib/votustel/bin/"
find "$DEST/usr/lib/votustel/bin" -type f -exec chmod 0755 {} +
chmod 0755 "$DEST/usr/lib/votustel/bin"/* 2>/dev/null || true

# /usr/bin/<tool> -> /usr/lib/votustel/bin/<tool>
for entry in "$DEST/usr/lib/votustel/bin"/*; do
    name="$(basename "$entry")"
    ln -sfn "/usr/lib/votustel/bin/$name" "$DEST/usr/bin/$name"
done

# Original branding, wallpapers and generated PNG assets.
install -d "$DEST/usr/share/votustel/branding"
cp -a "$ROOT/branding/logo" "$ROOT/branding/wallpapers" "$ROOT/branding/icons" \
      "$ROOT/branding/generated" "$DEST/usr/share/votustel/branding/"
install -d "$DEST/usr/share/backgrounds/votustel"
cp -a "$GEN/wallpapers/." "$DEST/usr/share/backgrounds/votustel/"

# Votustel-Dark GNOME Shell theme (Yaru-dark base + original VOTUSTEL overrides).
install -d "$DEST/usr/share/themes/Votustel-Dark"
cp -a "$ROOT/branding/themes/Votustel-Dark/." "$DEST/usr/share/themes/Votustel-Dark/"
# Wallpaper referenced by the GNOME Shell theme's #lockDialogGroup rule for
# the GDM login/lock screen.
install -m 0644 "$GEN/wallpapers/votustel-no-signal-night.png" \
    "$DEST/usr/share/themes/Votustel-Dark/gnome-shell/gdm-background.png"

# Votustel icon theme + hicolor fallback icons for our apps.
install -d "$DEST/usr/share/icons/Votustel/scalable/apps" \
           "$DEST/usr/share/icons/Votustel/scalable/actions" \
           "$DEST/usr/share/icons/Votustel/scalable/places" \
           "$DEST/usr/share/icons/hicolor/scalable/apps"
install -m 0644 "$ROOT/branding/icons/index.theme" "$DEST/usr/share/icons/Votustel/index.theme"
for icon in "$ROOT"/branding/icons/*.svg; do
    base="$(basename "$icon")"
    [ "$base" = "show-apps-symbolic.svg" ] && continue
    install -m 0644 "$icon" "$DEST/usr/share/icons/Votustel/scalable/apps/"
    # Ship hicolor fallbacks only for VOTUSTEL's own app icons. Replacing
    # stock GNOME icon paths in hicolor conflicts with Ubuntu packages (for
    # example epiphany-browser-data now owns org.gnome.Epiphany.svg); the
    # Votustel icon theme still overrides those icons for the desktop.
    case "$base" in
        org.votustel.*.svg|votustel-logo.svg)
            install -m 0644 "$icon" "$DEST/usr/share/icons/hicolor/scalable/apps/"
            ;;
    esac
done
# Ubuntu Dock requests view-app-grid-ubuntu-symbolic in the ubuntu session
# mode; Yaru points it at the Ubuntu logo. Override it (and the generic name)
# with the original VOTUSTEL symbolic mark so Show Apps is branded too.
for action_icon in view-app-grid-ubuntu-symbolic.svg view-app-grid-symbolic.svg view-app-grid-ubiquity-symbolic.svg; do
    install -m 0644 "$ROOT/branding/icons/show-apps-symbolic.svg" \
        "$DEST/usr/share/icons/Votustel/scalable/actions/$action_icon"
done
install -m 0644 "$ROOT/branding/icons/show-apps-symbolic.svg" \
    "$DEST/usr/share/icons/Votustel/scalable/places/start-here-symbolic.svg"

# Desktop entries for the four apps. The installer launcher is added in --live.
install -d "$DEST/usr/share/applications"
for app in org.votustel.NetworkStatus.desktop org.votustel.SupportCentre.desktop \
           org.votustel.SpeedTest.desktop org.votustel.QuickFix.desktop; do
    install -m 0644 "$ROOT/config/applications/$app" "$DEST/usr/share/applications/$app"
done

# AppStream metadata for the four packaged desktop apps. Local app stores use
# this for the app name, icon, licence and content rating.
install -d "$DEST/usr/share/metainfo"
for meta in org.votustel.NetworkStatus.metainfo.xml org.votustel.SupportCentre.metainfo.xml \
            org.votustel.SpeedTest.metainfo.xml org.votustel.QuickFix.metainfo.xml; do
    install -m 0644 "$ROOT/config/metainfo/$meta" "$DEST/usr/share/metainfo/$meta"
done

# VOTUSTEL Mobile Companion desktop service documentation and user unit.
# The service code and commands are already copied with apps/ and bin/. No
# autostart file is written to /etc in --package mode.
install -d "$DEST/usr/lib/systemd/user" "$DEST/usr/share/doc/votustel-companion"
install -m 0644 "$ROOT/config/systemd/user/votustel-companion.service" \
    "$DEST/usr/lib/systemd/user/votustel-companion.service"
for doc in README.md API.md SECURITY.md TESTING.md VM-COMPATIBILITY.md; do
    install -m 0644 "$ROOT/docs/companion/$doc" \
        "$DEST/usr/share/doc/votustel-companion/$doc"
done
install -m 0644 "$ROOT/mobile/README.md" \
    "$DEST/usr/share/doc/votustel-companion/MOBILE-README.md"

# Local VOTUSTEL start page (default browser homepage and bookmark target).
install -d "$DEST/usr/share/votustel/start"
cp -a "$ROOT/config/start/." "$DEST/usr/share/votustel/start/"
chmod 0644 "$DEST"/usr/share/votustel/start/*

# Licences and documentation shipped with the apps.
install -d "$DEST/usr/share/doc/votustel-desktop"
for doc in README.md LICENSE LICENSE-ARTWORK THIRD_PARTY_NOTICES.md docs/BRANDING-AUDIT.md; do
    [[ -f "$ROOT/$doc" ]] || die "missing required project document: $doc"
    install -m 0644 "$ROOT/$doc" "$DEST/usr/share/doc/votustel-desktop/$(basename "$doc")"
done
install -m 0644 "$ROOT/packages/votustel-desktop/usr/share/doc/votustel-desktop/copyright" \
    "$DEST/usr/share/doc/votustel-desktop/copyright"

# ---------------------------------------------------------------------------
# Live-image and installed-system overlay (skipped for --package).
# ---------------------------------------------------------------------------
if [[ "$MODE" == "live" ]]; then
    cp -a "$ROOT/config/overlay/." "$DEST/"
    # Installer launcher wrapper; keep it executable even if the checkout lost
    # the file mode. The desktop entry runs it through pkexec.
    install -d "$DEST/usr/libexec"
    install -m 0755 "$ROOT/config/overlay/usr/libexec/votustel-installer" \
        "$DEST/usr/libexec/votustel-installer"
    chmod 0755 "$DEST"/etc/update-motd.d/* 2>/dev/null || true
    # Never let a restrictive checkout umask/owner make /etc unreadable to
    # non-root services (polkitd, gdm, NetworkManager, systemd-resolved).
    # Every staged directory (especially /etc/xdg/autostart and /etc/dconf)
    # must be traversable by system users, and every file world-readable.
    find "$DEST" -type d -exec chmod 0755 {} +
    chmod -R a+rX "$DEST"
    chmod 0755 "$DEST" "$DEST/etc"

    # Installer launcher (TryExec hides it once Calamares is removed from the target).
    install -m 0644 "$ROOT/config/applications/org.votustel.Installer.desktop" \
        "$DEST/usr/share/applications/org.votustel.Installer.desktop"

    # Plymouth two-step theme: spinner frames + watermark + theme file.
    install -d "$DEST/usr/share/plymouth/themes/votustel"
    install -m 0644 "$ROOT/branding/plymouth/votustel.plymouth" \
        "$DEST/usr/share/plymouth/themes/votustel/votustel.plymouth"
    cp -a "$GEN/plymouth/." "$DEST/usr/share/plymouth/themes/votustel/"

    # GRUB theme installed on the target system (ISO copy is staged by build-iso.sh).
    # /usr/share/grub/themes is the canonical copy; /boot/grub/themes is also
    # populated so /etc/default/grub.d/votustel.cfg's GRUB_THEME works immediately
    # on installed systems without a separate copy step.
    install -d "$DEST/usr/share/grub/themes/votustel" "$DEST/boot/grub/themes/votustel"
    install -m 0644 "$ROOT/branding/grub/theme.txt" "$DEST/usr/share/grub/themes/votustel/theme.txt"
    install -m 0644 "$GEN/grub/background.png" "$DEST/usr/share/grub/themes/votustel/background.png"
    install -m 0644 "$ROOT/branding/grub/theme.txt" "$DEST/boot/grub/themes/votustel/theme.txt"
    install -m 0644 "$GEN/grub/background.png" "$DEST/boot/grub/themes/votustel/background.png"

    # Calamares branding images (branding.desc itself comes from config/overlay).
    install -d "$DEST/etc/calamares/branding/votustel"
    cp -a "$GEN/calamares/." "$DEST/etc/calamares/branding/votustel/"

    # VOTUSTEL lockups replace Ubuntu's pixmap logos in GNOME Settings/About.
    install -d "$DEST/usr/share/pixmaps"
    install -m 0644 "$GEN/pixmaps/ubuntu-logo-text.png" "$DEST/usr/share/pixmaps/ubuntu-logo-text.png"
    install -m 0644 "$GEN/pixmaps/ubuntu-logo-text-dark.png" "$DEST/usr/share/pixmaps/ubuntu-logo-text-dark.png"
    install -m 0644 "$ROOT/branding/pixmaps/ubuntu-logo.svg" "$DEST/usr/share/pixmaps/ubuntu-logo.svg"
fi

count="$(find "$DEST" -type f -o -type l | wc -l | tr -d ' ')"
echo "assemble-overlay: prepared $MODE overlay at $DEST ($count files and symlinks)"

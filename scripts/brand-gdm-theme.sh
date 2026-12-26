#!/usr/bin/env bash
# Build a VOTUSTEL GDM greeter theme resource from Ubuntu's Yaru greeter
# resource and make it the active gdm-theme.gresource alternative.
#
# Usage: scripts/brand-gdm-theme.sh ROOTFS
#   ROOTFS  root filesystem of the image being built (for example build/chroot)
#
# GDM loads /usr/share/gnome-shell/gdm-theme.gresource (a symlink through
# /etc/alternatives to Yaru's compiled theme). It does not use the user's
# GNOME Shell theme, so the #lockDialogGroup rule in Votustel-Dark is not seen
# by the greeter. This script copies Yaru's resource, appends the VOTUSTEL
# wallpaper rule to every CSS file that styles #lockDialogGroup, embeds
# gdm-background.png, compiles a new resource and selects it with
# update-alternatives. The original Yaru resource is left untouched.
set -euo pipefail

ROOT="${1:?usage: brand-gdm-theme.sh ROOTFS}"
ROOT="${ROOT%/}"
[[ -n "$ROOT" ]] || ROOT="/"
if [[ "$ROOT" == "/" ]]; then
    PREFIX=""
else
    PREFIX="$ROOT"
fi

die() {
    echo "brand-gdm-theme: ERROR: $*" >&2
    exit 1
}

for tool in gresource glib-compile-resources update-alternatives readlink; do
    command -v "$tool" >/dev/null 2>&1 || die "missing host tool: $tool (install libglib2.0-bin and libglib2.0-dev-bin)"
done

YARU_RESOURCE="$PREFIX/usr/share/gnome-shell/theme/Yaru/gnome-shell-theme.gresource"
BACKGROUND="$PREFIX/usr/share/themes/Votustel-Dark/gnome-shell/gdm-background.png"
OUT_DIR="$PREFIX/usr/share/votustel/branding"
OUT="$OUT_DIR/gdm-theme.gresource"
ALT_TARGET="/usr/share/votustel/branding/gdm-theme.gresource"

[[ -f "$YARU_RESOURCE" ]] || die "missing Yaru greeter resource: $YARU_RESOURCE"
[[ -f "$BACKGROUND" ]] || die "missing VOTUSTEL GDM background: $BACKGROUND"

WORK="$(mktemp -d "${TMPDIR:-/tmp}/votustel-gdm-theme.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/root"

# Extract every resource from Yaru's greeter theme so icons, SVG assets and
# all colour variants keep working after recompilation.
gresource list "$YARU_RESOURCE" > "$WORK/resources.txt"
while IFS= read -r path; do
    [[ -n "$path" ]] || continue
    mkdir -p "$WORK/root$(dirname "$path")"
    gresource extract "$YARU_RESOURCE" "$path" > "$WORK/root$path"
done < "$WORK/resources.txt"

install -m 0644 "$BACKGROUND" "$WORK/root/org/gnome/shell/theme/Yaru/gdm-background.png"

# Append the override to every Yaru shell CSS variant that styles the login
# dialog, so the greeter uses the navy VOTUSTEL wallpaper whichever variant
# GDM selects for the current colour scheme.
patched=0
while IFS= read -r css; do
    [[ -n "$css" ]] || continue
    cat >> "$css" <<'CSS'

/* VOTUSTEL GDM login screen background */
#lockDialogGroup {
  background-color: #071426;
  background-image: url("resource:///org/gnome/shell/theme/Yaru/gdm-background.png");
  background-size: cover;
  background-position: center;
}
CSS
    patched=$((patched + 1))
done < <(grep -rl "lockDialogGroup" "$WORK/root" --include='*.css' | sort)
[[ "$patched" -gt 0 ]] || die "no Yaru CSS files with #lockDialogGroup found"

{
    printf '<?xml version="1.0" encoding="UTF-8"?>\n'
    printf '<gresources>\n'
    printf '  <gresource prefix="/">\n'
    (cd "$WORK/root" && find . -type f | LC_ALL=C sort | sed 's|^\./|    <file>|; s|$|</file>|')
    printf '  </gresource>\n'
    printf '</gresources>\n'
} > "$WORK/manifest.gresource.xml"

install -d -m 0755 "$OUT_DIR"
glib-compile-resources --sourcedir="$WORK/root" --target="$OUT" "$WORK/manifest.gresource.xml"
chmod 0644 "$OUT"

if [[ "$ROOT" == "/" ]]; then
    RUN=()
else
    RUN=(chroot "$ROOT")
fi
"${RUN[@]}" update-alternatives --install \
    /usr/share/gnome-shell/gdm-theme.gresource gdm-theme.gresource "$ALT_TARGET" 20 >/dev/null
"${RUN[@]}" update-alternatives --set \
    gdm-theme.gresource "$ALT_TARGET" >/dev/null
resolved="$("${RUN[@]}" readlink -f /usr/share/gnome-shell/gdm-theme.gresource)"
[[ "$resolved" == "$ALT_TARGET" ]] \
    || die "gdm-theme.gresource alternative points to '$resolved', expected '$ALT_TARGET'"

echo "brand-gdm-theme: compiled $OUT ($patched CSS files patched) and selected it as gdm-theme.gresource"

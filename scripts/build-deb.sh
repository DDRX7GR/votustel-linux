#!/usr/bin/env bash
# Build the VOTUSTEL preview .deb packages without root:
#   iso/votustel-desktop_1.1.0_all.deb      apps + CLI + theme + artwork + Updater 1.1.0
#   iso/votustel-dev-cyber_1.1.0_all.deb    optional development/cybersecurity metapackage
#   iso/votustel-updater_1.1.0_all.deb      standalone Updater package (legacy/updater release)
#
# The desktop asset file is named votustel-desktop_1.1.0_all.deb, but its
# dpkg package name is votustel-desktop-kit. Updater 1.0.1 runs apt-get with
# --no-upgrade, which skips a package with the same name as an installed one.
# The votustel-desktop-kit package name (introduced in 1.0.2) lets apt install the update in one
# step: it Breaks/Replaces the old votustel-desktop (<= 1.0.2) and
# votustel-updater (<= 1.0.2) packages and provides both names at 1.1.0. The
# standalone package remains for older systems and the updater release.
#
# Usage: scripts/build-deb.sh [--no-render] [--updater-only]
# The packages target Ubuntu 24.04 (noble) and depend on python3-gi,
# gir1.2-gtk-4.0 and gir1.2-adw-1 from the Ubuntu archive.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="1.1.0"
UPDATER_VERSION="1.1.0"
OUT="$ROOT/iso"
STAGE="$ROOT/build/pkg/votustel-desktop"
UP_STAGE="$ROOT/build/pkg/votustel-updater"
DO_RENDER=1
UPDATER_ONLY=0

for arg in "$@"; do
    case "$arg" in
        --no-render) DO_RENDER=0 ;;
        --updater-only) UPDATER_ONLY=1 ;;
        -h|--help) sed -n '2,14p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "build-deb: unknown option: $arg" >&2; exit 2 ;;
    esac
done

die() { echo "build-deb: ERROR: $*" >&2; exit 1; }

command -v dpkg-deb >/dev/null 2>&1 || die "dpkg-deb is required (install dpkg-dev or dpkg)"
mkdir -p "$OUT" "$ROOT/build/pkg"

install_updater_tree() {
    local dest="$1"
    install -d "$dest/usr/bin" \
               "$dest/usr/libexec" \
               "$dest/usr/lib/votustel-updater/votustel_updater" \
               "$dest/usr/share/applications" \
               "$dest/usr/share/metainfo" \
               "$dest/usr/share/icons/hicolor/scalable/apps" \
               "$dest/usr/share/icons/hicolor/512x512/apps" \
               "$dest/usr/share/pixmaps" \
               "$dest/etc/xdg/autostart" \
               "$dest/etc/NetworkManager/dispatcher.d" \
               "$dest/usr/share/doc/votustel-updater"
    install -m 0755 "$ROOT/updater/votustel-updater" "$dest/usr/bin/votustel-updater"
    install -m 0755 "$ROOT/updater/votustel-updater-resume" "$dest/usr/libexec/votustel-updater-resume"
    install -m 0644 "$ROOT/updater/votustel-updater-resume.desktop" \
        "$dest/etc/xdg/autostart/votustel-updater-resume.desktop"
    install -m 0755 "$ROOT/updater/90-votustel-updater-resume" \
        "$dest/etc/NetworkManager/dispatcher.d/90-votustel-updater-resume"
    for module in __init__.py core.py drivers.py app.py __main__.py; do
        install -m 0644 "$ROOT/updater/votustel_updater/$module" \
            "$dest/usr/lib/votustel-updater/votustel_updater/$module"
    done
    install -m 0644 "$ROOT/updater/votustel_updater/app.css" \
        "$dest/usr/lib/votustel-updater/votustel_updater/app.css"
    install -m 0644 "$ROOT/updater/org.votustel.Updater.desktop" \
        "$dest/usr/share/applications/org.votustel.Updater.desktop"
    install -m 0644 "$ROOT/updater/org.votustel.Updater.metainfo.xml" \
        "$dest/usr/share/metainfo/org.votustel.Updater.metainfo.xml"
    install -m 0644 "$ROOT/updater/votustel-updater.svg" \
        "$dest/usr/share/icons/hicolor/scalable/apps/org.votustel.Updater.svg"
    install -m 0644 "$ROOT/updater/votustel-updater.svg" \
        "$dest/usr/share/icons/hicolor/scalable/apps/votustel-updater.svg"
    install -m 0644 "$ROOT/updater/votustel-updater.png" \
        "$dest/usr/share/icons/hicolor/512x512/apps/org.votustel.Updater.png"
    install -m 0644 "$ROOT/updater/votustel-updater.png" \
        "$dest/usr/share/icons/hicolor/512x512/apps/votustel-updater.png"
    install -m 0644 "$ROOT/updater/votustel-updater.png" \
        "$dest/usr/share/pixmaps/votustel-updater.png"
    install -m 0644 "$ROOT/updater/README.md" \
        "$dest/usr/share/doc/votustel-updater/README.md"
    install -m 0644 "$ROOT/LICENSE" \
        "$dest/usr/share/doc/votustel-updater/LICENSE"
    install -m 0644 "$ROOT/LICENSE-ARTWORK" \
        "$dest/usr/share/doc/votustel-updater/LICENSE-ARTWORK"
    install -m 0644 "$ROOT/packages/votustel-updater/usr/share/doc/votustel-updater/copyright" \
        "$dest/usr/share/doc/votustel-updater/copyright"
}

if [[ "$UPDATER_ONLY" == "0" ]]; then
    if [[ "$DO_RENDER" == "1" ]]; then
        bash "$ROOT/scripts/render-assets.sh"
    fi

    # --- votustel-desktop (includes the VOTUSTEL Updater) -------------------
    bash "$ROOT/scripts/assemble-overlay.sh" "$STAGE" --package
    install_updater_tree "$STAGE"
    install -d "$STAGE/usr/share/doc/votustel-desktop-kit"
    install -m 0644 "$ROOT/README.md" "$STAGE/usr/share/doc/votustel-desktop-kit/README.md"
    install -m 0644 "$ROOT/packages/votustel-desktop-kit/usr/share/doc/votustel-desktop-kit/copyright" \
        "$STAGE/usr/share/doc/votustel-desktop-kit/copyright"
    install -d "$STAGE/DEBIAN"
    install -m 0644 "$ROOT/packages/votustel-desktop/DEBIAN/control" "$STAGE/DEBIAN/control"
    install -m 0755 "$ROOT/packages/votustel-desktop/DEBIAN/postinst" "$STAGE/DEBIAN/postinst"
    installed_kb="$(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)"
    sed -i "s/^Installed-Size: .*/Installed-Size: $installed_kb/" "$STAGE/DEBIAN/control"

    desktop_deb="$OUT/votustel-desktop_${VERSION}_all.deb"
    rm -f "$desktop_deb"
    dpkg-deb --root-owner-group --build "$STAGE" "$desktop_deb" >/dev/null

    # --- votustel-dev-cyber (metapackage) ----------------------------------
    dev_src="$ROOT/packages/votustel-dev-cyber"
    dev_deb="$OUT/votustel-dev-cyber_${VERSION}_all.deb"
    rm -f "$dev_deb"
    dpkg-deb --root-owner-group --build "$dev_src" "$dev_deb" >/dev/null
fi

# --- votustel-updater (standalone package; legacy and updater release) ------
rm -rf "$UP_STAGE"
install_updater_tree "$UP_STAGE"
install -d "$UP_STAGE/DEBIAN"
install -m 0644 "$ROOT/packages/votustel-updater/DEBIAN/control" "$UP_STAGE/DEBIAN/control"
install -m 0755 "$ROOT/packages/votustel-updater/DEBIAN/postinst" "$UP_STAGE/DEBIAN/postinst"
installed_kb="$(du -sk --exclude=DEBIAN "$UP_STAGE" | cut -f1)"
sed -i "s/^Installed-Size: .*/Installed-Size: $installed_kb/" "$UP_STAGE/DEBIAN/control"

updater_deb="$OUT/votustel-updater_${UPDATER_VERSION}_all.deb"
rm -f "$updater_deb"
dpkg-deb --root-owner-group --build "$UP_STAGE" "$updater_deb" >/dev/null

if [[ "$UPDATER_ONLY" == "1" ]]; then
    ( cd "$OUT" && sha256sum "$(basename "$updater_deb")" > "votustel-updater_${UPDATER_VERSION}_all.deb.sha256" )
    echo "build-deb: built package"
    ls -lh "$updater_deb"
    cat "$OUT/votustel-updater_${UPDATER_VERSION}_all.deb.sha256"
    cat <<'EOF'

Inspect without installing (works on any Debian/Ubuntu host):
  dpkg-deb -I iso/votustel-updater_1.1.0_all.deb
  dpkg-deb -c iso/votustel-updater_1.1.0_all.deb | less
Install on VOTUSTEL Linux 1.0.1 / Ubuntu 24.04:
  sudo apt-get install -y ./iso/votustel-updater_1.1.0_all.deb
On VOTUSTEL Linux 1.1.0 the Updater is already inside votustel-desktop.
EOF
else
    ( cd "$OUT" && sha256sum "$(basename "$desktop_deb")" "$(basename "$dev_deb")" \
        "$(basename "$updater_deb")" > SHA256SUMS.debs )
    echo "build-deb: built packages"
    ls -lh "$desktop_deb" "$dev_deb" "$updater_deb"
    cat "$OUT/SHA256SUMS.debs"
    cat <<'EOF'

Inspect without installing (works on any Debian/Ubuntu host):
  dpkg-deb -I iso/votustel-desktop_1.1.0_all.deb
  dpkg-deb -c iso/votustel-desktop_1.1.0_all.deb | less
Install on Ubuntu 24.04 for a preview (does NOT change Ubuntu identity or boot):
  sudo apt-get install -y ./iso/votustel-desktop_1.1.0_all.deb
  The file votustel-desktop_1.1.0_all.deb contains package
  votustel-desktop-kit (with the VOTUSTEL Updater). It replaces the old
  votustel-desktop (<= 1.0.2) and votustel-updater (<= 1.0.2) packages
  automatically, including from Updater 1.0.1 on VOTUSTEL Linux 1.0.1.
Optional dev/cyber tools metapackage:
  sudo apt-get install -y ./iso/votustel-dev-cyber_1.1.0_all.deb
Standalone Updater package (for systems before the bundled Updater):
  sudo apt-get install -y ./iso/votustel-updater_1.1.0_all.deb
EOF
fi

#!/usr/bin/env bash
# Build the VOTUSTEL preview .deb packages without root:
#   iso/votustel-desktop_1.0.1_all.deb      apps + CLI + theme + artwork (no /etc changes)
#   iso/votustel-dev-cyber_1.0.1_all.deb    optional development/cybersecurity metapackage
#   iso/votustel-updater_1.0.2_all.deb      manual VOTUSTEL update checker app
#
# Usage: scripts/build-deb.sh [--no-render] [--updater-only]
# The packages target Ubuntu 24.04 (noble) and depend on python3-gi,
# gir1.2-gtk-4.0 and gir1.2-adw-1 from the Ubuntu archive.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="1.0.1"
UPDATER_VERSION="1.0.2"
OUT="$ROOT/iso"
STAGE="$ROOT/build/pkg/votustel-desktop"
UP_STAGE="$ROOT/build/pkg/votustel-updater"
DO_RENDER=1
UPDATER_ONLY=0

for arg in "$@"; do
    case "$arg" in
        --no-render) DO_RENDER=0 ;;
        --updater-only) UPDATER_ONLY=1 ;;
        -h|--help) sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "build-deb: unknown option: $arg" >&2; exit 2 ;;
    esac
done

die() { echo "build-deb: ERROR: $*" >&2; exit 1; }

command -v dpkg-deb >/dev/null 2>&1 || die "dpkg-deb is required (install dpkg-dev or dpkg)"
mkdir -p "$OUT" "$ROOT/build/pkg"

if [[ "$UPDATER_ONLY" == "0" ]]; then
    if [[ "$DO_RENDER" == "1" ]]; then
        bash "$ROOT/scripts/render-assets.sh"
    fi

    # --- votustel-desktop ---------------------------------------------------
    bash "$ROOT/scripts/assemble-overlay.sh" "$STAGE" --package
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

# --- votustel-updater -------------------------------------------------------
rm -rf "$UP_STAGE"
install -d "$UP_STAGE/DEBIAN" \
           "$UP_STAGE/usr/bin" \
           "$UP_STAGE/usr/lib/votustel-updater/votustel_updater" \
           "$UP_STAGE/usr/share/applications" \
           "$UP_STAGE/usr/share/metainfo" \
           "$UP_STAGE/usr/share/icons/hicolor/scalable/apps" \
           "$UP_STAGE/usr/share/icons/hicolor/512x512/apps" \
           "$UP_STAGE/usr/share/pixmaps" \
           "$UP_STAGE/usr/share/doc/votustel-updater"
install -m 0755 "$ROOT/updater/votustel-updater" "$UP_STAGE/usr/bin/votustel-updater"
for module in __init__.py core.py app.py __main__.py; do
    install -m 0644 "$ROOT/updater/votustel_updater/$module" \
        "$UP_STAGE/usr/lib/votustel-updater/votustel_updater/$module"
done
install -m 0644 "$ROOT/updater/votustel_updater/app.css" \
    "$UP_STAGE/usr/lib/votustel-updater/votustel_updater/app.css"
install -m 0644 "$ROOT/updater/org.votustel.Updater.desktop" \
    "$UP_STAGE/usr/share/applications/org.votustel.Updater.desktop"
install -m 0644 "$ROOT/updater/org.votustel.Updater.metainfo.xml" \
    "$UP_STAGE/usr/share/metainfo/org.votustel.Updater.metainfo.xml"
install -m 0644 "$ROOT/updater/votustel-updater.svg" \
    "$UP_STAGE/usr/share/icons/hicolor/scalable/apps/org.votustel.Updater.svg"
install -m 0644 "$ROOT/updater/votustel-updater.svg" \
    "$UP_STAGE/usr/share/icons/hicolor/scalable/apps/votustel-updater.svg"
install -m 0644 "$ROOT/updater/votustel-updater.png" \
    "$UP_STAGE/usr/share/icons/hicolor/512x512/apps/org.votustel.Updater.png"
install -m 0644 "$ROOT/updater/votustel-updater.png" \
    "$UP_STAGE/usr/share/icons/hicolor/512x512/apps/votustel-updater.png"
install -m 0644 "$ROOT/updater/votustel-updater.png" \
    "$UP_STAGE/usr/share/pixmaps/votustel-updater.png"
install -m 0644 "$ROOT/packages/votustel-updater/DEBIAN/control" "$UP_STAGE/DEBIAN/control"
install -m 0755 "$ROOT/packages/votustel-updater/DEBIAN/postinst" "$UP_STAGE/DEBIAN/postinst"
install -m 0644 "$ROOT/updater/README.md" "$UP_STAGE/usr/share/doc/votustel-updater/README.md"
install -m 0644 "$ROOT/LICENSE" "$UP_STAGE/usr/share/doc/votustel-updater/LICENSE"
install -m 0644 "$ROOT/LICENSE-ARTWORK" "$UP_STAGE/usr/share/doc/votustel-updater/LICENSE-ARTWORK"
install -m 0644 "$ROOT/packages/votustel-updater/usr/share/doc/votustel-updater/copyright" \
    "$UP_STAGE/usr/share/doc/votustel-updater/copyright"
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
  dpkg-deb -I iso/votustel-updater_1.0.2_all.deb
  dpkg-deb -c iso/votustel-updater_1.0.2_all.deb | less
Install on Ubuntu 24.04 / VOTUSTEL Linux:
  sudo apt-get install -y ./iso/votustel-updater_1.0.2_all.deb
Then open VOTUSTEL Updater from the applications menu.
EOF
else
    ( cd "$OUT" && sha256sum "$(basename "$desktop_deb")" "$(basename "$dev_deb")" \
        "$(basename "$updater_deb")" > SHA256SUMS.debs )
    echo "build-deb: built packages"
    ls -lh "$desktop_deb" "$dev_deb" "$updater_deb"
    cat "$OUT/SHA256SUMS.debs"
    cat <<'EOF'

Inspect without installing (works on any Debian/Ubuntu host):
  dpkg-deb -I iso/votustel-desktop_1.0.1_all.deb
  dpkg-deb -c iso/votustel-desktop_1.0.1_all.deb | less
Install on Ubuntu 24.04 for a preview (does NOT change Ubuntu identity or boot):
  sudo apt-get install -y ./iso/votustel-desktop_1.0.1_all.deb
Optional dev/cyber tools metapackage:
  sudo apt-get install -y ./iso/votustel-dev-cyber_1.0.1_all.deb
VOTUSTEL Updater companion app:
  sudo apt-get install -y ./iso/votustel-updater_1.0.2_all.deb
EOF
fi

#!/usr/bin/env bash
# Build the VOTUSTEL preview .deb packages without root:
#   iso/votustel-desktop_1.0.0_all.deb      apps + CLI + theme + artwork (no /etc changes)
#   iso/votustel-dev-cyber_1.0.0_all.deb    optional development/cybersecurity metapackage
#
# Usage: scripts/build-deb.sh [--no-render]
# The packages target Ubuntu 24.04 (noble) amd64 and depend on python3-gi,
# gir1.2-gtk-4.0 and gir1.2-adw-1 from the Ubuntu archive.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="1.0.0"
OUT="$ROOT/iso"
STAGE="$ROOT/build/pkg/votustel-desktop"
DO_RENDER=1

for arg in "$@"; do
    case "$arg" in
        --no-render) DO_RENDER=0 ;;
        -h|--help) sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "build-deb: unknown option: $arg" >&2; exit 2 ;;
    esac
done

die() { echo "build-deb: ERROR: $*" >&2; exit 1; }

command -v dpkg-deb >/dev/null 2>&1 || die "dpkg-deb is required (install dpkg-dev or dpkg)"
mkdir -p "$OUT" "$ROOT/build/pkg"

if [[ "$DO_RENDER" == "1" ]]; then
    bash "$ROOT/scripts/render-assets.sh"
fi

# --- votustel-desktop -------------------------------------------------------
bash "$ROOT/scripts/assemble-overlay.sh" "$STAGE" --package
install -d "$STAGE/DEBIAN"
install -m 0644 "$ROOT/packages/votustel-desktop/DEBIAN/control" "$STAGE/DEBIAN/control"
install -m 0755 "$ROOT/packages/votustel-desktop/DEBIAN/postinst" "$STAGE/DEBIAN/postinst"
installed_kb="$(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)"
sed -i "s/^Installed-Size: .*/Installed-Size: $installed_kb/" "$STAGE/DEBIAN/control"

desktop_deb="$OUT/votustel-desktop_${VERSION}_all.deb"
rm -f "$desktop_deb"
dpkg-deb --root-owner-group --build "$STAGE" "$desktop_deb" >/dev/null

# --- votustel-dev-cyber (metapackage) --------------------------------------
dev_src="$ROOT/packages/votustel-dev-cyber"
dev_deb="$OUT/votustel-dev-cyber_${VERSION}_all.deb"
rm -f "$dev_deb"
dpkg-deb --root-owner-group --build "$dev_src" "$dev_deb" >/dev/null

( cd "$OUT" && sha256sum "$(basename "$desktop_deb")" "$(basename "$dev_deb")" > SHA256SUMS.debs )

echo "build-deb: built packages"
ls -lh "$desktop_deb" "$dev_deb"
cat "$OUT/SHA256SUMS.debs"
cat <<'EOF'

Inspect without installing (works on any Debian/Ubuntu host):
  dpkg-deb -I iso/votustel-desktop_1.0.0_all.deb
  dpkg-deb -c iso/votustel-desktop_1.0.0_all.deb | less
Install on Ubuntu 24.04 for a preview (does NOT change Ubuntu identity or boot):
  sudo apt-get install -y ./iso/votustel-desktop_1.0.0_all.deb
Optional dev/cyber tools metapackage:
  sudo apt-get install -y ./iso/votustel-dev-cyber_1.0.0_all.deb
EOF

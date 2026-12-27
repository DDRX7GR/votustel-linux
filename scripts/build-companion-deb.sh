#!/usr/bin/env bash
# Build the standalone VOTUSTEL Mobile Companion desktop package:
#   votustel-companion_1.0.1_all.deb
# It installs the companion service, its CLI commands and the user systemd
# unit. It does not touch the VOTUSTEL desktop kit, the Updater or stable
# v1.0.x release packages.
#
# Usage: scripts/build-companion-deb.sh [--version 1.0.1] [--out DIR]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="1.0.1"
OUT="$ROOT/iso"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --version) VERSION="${2:?--version needs a value}"; shift 2 ;;
        --out) OUT="${2:?--out needs a value}"; shift 2 ;;
        -h|--help) sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "build-companion-deb: unknown option: $1" >&2; exit 2 ;;
    esac
done

die() { echo "build-companion-deb: ERROR: $*" >&2; exit 1; }
command -v dpkg-deb >/dev/null 2>&1 || die "dpkg-deb is required"

STAGE="$ROOT/build/pkg/votustel-companion"
BASE="$STAGE/usr/lib/votustel-companion"
rm -rf "$STAGE"
mkdir -p "$OUT" "$BASE/apps/votustel_companion" "$BASE/apps/votustel_core" "$BASE/bin" \
         "$STAGE/usr/bin" "$STAGE/usr/lib/systemd/user" "$STAGE/usr/share/doc/votustel-companion" \
         "$STAGE/DEBIAN"

install -m 0644 "$ROOT"/apps/votustel_companion/*.py "$BASE/apps/votustel_companion/"
install -m 0644 "$ROOT/apps/votustel_companion/update-signing-key.pub" "$BASE/apps/votustel_companion/update-signing-key.pub"
install -m 0644 "$ROOT"/apps/votustel_core/*.py "$BASE/apps/votustel_core/"
install -m 0755 "$ROOT/bin/votustel-companion" "$ROOT/bin/votustel-companiond" "$BASE/bin/"
ln -sf /usr/lib/votustel-companion/bin/votustel-companion "$STAGE/usr/bin/votustel-companion"
ln -sf /usr/lib/votustel-companion/bin/votustel-companiond "$STAGE/usr/bin/votustel-companiond"
install -m 0644 "$ROOT/config/systemd/user/votustel-companion.service" "$STAGE/usr/lib/systemd/user/votustel-companion.service"
install -m 0644 "$ROOT/docs/companion/README.md" "$STAGE/usr/share/doc/votustel-companion/README.md"
install -m 0644 "$ROOT/docs/companion/API.md" "$STAGE/usr/share/doc/votustel-companion/API.md"
install -m 0644 "$ROOT/docs/companion/SECURITY.md" "$STAGE/usr/share/doc/votustel-companion/SECURITY.md"
install -m 0644 "$ROOT/LICENSE" "$STAGE/usr/share/doc/votustel-companion/LICENSE"

cat > "$STAGE/DEBIAN/control" <<EOF
Package: votustel-companion
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Maintainer: VOTUSTEL Linux contributors <noreply@votustel.invalid>
Depends: python3 (>= 3.10), python3-cryptography, python3-dbus, python3-gi, apt
Recommends: avahi-utils, pkexec
Installed-Size: $(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)
Description: VOTUSTEL Mobile Companion desktop service
 Local-only companion service for the VOTUSTEL Mobile Companion Android app.
 It provides the votustel-companiond user service, the votustel-companion
 control command, and a pinned Ed25519 signed-update verifier.
EOF
cat > "$STAGE/usr/share/doc/votustel-companion/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: votustel-companion
Source: https://github.com/DDRX7GR/votustel-linux
Files: *
Copyright: VOTUSTEL Linux contributors
License: MIT
EOF

DEB="$OUT/votustel-companion_${VERSION}_all.deb"
rm -f "$DEB"
dpkg-deb --root-owner-group --build "$STAGE" "$DEB" >/dev/null
printf 'Built %s (%s bytes)\n' "$DEB" "$(stat -c %s "$DEB")"
printf 'SHA-256 %s\n' "$(sha256sum "$DEB" | cut -d' ' -f1)"

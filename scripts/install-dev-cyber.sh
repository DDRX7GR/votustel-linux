#!/usr/bin/env bash
# Install the OPTIONAL development and cybersecurity tool set on a running
# VOTUSTEL Linux (or Ubuntu 24.04) system.
#
# Usage: sudo scripts/install-dev-cyber.sh [--yes]
#
# This installs the same tools as packages/lists/90-dev-cyber.list plus the
# votustel-dev-cyber metapackage, so apt knows the set is optional and separate
# from the base image. Security tools must be used only on systems and networks
# where you have permission. VOTUSTEL has no keyword bans, content filter, or
# moderation tooling.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ASSUME_YES=0
for arg in "$@"; do
    case "$arg" in
        --yes|-y) ASSUME_YES=1 ;;
        -h|--help) sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "install-dev-cyber: unknown option: $arg" >&2; exit 2 ;;
    esac
done

die() { echo "install-dev-cyber: ERROR: $*" >&2; exit 1; }

[[ "${EUID:-$(id -u)}" -eq 0 ]] || die "run this script with sudo: sudo scripts/install-dev-cyber.sh"
command -v apt-get >/dev/null 2>&1 || die "apt-get is required"
[[ -r "$ROOT/packages/lists/90-dev-cyber.list" ]] || die "cannot find packages/lists/90-dev-cyber.list"

cat <<'EOF'
VOTUSTEL optional dev + cybersecurity tools
===========================================
This will install: Python 3 (pip, venv), Git, OpenSSH client, Wireshark, Nmap,
tcpdump, Docker (docker.io + compose v2), VirtualBox guest utilities,
build-essential, gdb, strace, ltrace, net-tools, dnsutils, whois, traceroute,
mtr-tiny, tmux, jq, vim and binwalk.

PERMISSION NOTICE
  Use security tools only on systems and networks where you have permission.
  Capturing traffic or scanning networks without authorisation can be unlawful.
  Docker group membership is equivalent to root-level access.
  VirtualBox guest utilities only help inside a VirtualBox virtual machine.

VOTUSTEL Linux has no keyword auto-bans, content filter, or moderation tool.
EOF

if [[ "$ASSUME_YES" != "1" ]]; then
    read -r -p "Continue installing these optional tools? [y/N] " reply
    case "$reply" in
        y|Y|yes|YES) ;;
        *) echo "Cancelled. Nothing was installed."; exit 1 ;;
    esac
fi

mapfile -t PACKAGES < <(sed -e 's/#.*//' -e 's/[[:space:]]//g' "$ROOT/packages/lists/90-dev-cyber.list" | sed '/^$/d')
[[ ${#PACKAGES[@]} -gt 0 ]] || die "package list is empty"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y "${PACKAGES[@]}"

# Register the optional metapackage too, so it shows up in dpkg/apt as a set.
if command -v dpkg-deb >/dev/null 2>&1; then
    tmp="$(mktemp -d)"
    trap 'rm -rf "$tmp"' EXIT
    dpkg-deb --root-owner-group --build "$ROOT/packages/votustel-dev-cyber" \
        "$tmp/votustel-dev-cyber_1.0.0_all.deb" >/dev/null
    apt-get install -y "$tmp/votustel-dev-cyber_1.0.0_all.deb"
fi

cat <<'EOF'

Optional tools installed. Notes:
  * Docker is installed but not enabled. To use it:
      sudo systemctl enable --now docker
      sudo usermod -aG docker "$USER"    # log out and back in; this is root-equivalent
  * Wireshark capture usually needs root or the wireshark group:
      sudo usermod -aG wireshark "$USER"
  * Remove the set later with:
      sudo apt-get remove --purge votustel-dev-cyber
      sudo apt-get autoremove --purge

Remember: use these tools only where you have permission.
EOF

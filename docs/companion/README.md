# VOTUSTEL Mobile Companion for the desktop

The desktop side lives in `apps/votustel_companion/`. It is a user-level Python service. It uses `votustel_core.identity` and `votustel_core.paths` from the existing app core.

**SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra**

## Files

- `apps/votustel_companion/` — service code: cryptography, private store, HTTPS server, Bluetooth RFCOMM transport, settings allow-list, update verification, events and admin socket.
- `bin/votustel-companiond` — starts the long-running service.
- `bin/votustel-companion` — local desktop controls: `pair`, `status`, `devices`, `revoke`, `notify`, `changes`, `daemon`.
- `config/systemd/user/votustel-companion.service` — user service unit.
- `config/overlay/etc/xdg/autostart/org.votustel.Companion.desktop` — GNOME autostart entry for live images and systems installed from the ISO.
- `mobile/` — Android Studio project.
- This documentation folder.

Existing packaging copies `apps/` and `bin/`, so the service and commands travel inside the VOTUSTEL overlay and `.deb`. The overlay also installs the user unit and service documentation.

## Run from a checkout

Ubuntu 24.04 needs these Python packages: `python3-cryptography`, `python3-dbus` (Bluetooth registration), and the existing `python3-gi` dependency. `avahi-utils` gives local mDNS advertisement.

```bash
# Terminal 1: run the service in the foreground
./bin/votustel-companiond

# Terminal 2: open a pairing window and confirm the phone's code
./bin/votustel-companion pair

# Optional: make a discoverable Bluetooth adapter findable as "VOTUSTEL <hostname>"
bluetoothctl discoverable on
```

The service binds HTTPS only to private IPv4 addresses on port 38465. It refuses public addresses. If no private address exists, HTTPS does not start and the reason is printed. For a manual bind, use `--bind 192.168.1.20`. The loopback address `127.0.0.1` is accepted only for explicit tests and local checks.

The admin socket is `$XDG_RUNTIME_DIR/votustel-companion/admin.sock` with directory mode 0700 and socket mode 0600. It has no TCP listener.

## Run as an installed user service

On a system built from this source tree, enable the user unit as the desktop user:

```bash
systemctl --user enable --now votustel-companion.service
systemctl --user status votustel-companion.service
```

The ISO overlay's GNOME autostart entry starts the same service at login. No root daemon is used. The stable v1.0.2 release assets do not contain this service; do not claim they do. The service is in this repository for the next package build.

## Common desktop commands

```bash
votustel-companion status
votustel-companion pair                 # pair a phone and compare its six-digit code
votustel-companion pair --bluetooth     # same, with a reminder to enable discoverability
votustel-companion devices
votustel-companion revoke <device-id>
votustel-companion notify "Message text for paired phones"
votustel-companion changes              # approve or reject sensitive setting changes
```

The companion does not change the existing Updater application. Update installation through the companion stays disabled until a real signed update setup is published. See [API.md](API.md), [SECURITY.md](SECURITY.md), [TESTING.md](TESTING.md) and [VM-COMPATIBILITY.md](VM-COMPATIBILITY.md).

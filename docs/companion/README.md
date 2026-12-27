# VOTUSTEL Mobile Companion for the desktop

The desktop side lives in `apps/votustel_companion/`. It is a user-level Python service. It uses `votustel_core.identity` and `votustel_core.paths` from the existing app core.

**SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra**

## Files

- `apps/votustel_companion/` — service code: cryptography, private store, HTTPS server, Bluetooth RFCOMM transport, settings allow-list, signed update verification and install, events and admin socket.
- `apps/votustel_companion/update-signing-key.pub` — the pinned Ed25519 update signing public key (hex).
- `scripts/sign-update-manifest.py` — signs a desktop or Android update manifest with the private Ed25519 key.
- `scripts/build-companion-deb.sh` — builds the standalone `votustel-companion_<version>_all.deb` package.
- `bin/votustel-companiond` — starts the long-running service.
- `bin/votustel-companion` — local desktop controls: `pair`, `status`, `devices`, `revoke`, `notify`, `changes`, `update-status`, `update-check`, `update-install`, `daemon`.
- `config/systemd/user/votustel-companion.service` — user service unit.
- `config/overlay/etc/xdg/autostart/org.votustel.Companion.desktop` — GNOME autostart entry for live images and systems installed from the ISO.
- `mobile/` — Android Studio project.
- This documentation folder.

Existing packaging copies `apps/` and `bin/`, so the service and commands travel inside the VOTUSTEL overlay and `.deb`. The overlay also installs the user unit and service documentation.

## Run from a checkout

Ubuntu 24.04 needs these Python packages: `python3-cryptography`, `python3-dbus` (Bluetooth registration), and the existing `python3-gi` dependency. `avahi-utils` gives local mDNS advertisement. `pkexec` and `apt` are used for the signed update install prompt.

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

The standalone companion package is built with:

```bash
scripts/build-companion-deb.sh --version 1.0.1 --out /tmp/companion-deb
```

Its dpkg package name is `votustel-companion`. It installs the service to `/usr/lib/votustel-companion/`, the commands `votustel-companion` and `votustel-companiond` to `/usr/bin/`, and the user unit to `/usr/lib/systemd/user/votustel-companion.service`. It does not touch the VOTUSTEL desktop kit, the VOTUSTEL Updater or the stable v1.0.x packages.

## Common desktop commands

```bash
votustel-companion status
votustel-companion pair                 # pair a phone and compare its six-digit code
votustel-companion pair --bluetooth     # same, with a reminder to enable discoverability
votustel-companion devices
votustel-companion revoke <device-id>
votustel-companion notify "Message text for paired phones"
votustel-companion changes              # approve or reject sensitive setting changes
votustel-companion update-status        # show installed version, pinned key, update state
votustel-companion update-check         # read the signed GitHub release feed and verify it
votustel-companion update-install       # download, verify and install the offered companion
```

## Signed updates

Update checking and installation are enabled. The desktop pins the Ed25519 public key in `apps/votustel_companion/update-signing-key.pub`, reads `votustel-update-desktop.json` and its `.sig` from the assets of releases in `https://api.github.com/repos/DDRX7GR/votustel-linux/releases`, and verifies the detached signature over the exact manifest bytes. It then checks the downloaded `.deb` size, SHA-256, dpkg package name (`votustel-companion`), package version, contained paths and the presence of `usr/bin/votustel-companiond`. Older versions and the same version are refused. A valid update is installed with `pkexec apt-get install -y --no-install-recommends <verified local .deb>`; only that local companion package is passed to apt. If any check fails, the update is refused with a clear reason and nothing is installed. The first signed feed is the pre-release `companion-update-1.0.0` with version 1.0.1.

### Update signing key: where the private key is and how to replace it

- **Current private key (outside the repository, never commit it):** `/workspace/chats/12bb828b05beacff6b89f491/signing/votustel-update-signing-key.ed25519`, mode 0600, Ed25519 PKCS#8 PEM. This path is outside the `votustel-linux` Git work tree. `.gitignore` also excludes `/signing/`, `*.ed25519`, `votustel-update-signing-key*` and `*.priv`. The public key is in `signing/votustel-update-signing-key.pub` there and is pinned in the repository as hex `1963de1d9c42c2dc293a18d7cbf6338491eff374e2179fca7d40d1ac51836c91`.
- The APK release signing key (`mobile/keystore.properties`, the non-production JKS outside the repo) is separate and was not changed.
- To replace the update key with Ohe's own:
  1. Create a new Ed25519 private key outside the repository, for example:
     ```bash
     python3 - <<'PY'
     from cryptography.hazmat.primitives import serialization
     from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
     key = Ed25519PrivateKey.generate()
     open("/home/ohe/votustel-signing/votustel-update-signing-key.ed25519", "wb").write(
         key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
     )
     print(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex())
     PY
     chmod 600 /home/ohe/votustel-signing/votustel-update-signing-key.ed25519
     ```
  2. Put the new public key hex in these three places, all the same value: `apps/votustel_companion/update-signing-key.pub`, `PINNED_PUBLIC_KEY_HEX` in `apps/votustel_companion/updates.py`, and `PINNED_PUBLIC_KEY_HEX` in `mobile/app/src/main/java/org/votustel/companion/security/UpdateVerifier.kt`.
  3. Sign new manifests with `scripts/sign-update-manifest.py --key /home/ohe/votustel-signing/votustel-update-signing-key.ed25519 ...`.
  4. Rebuild and publish the desktop package, the APKs and the signed manifests. Apps built with the old pinned key will refuse the new manifests until they are rebuilt with the new pinned key.
- The signing tool reads the manifest JSON, fills `size` and `sha256` from `--package`, checks the manifest against the public key, and writes the exact manifest bytes plus `<out>.sig` (raw 64-byte Ed25519 signature, base64). See [API.md](API.md) for the manifest format. See [SECURITY.md](SECURITY.md), [TESTING.md](TESTING.md) and [VM-COMPATIBILITY.md](VM-COMPATIBILITY.md).

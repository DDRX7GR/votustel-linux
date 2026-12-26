# Optional development and cybersecurity tools

VOTUSTEL Linux keeps development and cybersecurity tools **out of the default
image**. The default ISO is a clean GNOME desktop; the extra tools are one
explicit choice away.

> **Permission notice.** Use security tools only on systems and networks where
> you have permission. Capturing other people's traffic, scanning networks, or
> testing systems you do not own or have written authorisation to test can be
> unlawful. If you are learning, use your own lab, virtual machines, or
> deliberately vulnerable targets you control.

> **Not a moderation tool.** VOTUSTEL Linux has no content filter, keyword
> auto-ban, or moderation system. It does not scan your messages, notes, browser
> history, or documents. Nothing in this tool set is designed to flag
> discussion of anti-vilification, housing, media bias, or any other topic.

## What is included

`packages/lists/90-dev-cyber.list` (25 packages):

| Category | Packages |
| --- | --- |
| Python | `python3`, `python3-pip`, `python3-venv` |
| Version control / remote access | `git`, `openssh-client` |
| Packet analysis and network mapping | `wireshark`, `nmap`, `tcpdump` |
| Containers | `docker.io`, `docker-compose-v2` |
| Virtualisation | `virtualbox-guest-utils`, `virtualbox-guest-x11` |
| Build / debug | `build-essential`, `gdb`, `strace`, `ltrace` |
| Admin and networking utilities | `net-tools`, `dnsutils`, `whois`, `traceroute`, `mtr-tiny`, `tmux`, `jq`, `vim` |
| Firmware analysis | `binwalk` |

`virtualbox-guest-dkms` is deliberately **not** listed: it does not exist in the
Ubuntu 24.04 archive, and VirtualBox's own Guest Additions ISO is the upstream
path for kernel modules if you need them. The two `virtualbox-guest-*`
packages only help inside a VirtualBox VM; they do nothing on bare metal.

## Three ways to install it

### 1. Build the ISO with the tools included

```bash
sudo scripts/build-iso.sh --with-dev-cyber
```

This adds `packages/lists/90-dev-cyber.list` to the chroot install and installs
the `votustel-dev-cyber` metapackage in the image. It is still separate from the
default lists: `make check-packages` and the test suite verify that
`wireshark`, `nmap`, `tcpdump`, `docker.io` and `binwalk` are absent from
`00-base` through `30-live-installer`.

### 2. Install on a running VOTUSTEL system (or Ubuntu 24.04)

```bash
sudo scripts/install-dev-cyber.sh
```

The script shows the permission notice, asks for confirmation (or pass `--yes`),
runs `apt-get update`, installs the packages from the list, builds and installs
`votustel-dev-cyber_1.0.0_all.deb` so the set is recorded as a metapackage in
dpkg, then prints usage notes. It does **not** enable Docker automatically.

### 3. Install just the metapackage from the built `.deb`

```bash
scripts/build-deb.sh
sudo apt-get install -y ./iso/votustel-dev-cyber_1.0.0_all.deb
```

The metapackage's `Depends` matches the 25-package list exactly (a test checks
this). `apt-get` resolves dependencies from the Ubuntu archive.

## After installation

- **Docker** is installed but not enabled. If you want it:

  ```bash
  sudo systemctl enable --now docker
  sudo usermod -aG docker "$USER"   # log out and back in
  ```

  Docker group membership is effectively root-level access. Only add trusted
  users. The daemon listens on a local socket by default; do not expose it on a
  network without understanding the risks.
- **Wireshark**: capture usually requires root or membership of the `wireshark`
  group:

  ```bash
  sudo usermod -aG wireshark "$USER"
  ```

  Only capture on networks and interfaces you are authorised to monitor.
- **Nmap/tcpdump**: scan and capture only hosts and networks you own or have
  permission to test. Do not scan public networks or your school/work network
  without written authorisation.
- **VirtualBox guest utilities**: useful only inside a VirtualBox VM (better
  display modes, clipboard and shared folders where the host enables them).
- **Removing the set**:

  ```bash
  sudo apt-get remove --purge votustel-dev-cyber
  sudo apt-get autoremove --purge
  ```

  Removing the metapackage removes the tools it depends on; review the apt list
  before confirming.

## What this project does not do

- No keyword lists, auto-bans, content scoring, or "safety" filters.
- No telemetry or logging of what you do with the tools.
- No custom-patched security tools: they come from the Ubuntu archive as-is.
- No promise that any specific tool is appropriate for a given task. Check the
  law and your organisation's rules where you are.

## Validation status

All 25 packages were confirmed to exist in Ubuntu 24.04 LTS (noble)
main/universe/multiverse amd64 via `scripts/validate-package-lists.py` against
the archive index (see [TESTING.md](TESTING.md)). The optional ISO variant
(`--with-dev-cyber`) and `install-dev-cyber.sh` were syntax checked and package
metadata was tested, but neither was run; the default ISO in `iso/` does not
include these tools. The metapackage built successfully as a `.deb`.

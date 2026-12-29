# VOTUSTEL Linux 1.1.0 "Global Roaming"

![VOTUSTEL mark](branding/generated/logo/votustel-mark-256.png)

**VOTUSTEL Linux** is an independent, satirical Linux desktop distribution that
parodies the telecommunications industry. It is a real, usable Ubuntu 24.04 LTS
x86_64 + GNOME 46 system with original fictional telco branding, a custom dark
navy/teal/amber theme, and a small set of fictional network apps layered on top
of real Linux networking tools.

> **Not affiliated with any real telco.** VOTUSTEL Linux is a non-commercial
> parody project and is not affiliated with, endorsed by, or connected to any
> real-world telecommunications provider anywhere in the world. VOTUSTEL is a
> made-up brand. Vodafone, Optus and Telstra are real providers; VOTUSTEL is
> not connected with them.
>
> **Not affiliated with AT&T Inc.** The US Roaming joke ("AT&TT", America's
> Terrible & Trusted Telco) is a fictional parody carrier. AT&T is a real
> provider and VOTUSTEL is not affiliated with, endorsed by or connected with
> AT&T Inc. or any other real provider. All logos, icons and wallpapers here
> are original artwork created
> for this project. Nothing here replaces real Linux networking, audio, package
> management or system alerts with fake behaviour.
>
> **Note:** VOTUSTEL Linux is an independent Ubuntu-based parody project and is
> not affiliated with Vostok Linux.
>
> VOTUSTEL exists for Linux enthusiasts, developers, cybersecurity learners and
> hobbyists. The humour lives in the branding, the notifications and the
> clearly labelled simulated network apps.

## Download 1.1.0 (Global Roaming)

- **ISO:** [VOTUSTEL-Linux-1.1.0-amd64.iso](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/VOTUSTEL-Linux-1.1.0-amd64.iso)
  — about 1.56 GiB (1,670,375,424 bytes), SHA-256
  `1a0e3daa3396368f12648675e33a6724cc1a8563fa5f4e25cc9cf9f40af7b727`
- **Desktop package:** [votustel-desktop_1.1.0_all.deb](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/votustel-desktop_1.1.0_all.deb)
- **Standalone Updater package:** [votustel-updater_1.1.0_all.deb](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/votustel-updater_1.1.0_all.deb)
  (also in the [updater-v1.1.0 release](https://github.com/DDRX7GR/votustel-linux/releases/tag/updater-v1.1.0))
- **Checksums:** [SHA256SUMS](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/SHA256SUMS)
  covers the ISO and both `.deb` files.
- **Release page:** [VOTUSTEL Linux 1.1.0 (Global Roaming)](https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.1.0)

## Real vs simulated: what is what

| Part | Type | Notes |
| --- | --- | --- |
| Ubuntu 24.04 LTS base, kernel, firmware, GNOME, PipeWire, NetworkManager, BlueZ, CUPS, APT and updates | **Real** | Installed straight from the Ubuntu archive. |
| VOTUSTEL Network Status app | Real data + simulated state | Shows real interfaces, routes, Wi-Fi and NetworkManager state from `ip`, `iw`, `nmcli` and `/proc/net/wireless`. The five VOTUSTEL network states are always labelled `SIMULATED - not your real connection`. Also has the optional, off-by-default simulated US Roaming (AT&TT) toggle. |
| VOTUSTEL Support Centre app and `votustel-support` | **Simulated satire** | Fictional queues, wait times, tickets and keyword replies generated locally. No real support desk, agent or AI is involved. Includes the simulated "Call International Call Centre (Point Nemo)" easter egg. |
| US Roaming Mode: "America's Terrible & Trusted Telco" (AT&TT) | **Simulated** | Optional toggle in Network Status and `votustel-status`, off by default. Trying to connect shows a "(Simulated)" tariff dialog: **Accept Tariffs** sets the simulated carrier to `AT&TT (US Roaming)` and enables occasional dismissible "Surprise Roaming Fee" alerts; **Decline Tariffs** sets it to `VOTUSTEL (No Signal)` and starts a quoted 24-hour cooldown in `~/.config/votustel/roaming.json`. `votustel-status --reset-roaming` and the GUI reset button clear it at once. It never touches the real network, real permissions, login, screen lock or desktop. |
| Support Centre easter egg: "Call International Call Centre (Point Nemo)" | **Simulated** | A button in Support Centre and `votustel-support --call-point-nemo` open a "(Simulated)" call screen: submarine cable to Point Nemo, 47-day wait, random agent status, then "Call Dropped (Error: Whale Interference)" with a **Hang Up / Close** button. Nothing is dialled. |
| VOTUSTEL Speed Test app and `votustel-speedtest` | **Real measurement** | Real HTTPS download/upload transfer, latency, jitter and failed-probe rate against Cloudflare's public speed endpoints. Any satirical comment is labelled separately. |
| VOTUSTEL Quick Fix app and `votustel-quick-fix` | **Real details, read-only display** | Shows the real IP address, gateway, DNS servers, Wi-Fi name and signal, and whether the internet answers (direct TCP probe). **Refresh** re-reads the machine; **Restart network** asks for admin approval through `pkexec` and runs `systemctl restart NetworkManager`. Details are clearly labelled REAL and DISPLAY ONLY; works offline and uses no simulated values. |
| VOTUSTEL Updater app and `votustel-updater` | **Real updater, smart anti-bloat** | Included in the desktop package from 1.0.2 (now `votustel-desktop-kit` 1.1.0, asset file `votustel-desktop_1.1.0_all.deb`) and as a separate package in the unchanged 1.0.1 ISO/live image. Shows the installed VOTUSTEL version from the `votustel-desktop-kit` or `votustel-desktop` package, or the identity module. Routine VOTUSTEL checks are paced to at most once every 14 days; a manual **Check for updates** click always checks now. Ubuntu security updates are checked immediately on every run and shown as a warning only; the updater never installs Ubuntu packages. A soft ISO age banner appears after 180 days. It detects internal hardware and chassis with zero clicks, offers optional peripheral driver prompts (desktop unchecked by default, laptop pre-checked with **Uncheck Drivers**), and resumes queued updates after login or network reconnect without a background daemon. It tries the GitHub releases API, then the GitHub releases Atom feed, then a static manifest hosted outside GitHub, and shows which source answered. It shows release notes for a newer version, verifies the downloaded `votustel-desktop` `.deb` SHA-256 against that source, and installs only that `.deb` with `pkexec`. No background service or persistent daemon, no automatic installs, no Ubuntu upgrades or repository changes. |
| `votustel-signal` | **Real** | Reads Wi-Fi quality/signal from `iw` and `/proc/net/wireless`, Ethernet link from `ethtool`/`ip`, and modem readings from `mmcli` when ModemManager is present. Reports "unknown/unavailable" instead of inventing numbers. |
| `votustel-outage` | **Simulated** | Fictional outage board with local Markdown reports explicitly headed `(SIMULATED)`. It also includes a real-connection appendix taken from actual system state. |
| `votustel-toast` | Real desktop notification, satirical content | Uses the system's own `notify-send` at low urgency, at most once per day, with a "Fictional notice. Real system alerts are not affected." footer. It never intercepts or hides real notifications. |
| Optional dev/cyber tools | **Real tools** | Separate optional package/list: Python, Git, OpenSSH client, Wireshark, Nmap, tcpdump, Docker, VirtualBox guest utilities and admin tools. Not in the default image. |

Simulated state identifiers use `SIM-VTS-*` style references and notice strings
such as `SIMULATED - not your real connection`. Simulated content never
overwrites or hides the real network readings next to it.

## What is in the box

**Desktop and theme**

- Ubuntu 24.04 LTS (noble), amd64, GNOME 46 with GDM and PipeWire audio.
- `Votustel-Dark` desktop theme: Yaru-dark base with original VOTUSTEL
  navy/teal/amber GNOME Shell and GTK 3/GTK 4 overrides
  (`branding/themes/Votustel-Dark/`).
- Original VOTUSTEL mark, wordmark, three wallpapers, app and dock icon set,
  home/trash and folder icons, Plymouth boot splash (12-frame spinner), GRUB
  theme, Calamares welcome artwork, GDM logo and About-page lockups.
  Everything is generated from in-house SVGs in `branding/`.
- Desktop defaults: `Votustel-Dark` GTK theme, `Votustel` icon theme,
  Cantarell/DejaVu fonts, VOTUSTEL wallpapers, VOTUSTEL dock and folder icons,
  a VOTUSTEL Terminal profile, VOTUSTEL session names and a "VOTUSTEL
  Desktop" Settings panel.
- Default browser (Epiphany): opens the local offline VOTUSTEL start page
  (`/usr/share/votustel/start/`) and ships five VOTUSTEL bookmarks through
  `/etc/skel`.
- Identity: `VOTUSTEL Linux 1.1.0 "Global Roaming"` with `ID=votustel`,
  `ID_LIKE="ubuntu debian"` and `UBUNTU_CODENAME=noble`; Ubuntu repositories
  and security updates stay enabled (including `unattended-upgrades`).
- APT, `unattended-upgrades`, GNOME Software, Update Manager, Synaptic,
  Settings, Terminal, Files and Text Editor.

**Apps** (Python 3 + GTK 4 + libadwaita, in `apps/`)

| App | Launcher | What it does |
| --- | --- | --- |
| VOTUSTEL Network Status | `votustel-network-status` | Real connection details plus clearly labelled simulated states: Connected, Limited connectivity, Maintenance in progress, Unexpected outage, No signal. Has the optional "(Simulated)" US Roaming toggle (AT&TT) with the tariff dialog, 24-hour cooldown and dismissible Surprise Roaming Fee alerts. |
| VOTUSTEL Support Centre | `votustel-support-centre` | Fictional support queues, randomised wait times, seeded tickets, satirical automated replies and a fictional troubleshooting assistant. Banner reads "SATIRE ONLY". The "Call International Call Centre (Point Nemo)" button opens a "(Simulated)" call screen and dials nothing. |
| VOTUSTEL Speed Test | `votustel-speed-test` | Real download, upload, latency, jitter and probe-loss measurement, with real results visually separated from the parody commentary. |
| VOTUSTEL Quick Fix | `votustel-quick-fix` | Real IP address, gateway, DNS servers, Wi-Fi name and signal, and an internet TCP answer check. **Refresh** reads again; **Restart network** asks for admin approval through `pkexec` and restarts NetworkManager. The window labels real data and display-only details clearly and works offline. |
| VOTUSTEL Updater | `votustel-updater` | Included in the desktop package (`votustel-desktop-kit` 1.1.0, asset `votustel-desktop_1.1.0_all.deb`), with backup update sources and a visible source label. Shows the installed VOTUSTEL version, paces routine VOTUSTEL checks to once every 14 days, always checks on a manual click, checks Ubuntu security updates immediately and only warns about them, shows a dismissible 180-day ISO age banner, detects internal hardware/chassis with zero clicks, asks optional peripheral Yes/No questions, pre-checks peripherals in Laptop (Mobility Mode) with an **Uncheck Drivers** button, resumes queued updates after login or reconnect without a daemon, shows release notes, verifies the update `.deb` SHA-256 before Install, and installs only a `votustel-desktop` `.deb` through the normal PolicyKit package helper. No background service, automatic installs or Ubuntu upgrades. |

**Command-line tools** (in `bin/`, all installed into `/usr/bin`)

| Command | Purpose |
| --- | --- |
| `votustel-status [--state STATE] [--save] [--us-roaming [--accept-tariffs\|--decline-tariffs]] [--roaming-status] [--reset-roaming] [--json]` | Real connection summary followed by a labelled simulated VOTUSTEL state and simulated carrier. `--save` stores the simulated state locally. `--roaming-status` shows the simulated carrier and cooldown; `--us-roaming` shows the "(Simulated)" AT&TT tariff dialog; `--accept-tariffs` / `--decline-tariffs` choose; `--reset-roaming` clears the simulated cooldown and roaming state for testing. |
| `votustel-support [--join QUEUE] [--message TEXT] [--chat] [--troubleshoot ISSUE] [--call-point-nemo]` | Fictional support desk. Queues: `residential`, `mobile`, `outages`, `billing`, `retention`. `--call-point-nemo` opens the "(Simulated)" Call International Call Centre (Point Nemo) screen. |
| `votustel-signal [--json]` | Real signal/link readings (Wi-Fi, Ethernet, modem) with no invented numbers. |
| `votustel-outage [--report] [--state STATE] [--note TEXT] [--list]` | Simulated outage board; `--report` writes a local Markdown report under `~/.local/state/votustel/reports/`. |
| `votustel-speedtest [--server URL] [--download-bytes N] [--upload-bytes N] [--latency-samples N] [--no-commentary] [--json]` | Real speed test. Defaults: 10 MB down, 2 MB up, 6 latency probes plus one warm-up probe. |
| `votustel-toast [--login] [--dry-run] [--force]` | Low-urgency satirical notification, rotated by day; `--login` enforces one per day. |
| `votustel-about` | Identity, licences and disclaimer. |
| `votustel ...` | Same subcommands through one entry point, e.g. `votustel status`. |

Simulated states: `connected`, `limited`, `maintenance`, `outage`, `no_signal`.
Simulated US Roaming carrier states: `VOTUSTEL (No Signal)` (default/declined)
and `AT&TT (US Roaming)` (accepted). Every simulated carrier value is labelled
"(Simulated)".

## What's new in 1.1.0 "Global Roaming"

VOTUSTEL Linux 1.1.0 is a feature update for the stable line. It adds two
simulated features to the existing apps and a smart anti-bloat VOTUSTEL
Updater. It does not touch the real network, real permissions or the real
system.

### US Roaming Mode: America's Terrible & Trusted Telco (AT&TT)

- Network Status has an optional **US Roaming** toggle, off by default.
  `votustel-status` offers the same simulated mode through CLI flags.
- Trying to connect opens a clearly labelled "(Simulated)" tariff dialog:
  - Header: `US Roaming: America's Terrible & Trusted Telco (AT&TT)`
  - Body: `Signal: 1 Bar (5G E-ish) | Roaming Tariff: 400% Extra Data Tax. Accept tariffs to continue roaming?`
  - Buttons: **Accept Tariffs** and **Decline Tariffs**. In the CLI the same
    dialog is text; choose with `--accept-tariffs` or `--decline-tariffs`.
- **Accept Tariffs** switches the simulated carrier status in Network Status
  and `votustel-status` to `AT&TT (US Roaming)`. While US Roaming is on,
  harmless and dismissible "(Simulated)" **Surprise Roaming Fee** alerts appear
  occasionally at random intervals.
- **Decline Tariffs** shows `Deported from US Roaming — Returning to VOTUSTEL (No Signal) for 24 hours`,
  switches the simulated carrier to `VOTUSTEL (No Signal)` and puts the US
  Roaming option on a quoted 24-hour cooldown. The cooldown is stored in the
  local user config file `~/.config/votustel/roaming.json`.
- `votustel-status --reset-roaming` and the **Reset US Roaming (Simulated)**
  button in Network Status clear the cooldown and simulated roaming state
  immediately for testing.
- The "AT&TT" name and the US Roaming joke are parody. AT&T is a real provider
  and VOTUSTEL is not connected with it or with any other real provider.
- Safety: this feature changes only simulated carrier state inside VOTUSTEL
  apps. It never locks the screen, blocks login, changes system permissions or
  interrupts normal desktop use. It never contacts a real carrier or changes
  NetworkManager, routes or DNS.

### Support Centre easter egg: "Call International Call Centre (Point Nemo)"

- Support Centre has a **Call International Call Centre (Point Nemo)** button,
  and `votustel-support --call-point-nemo` is the same option in the CLI.
- It opens a "(Simulated)" call screen showing:
  - `Routing via submarine cable to Point Nemo (2,688 km from nearest land)...`
  - `Ping: 99,999 ms (Deep Sea Buoy Relay) | Signal: 0.0001 Bars`
  - `Estimated Wait Time: 47 days, 12 hours — Your call is very important to us.`
  - A random simulated agent status line, for example
    `Please hold while an agent swims to the router...`
  - Then `Call Dropped (Error: Whale Interference)` with a **Hang Up / Close**
    button.
- Nothing is dialled. No telephone service, network service or real call centre
  is contacted.

### Smart Anti-Bloat Updater

- **Paced VOTUSTEL checks, immediate Ubuntu security alerts.** The last check
  time is saved in `~/.config/votustel/updater.json` (`XDG_CONFIG_HOME` is
  honoured). Routine, non-critical VOTUSTEL checks run at most once every
  14 days; a manual **Check for updates** click always checks now, with no
  date delay. Ubuntu security updates are checked immediately on every run,
  with no delay, and shown in a clear warning banner when critical security
  patches are available. The updater never installs Ubuntu packages; it
  leaves installing them to Ubuntu's own updater. It only ever installs the
  VOTUSTEL `.deb`, and only after the SHA-256 check passes.
- **Soft ISO age reminder.** The updater reads the base build date from
  `/etc/votustel-release` (`BUILD_DATE`). When the base image is over 180 days
  old, a soft, dismissible banner appears. It blocks nothing.
- **Zero-click internal hardware and chassis detection.** Built-in GPU,
  chipset, internal audio, internal Ethernet and internal Wi-Fi hardware are
  detected from `lspci` and `/sys/bus`. Only drivers that match detected
  internal hardware are queued; a driver for hardware that is not present is
  never queued. Laptop or Desktop mode comes from `hostnamectl`, DMI,
  `/sys/class/dmi/id/chassis_type` codes 8, 9, 10, 14, 31 and 32, and
  `/sys/class/power_supply/BAT*`.
- **Anti-Bloat vs Mobility modes.** On Desktop PCs (**Desktop (Anti-Bloat
  Mode)**), external and network peripheral driver entries (printers, USB
  adapters, VoIP / Bluetooth) stay unchecked by default. The updater asks
  `Do you own a device from [Brand Name]?` with **Yes** / **No** buttons and
  saves the answer in `~/.config/votustel/updater.json`. On Laptops
  (**Laptop (Mobility Mode)**), those optional drivers are pre-checked by
  default, and a prominent **Uncheck Drivers** button in the toolbar clears
  all optional drivers in one click. The toolbar also has a mode switcher for
  testing; the CLI flags `--force-laptop` and `--force-desktop` do the same at
  startup. Driver entries are a checklist only: the updater never installs
  drivers or Ubuntu packages.
- **Queued update resume without a daemon.** If the updater finds an update or
  the internet drops mid-download, the details are saved in
  `~/.config/votustel/pending_update.json`. A small login autostart entry
  (`/etc/xdg/autostart/votustel-updater-resume.desktop` →
  `/usr/libexec/votustel-updater-resume`) and a NetworkManager dispatcher hook
  (`/etc/NetworkManager/dispatcher.d/90-votustel-updater-resume`) both check
  for that file and exit at once when nothing is pending. There is no
  persistent daemon and no idle RAM cost. When the network returns on the next
  boot or reconnect, `votustel-updater` opens with
  `Signal restored — resuming queued update`, verifies the `.deb` SHA-256, and
  lets the user click **Install update**. The pending file is cleared after
  the install finishes or the user clicks **Dismiss**.

### New and changed CLI flags

| Command | Option | Purpose |
| --- | --- | --- |
| `votustel-status` | `--us-roaming` | Try the simulated US Roaming toggle and show the "(Simulated)" tariff dialog. Add `--accept-tariffs` or `--decline-tariffs` to choose. |
| `votustel-status` | `--accept-tariffs` | With `--us-roaming`: accept the simulated tariffs; the carrier becomes `AT&TT (US Roaming)`. |
| `votustel-status` | `--decline-tariffs` | With `--us-roaming`: decline; the carrier becomes `VOTUSTEL (No Signal)` and US Roaming is on a 24-hour simulated cooldown. |
| `votustel-status` | `--roaming-status` | Show the current simulated carrier state, cooldown and config file path. |
| `votustel-status` | `--reset-roaming` | Clear the simulated cooldown and roaming state immediately (for testing). |
| `votustel-support` | `--call-point-nemo` | Open the simulated Call International Call Centre (Point Nemo) call screen. |
| `votustel-updater` | `--force-laptop` | Treat the computer as a laptop (Mobility Mode) for testing. |
| `votustel-updater` | `--force-desktop` | Treat the computer as a desktop (Anti-Bloat Mode) for testing. |
| `votustel-updater` | `--resume-pending` | Open the updater to resume a queued update, if `pending_update.json` exists. |

**Optional development and cybersecurity set** — separate from the default
image, see [docs/SECURITY-TOOLS.md](docs/SECURITY-TOOLS.md):

- `packages/lists/90-dev-cyber.list` and the `votustel-dev-cyber` metapackage.
- Python 3 (pip, venv), Git, OpenSSH client, Wireshark, Nmap, tcpdump,
  Docker (`docker.io` + `docker-compose-v2`), VirtualBox guest utilities,
  build-essential, gdb, strace, ltrace, net-tools, dnsutils, whois, traceroute,
  mtr-tiny, tmux, jq, vim, binwalk.
- Install it with `sudo scripts/install-dev-cyber.sh`, or build the ISO with
  `sudo scripts/build-iso.sh --with-dev-cyber`.
- **Permission notice:** use security tools only on systems and networks where
  you have permission. VOTUSTEL has no keyword auto-bans, content filter or
  moderation tooling, and is not a moderation product.

## Try it without building an ISO (Ubuntu 24.04)

You can run the apps and CLI from the source tree on Ubuntu 24.04 with GTK 4,
libadwaita and NetworkManager available:

```bash
sudo apt-get install -y python3 python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 \
    libnotify-bin network-manager

./bin/votustel --help
./bin/votustel-status
./bin/votustel-status --us-roaming              # simulated AT&TT tariff dialog
./bin/votustel-status --roaming-status          # simulated carrier + cooldown
./bin/votustel-status --reset-roaming           # clear cooldown for testing
./bin/votustel-network-status        # GTK app (includes US Roaming toggle)
./bin/votustel-support-centre        # GTK app (includes Point Nemo easter egg)
./bin/votustel-support --call-point-nemo
./bin/votustel-signal
./bin/votustel-outage --report
./bin/votustel-speed-test            # GTK app; uses real Cloudflare endpoints
./bin/votustel-quick-fix             # GTK app; real network details + restart
```

On Ubuntu 24.04 you can also build the preview `.deb` packages and install
them on a throwaway or normal Ubuntu system. The desktop package installs the
apps, CLI, icons, wallpaper, shell theme and VOTUSTEL Updater only; it does
**not** replace Ubuntu identity files, GDM, GRUB or Plymouth.

From 1.0.2 the Updater is inside the desktop package. In 1.1.0 the asset file
is named [votustel-desktop_1.1.0_all.deb](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/votustel-desktop_1.1.0_all.deb),
but the dpkg package is
`votustel-desktop-kit` 1.1.0. Updater 1.0.1 runs `apt-get` with `--no-upgrade`,
which silently skips a package with the same name as an installed package;
the `votustel-desktop-kit` package name (introduced in 1.0.2) lets the update
install in one step. The
package has `Breaks: votustel-desktop (<= 1.0.2), votustel-updater (<= 1.0.2)`,
`Replaces: votustel-desktop (<= 1.0.2), votustel-updater (<= 1.0.2)` and
`Provides: votustel-desktop (= 1.1.0), votustel-updater (= 1.1.0)`. A VOTUSTEL
Linux 1.0.1 or 1.0.2 system that installs `votustel-desktop_1.1.0_all.deb` has
apt remove the old desktop and updater packages and upgrade the
`votustel-desktop-kit` package in the same step. The Updater installs future updates with
`pkexec apt-get install -y --no-install-recommends <local .deb>` and never uses
`--no-upgrade` (which would skip the installed VOTUSTEL package) or
`--no-remove` (which would block the transition from a 1.0.1 system with
standalone Updater 1.0.2 installed). Only the local VOTUSTEL `.deb` is passed;
apt removes only the old VOTUSTEL packages named by Breaks/Replaces.

The published 1.0.1 ISO and its assets are unchanged. VOTUSTEL Linux 1.0.2 was
a package-only patch delivered as `votustel-desktop_1.0.2_all.deb` through the
`v1.0.2` GitHub release; no 1.0.2 ISO was built. VOTUSTEL Linux 1.1.0
"Global Roaming" is the current feature release: see
[Download 1.1.0 (Global Roaming)](#download-110-global-roaming) for the ISO,
`votustel-desktop_1.1.0_all.deb`, `votustel-updater_1.1.0_all.deb` and
`SHA256SUMS`, or open the
[v1.1.0 release page](https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.1.0).

```bash
scripts/build-deb.sh
sudo apt-get install -y ./iso/votustel-desktop_1.1.0_all.deb
# Standalone Updater package (normally only needed for older systems):
scripts/build-deb.sh --no-render --updater-only
sudo apt-get install -y ./iso/votustel-updater_1.1.0_all.deb
```

## Build the ISO

Full details, tool versions and troubleshooting are in
[BUILDING.md](BUILDING.md). Short version on an Ubuntu 24.04+ host with network
access:

```bash
# 1. Optional but needed after changing SVGs: render PNG assets (Node 18+)
npm install --no-audit --no-fund

# 2. No root required: render (if needed), assemble overlay, syntax check
scripts/build-iso.sh --prepare

# 3. Full build: needs root, ~12 GiB free, and the host tools
sudo apt-get install -y debootstrap squashfs-tools xorriso dosfstools mtools \
    rsync dpkg-dev ubuntu-keyring libglib2.0-bin libglib2.0-dev-bin
sudo scripts/build-iso.sh                     # default image
sudo scripts/build-iso.sh --with-dev-cyber    # optional dev/cyber tools
```

Outputs:

- `iso/VOTUSTEL-Linux-1.1.0-amd64.iso` — hybrid BIOS + UEFI live/installer ISO
  (the 1.1.0 release image; the published 1.0.1 ISO and its assets are unchanged)
- `iso/VOTUSTEL-Linux-1.1.0-amd64.iso.sha256`
- `iso/VOTUSTEL-Linux-1.1.0-amd64.manifest` — installed package manifest
- `iso/votustel-desktop_1.1.0_all.deb` and `iso/votustel-dev-cyber_1.1.0_all.deb`
  (packages from `scripts/build-deb.sh`; the desktop package includes the
  Updater and is the only VOTUSTEL package installed inside a new ISO image)
- `iso/votustel-updater_1.1.0_all.deb` — standalone VOTUSTEL Updater package
  (built by `scripts/build-deb.sh --updater-only` or the default `.deb` build)

The ISO boots to a GRUB menu with:

1. **Try VOTUSTEL Linux 1.1.0 "Global Roaming"** — live session, then install with Calamares
2. **Try VOTUSTEL Linux (safe graphics)** — adds `nomodeset`
3. **Try VOTUSTEL Linux (persistent live)** — keeps changes on a partition
   labelled `casper-rw` on the boot medium
4. On UEFI: **Boot from next volume** and **UEFI Firmware Settings**

Boot uses Ubuntu's signed shim + GRUB EFI binaries on an appended FAT ESP, and
GRUB's BIOS El Torito image for legacy boot. The live user is `votustel`,
created by `casper` from `/etc/casper.conf`; GDM logs the live session in
automatically. The installer launcher (`Install VOTUSTEL Linux`) runs
`/usr/libexec/votustel-installer` through `pkexec`; the wrapper resolves the
calling user's display environment (the desktop `Exec` line uses no shell
variables) and starts Calamares. The launcher is hidden on installed systems
after Calamares removes itself from the target.

### Build and test status

VOTUSTEL Linux 1.1.0 "Global Roaming" adds the simulated US Roaming mode
(AT&TT), the Support Centre Point Nemo easter egg and the smart anti-bloat
VOTUSTEL Updater. The release carries `VOTUSTEL-Linux-1.1.0-amd64.iso`,
`votustel-desktop_1.1.0_all.deb` and `votustel-updater_1.1.0_all.deb`
([download links](#download-110-global-roaming)). Exact sizes, SHA-256
checksums and test results are in [iso/README.md](iso/README.md) and
[docs/TESTING.md](docs/TESTING.md). The Python test suite passes 191 tests
with `appstreamcli` 1.0.2 installed, and `appstreamcli validate --no-net
--no-color --strict` passes on all five metainfo files. The 1.1.0 ISO built in
an Ubuntu 24.04 LTS KVM build VM and passed a QEMU/KVM boot check (BIOS and
UEFI live desktop, Updater window opened showing 1.1.0). The US Roaming and
Point Nemo GUI interactions, the installer flow, real hardware detection, the
NetworkManager dispatcher hook and the login autostart entry still need a
manual desktop check; see [docs/TESTING.md](docs/TESTING.md).

The published VOTUSTEL Linux 1.0.2 patch release is
`votustel-desktop_1.0.2_all.deb` through the `v1.0.2` GitHub release. No 1.0.2
ISO was built. The published 1.0.1 ISO and its assets are unchanged:

- `iso/VOTUSTEL-Linux-1.0.1-amd64.iso` — VM-tested live/installer ISO with the
  installer shortcut fix, separate VOTUSTEL Updater 1.0.1 package and Quick Fix
- `iso/VOTUSTEL-Linux-1.0.1-amd64.iso.sha256` — `sha256sum -c` passes
- `iso/VOTUSTEL-Linux-1.0.1-amd64.manifest` — installed package manifest
  (includes `votustel-desktop 1.0.1` and `votustel-updater 1.0.1`)

The exact 1.0.1 ISO size, SHA-256 and VM test results are recorded in
[iso/README.md](iso/README.md) and [docs/TESTING.md](docs/TESTING.md). The
1.0.2 package test and VM update test are also recorded in docs/TESTING.md.

See [iso/README.md](iso/README.md) and [docs/TESTING.md](docs/TESTING.md)
for build details and the full test report.

Verified in QEMU/KVM:

- 1.1.0 ISO: clean build inside an Ubuntu 24.04 KVM build VM, BIOS boot to the
  VOTUSTEL GRUB theme and GNOME live desktop, live hostname
  `votustel-global-roaming`, `votustel-desktop-kit 1.1.0`, Updater window
  opened showing installed 1.1.0 and **You are up to date**, and UEFI boot
  with OVMF (Secure Boot disabled) to the VOTUSTEL GRUB theme and GNOME live
  desktop.
- 1.0.1 ISO (verified on the 1.0.1 release, not re-run on 1.1.0): clean build
  including `debootstrap`, apt, chroot setup, `mksquashfs`, signed shim/GRUB
  ESP and `xorriso`; BIOS boot with the VOTUSTEL GRUB theme and menu; GNOME
  live desktop with autologin, VOTUSTEL theme, wallpapers, icons and VOTUSTEL
  apps; live network, DNS and HTTPS; the desktop installer shortcut opens
  Calamares on a click; the bundled VOTUSTEL Updater opens and reports **You
  are up to date**; Quick Fix shows real network details and restarts
  networking; Calamares erase-disk install to a virtual disk, reboot from the
  installed disk, branded GDM login screen, password login, GNOME desktop,
  Calamares removed, and working installed network, Ubuntu repository update
  and cleanup behaviour; UEFI boot with OVMF (Secure Boot disabled) on the
  same boot chain and source: GRUB menu then the GNOME desktop.

Not verified: Secure Boot enforcement (the ISO carries Ubuntu's signed shim
and GRUB; the OVMF Secure Boot test setup was inconclusive), graphical
Plymouth boot splash (theme files and initramfs packaging were checked, the
splash was not visually captured), real hardware Wi-Fi/Bluetooth/audio/suspend/
USB writing, persistent live (`casper-rw`), VirtualBox, and the optional
`--with-dev-cyber` ISO. On the 1.1.0 ISO the Calamares install-to-disk flow,
the US Roaming card/tariff/fee dialogs, the Point Nemo call window and the
real login autostart / NetworkManager dispatcher resume flow were not
exercised. See [docs/TESTING.md](docs/TESTING.md) for the full report, fixes
found during testing and the exact untested list.

The Python test suite covers the core tools, CLI, assets/configs, updater and
Quick Fix. If you rebuild on your own host, the
first GUI boot is slower while GNOME initialises; if the live desktop shows
only a cursor or a black screen, choose **safe graphics** in GRUB and, on
VirtualBox, check 3D acceleration is off.

## Run it in a VM

### QEMU/KVM (BIOS boot, simplest)

```bash
sudo apt-get install -y qemu-system-x86 ovmf
qemu-system-x86_64 -enable-kvm -m 4096 -smp 2 -boot d \
    -cdrom iso/VOTUSTEL-Linux-1.1.0-amd64.iso
```

For UEFI boot (firmware paths vary by distro):

```bash
cp /usr/share/OVMF/OVMF_VARS_4M.fd /tmp/votustel-OVMF_VARS.fd
qemu-system-x86_64 -enable-kvm -m 4096 -smp 2 -machine q35 \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive if=pflash,format=raw,file=/tmp/votustel-OVMF_VARS.fd \
    -boot d -cdrom iso/VOTUSTEL-Linux-1.1.0-amd64.iso
```

Use `-smp 4 -m 6144` for a smoother GNOME live session, and attach a blank disk
with `-drive file=votustel-disk.qcow2,if=virtio,format=qcow2` if you want to
test the Calamares install (create it first with `qemu-img create -f qcow2
votustel-disk.qcow2 25G`). Add `-device qemu-xhci -device usb-tablet` for
better mouse input under GTK, or `-vga virtio` / `-display gtk,gl=on` for
accelerated graphics.

### VirtualBox

1. **New** → Type `Linux`, Version `Ubuntu (64-bit)`, 4096 MB RAM, 2–4 CPUs.
2. Create a 25 GB VDI disk (dynamically allocated is fine).
3. Settings → Storage: attach `iso/VOTUSTEL-Linux-1.1.0-amd64.iso` to the
   optical drive. Settings → System → Motherboard: 128 MB video memory; tick
   **Enable EFI** only if you want to test the UEFI path.
4. Settings → Display: VMSVGA, 128 MB; enable 3D acceleration if your host
   supports it. Settings → Audio: enable audio.
5. Start the VM and pick a GRUB entry. The live session logs in automatically.
6. To install, launch **Install VOTUSTEL Linux** from the desktop or dock and
   follow Calamares (language, keyboard, disk, user, summary). Remove the ISO
   from the virtual optical drive, then reboot.
7. The optional **VirtualBox guest utilities** (`virtualbox-guest-utils`,
   `virtualbox-guest-x11`, enabled with `--with-dev-cyber`) help with display
   resizing and clipboard sharing inside VirtualBox. They are not part of the
   default image.

The first GUI boot is slower while GNOME initialises; if the live desktop shows
only a cursor or a black screen, choose **safe graphics** in GRUB and, on
VirtualBox, check 3D acceleration is off.

### Writing to a USB stick (not tested here)

Only do this on a spare USB stick; everything on it will be erased. Identify
the device carefully with `lsblk`, then use Rufus, balenaEtcher, or:

```bash
sudo dd if=iso/VOTUSTEL-Linux-1.1.0-amd64.iso of=/dev/sdX bs=4M status=progress oflag=sync
```

Replace `/dev/sdX` with the whole USB device (not a partition such as
`/dev/sdX1`). A GPT + appended ESP hybrid image may show both a CD-ROM-style
entry and an EFI entry on some firmware; boot the EFI entry on UEFI systems.
Booting real hardware, Secure Boot firmware, Wi-Fi, Bluetooth, suspend/resume
and power management were **not** tested in the build environment. VM boot tests
used QEMU/KVM only.

## Project layout

```
apps/        Python core (votustel_core/), shared GTK helper, four GTK 4 apps, CSS
bin/         CLI launcher + symlinks, GUI launchers
updater/     VOTUSTEL Updater companion app source, icon, desktop entry and docs
branding/    Original SVG logo/icon/wallpaper/GRUB/Plymouth/Calamares sources,
             generated PNGs, the Votustel-Dark desktop theme, and the
             VOTUSTEL lockup pixmaps for GNOME About
config/      Desktop entries, live-system /etc overlay, Calamares configs,
             ISO GRUB config, local VOTUSTEL start page (config/start/)
packages/    Package lists (00-base .. 90-dev-cyber) and .deb control metadata
scripts/     Asset generators, overlay assembler, ISO builder, .deb builder,
             chroot setup, dev/cyber installer, package-list validator
iso/         Build output directory (ISO/deb files land here) + iso/README.md
tests/       pytest suite for core logic, CLI, assets, configs and build scripts
docs/        Architecture, testing report, upstream licences, security tools
```

## Documentation

- [BUILDING.md](BUILDING.md) — build prerequisites, stages, reproducibility, limits
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — boot chain, overlay, app/core design
- [docs/TESTING.md](docs/TESTING.md) — what was tested, results, what remains untested
- [docs/BRANDING-AUDIT.md](docs/BRANDING-AUDIT.md) — full branding audit, persistence and retained Ubuntu references
- [docs/SECURITY-TOOLS.md](docs/SECURITY-TOOLS.md) — optional dev/cyber set and permission notice
- [docs/UPSTREAM-LICENCES.md](docs/UPSTREAM-LICENCES.md) — Ubuntu, GNOME and Yaru notes
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) — third-party components and services
- [updater/README.md](updater/README.md) — VOTUSTEL Updater app, release asset rules and mock API test hook
- [iso/README.md](iso/README.md) — build outputs and checksum files

## Contributing

VOTUSTEL Linux is community-supported and welcomes contributions. Report bugs
and request features through
[GitHub Issues](https://github.com/DDRX7GR/votustel-linux/issues), and open a
Pull Request against `main` when you have a fix or improvement. Read
[CONTRIBUTING.md](CONTRIBUTING.md) for the workflow, the technical rules and
the PR checklist. DDRX7GR, the Lead Maintainer, reviews and approves every
Pull Request before it goes into `main`.

Please follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) in all project spaces.

## Licence

- Original code and documentation: MIT — [LICENSE](LICENSE).
- Original VOTUSTEL artwork (logos, icons, wallpapers, Plymouth/GRUB/Calamares
  art and their PNG renders): CC BY-SA 4.0 — [LICENSE-ARTWORK](LICENSE-ARTWORK).
- `Votustel-Dark` GNOME Shell and GTK theme: derived from Yaru,
  GPL-3.0-or-later (see `branding/themes/Votustel-Dark/NOTICE.md`).
- Ubuntu, GNOME and other installed packages keep their upstream licences; see
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and
  [docs/UPSTREAM-LICENCES.md](docs/UPSTREAM-LICENCES.md).

VOTUSTEL is a fictional brand created for satire. Any resemblance to a real
telecommunications provider's services is part of the joke, not an affiliation.

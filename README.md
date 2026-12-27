# VOTUSTEL Linux

**VOTUSTEL Linux 1.0.2 "kit"** is an Ubuntu 24.04 LTS desktop, restyled as an
Australian telco parody. It is a free, non-commercial fan project, made as a
hobby.

It is not a phone company. It gives you no phone service, no account and no
bill.

> Not affiliated with, endorsed by or connected to Vodafone, Optus or Telstra.

## Download

The VOTUSTEL Linux 1.0.2 "kit" patch release is
[v1.0.2](../../releases/tag/v1.0.2):

- `votustel-desktop_1.0.2_all.deb` — patch package for existing 1.0.1 systems
  (apps plus VOTUSTEL Updater 1.0.2 with backup update sources). Its dpkg
  package name is `votustel-desktop-kit`. SHA-256
  `d6ea43a8ab5e2376e592633ef951965c0cead66e369f9a36680867496f53c287`.
- The standalone manual updater is on
  [updater-v1.0.2](../../releases/tag/updater-v1.0.2):
  `votustel-updater_1.0.2_all.deb`, SHA-256
  `2793c8125efb117a3fb215e27970065f29e73418594110920dcf9cdd5d5b7835`.

On VOTUSTEL Linux 1.0.1, open VOTUSTEL Updater, click **Check for updates**,
then **Download and install update**. No manual updater install is needed.
The unchanged 1.0.1 ISO and packages remain on the
[v1.0.1 release](../../releases/tag/v1.0.1); no 1.0.2 ISO was built. Check the
SHA-256 in the release notes before installing, and install only the VOTUSTEL
package, never an Ubuntu package.

Installed 1.0.0? Install the updater from the
[updater-v1.0.0 release](../../releases/tag/updater-v1.0.0), then use its
update check.

## What is inside

- Ubuntu 24.04 LTS with GNOME, the Votustel-Dark theme, the Votustel icon
  theme, and VOTUSTEL wallpapers and icons.
- Five VOTUSTEL apps: Network Status, Support Centre, Speed Test, Quick Fix
  and Updater. Quick Fix shows real network details and can restart
  NetworkManager. Updater is manual, has no background service, verifies the
  update `.deb` SHA-256, and tries the GitHub API, the GitHub releases feed
  and a static manifest.
- Terminal tools: `votustel-status`, `votustel-support`, `votustel-signal`,
  `votustel-outage`, `votustel-quick-fix`, `votustel-about` and `votustel`.

## What is simulated

Network status, outages and support messages are simulated and labelled as
simulated; there is no real telco service. Speed Test, Quick Fix and the
Updater are real tools. There is no phone service, no account, no fee, no ads
and no data collection.

## App metadata

All VOTUSTEL apps ship valid AppStream metainfo under `/usr/share/metainfo`
(Utility category, OARS 1.1 content rating, MIT licence) and
machine-readable `copyright` files under `/usr/share/doc`.

## Mobile Companion (development)

The `mobile/` folder contains **VOTUSTEL Mobile Companion**, a native Android
app for VOTUSTEL Linux desktop installs, and `apps/votustel_companion/`
contains its local desktop service. It supports local Bluetooth and Wi-Fi/LAN
connections, authenticated pairing, system readings, allow-listed desktop
settings, desktop messages and signed updates. It has no cloud relay, internet
discovery or remote desktop. Update checking and installation are enabled from
the signed GitHub pre-release feed (`companion-update-1.0.0`): both sides pin an
Ed25519 update key, verify the manifest signature and SHA-256, refuse
downgrades, and hand the verified package to the desktop administrator prompt or
Android's own installer prompt. The stable v1.0.x releases and the stable
Updater feed are unchanged. See `mobile/README.md` and `docs/companion/` for
build, API, signing key, security, testing and VM notes. These files are not part
of the released v1.0.2 assets.

> SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra

## Licence

- Code: MIT (see `LICENSE`)
- Artwork and wallpapers: CC BY-SA 4.0 (see `LICENSE-ARTWORK`)
- Ubuntu packages keep their own licences (see `THIRD_PARTY_NOTICES.md`)

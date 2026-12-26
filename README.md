# VOTUSTEL Linux

**VOTUSTEL Linux 1.0.1 "kit"** is an Ubuntu 24.04 LTS desktop, restyled as an
Australian telco parody. It is a free, non-commercial fan project, made as a
hobby.

It is not a phone company. It gives you no phone service, no account and no
bill.

> Not affiliated with, endorsed by or connected to Vodafone, Optus or Telstra.

## Download

Get the ISO and packages from the [v1.0.1 release](../../releases/tag/v1.0.1):

- `VOTUSTEL-Linux-1.0.1-amd64.iso` (about 1.6 GB)
- `votustel-desktop_1.0.1_all.deb` — preview package for Ubuntu 24.04 (apps,
  theme, artwork; no system identity changes)
- `votustel-updater_1.0.1_all.deb` — manual updater app (also included in the
  ISO live session and installed system)
- Check the SHA-256 in the release notes before you use any file.

Installed 1.0? Install the updater from the
[updater-v1.0.0 release](../../releases/tag/updater-v1.0.0), then it offers
you 1.0.1.

## Try it

1. Write the ISO to a USB stick (8 GB or larger).
2. Boot the computer from the stick.
3. The boot menu starts the live desktop. Try it from there, or start the
   installer from the desktop icon or the dock.

## What is inside

- Ubuntu 24.04 LTS with GNOME, the Votustel-Dark theme, the Votustel icon
  theme, and VOTUSTEL wallpapers and icons.
- Five VOTUSTEL apps: Network Status, Support Centre, Speed Test, Quick Fix
  and Updater. Quick Fix shows real network details and can restart
  NetworkManager. Updater is manual and has no background service.
- Terminal tools: `votustel-status`, `votustel-support`, `votustel-signal`,
  `votustel-outage`, `votustel-quick-fix`, `votustel-about` and `votustel`.
- The installer shortcut opens Calamares. The installer entry is hidden after
  installation.

## What is simulated

The telco side is the joke. Network status, outages and support messages are
pretend, and every simulated screen says `SIMULATED - not your real connection`.

The speed test, Quick Fix network display and NetworkManager restart are real.
The updater checks GitHub releases when you press the button.

There is no phone service, no account, no fee, no ads and no data collection.

## App metadata

All VOTUSTEL apps ship valid AppStream metainfo under `/usr/share/metainfo`
(Utility category, OARS 1.1 content rating, MIT licence) and
machine-readable `copyright` files under `/usr/share/doc`.

## Licence

- Code: MIT (see `LICENSE`)
- Artwork and wallpapers: CC BY-SA 4.0 (see `LICENSE-ARTWORK`)
- Ubuntu packages keep their own licences (see `THIRD_PARTY_NOTICES.md`)

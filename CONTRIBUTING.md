# Contributing to VOTUSTEL Linux

Thank you for your interest in VOTUSTEL Linux. VOTUSTEL Linux is a
community-supported project led by DDRX7GR, the Lead Maintainer (BDFL).
DDRX7GR reviews and approves every Pull Request before it goes into `main`.

Bug reports, feature ideas, documentation fixes and code changes are welcome.
Please follow the [Code of Conduct](CODE_OF_CONDUCT.md) in all project spaces.

## Ways to contribute

- **Report a bug.** Open a [GitHub Issue](https://github.com/DDRX7GR/votustel-linux/issues)
  with the bug report template. Include your VM or hardware specs, the ISO or
  package version, and the steps to reproduce the problem.
- **Request a feature.** Use the feature request template for new satirical
  telco features or OS improvements.
- **Open a Pull Request.** Fix a bug, improve the docs, refine an app or update
  the build tooling. Keep the change focused and explain what it does and why.
- **Test the ISO.** Boot it in QEMU/KVM or VirtualBox and report what works and
  what does not, as described in [README.md](README.md#run-it-in-a-vm).

## Contribution workflow

1. Fork the repository on GitHub.
2. Create a feature branch from `main`, for example
   `git checkout -b fix/updater-banner`.
3. Make your change and test it locally or in a VM (see "Testing" below).
4. Commit your change with a clear message.
5. Open a Pull Request that targets `main`. Describe what you changed and how
   you tested it.

DDRX7GR reviews every Pull Request and may ask for changes before it is
approved and merged into `main`.

## Testing

Run the Python test suite and the no-root build check before you open a Pull
Request:

```bash
python3 -m pytest -q tests
scripts/build-iso.sh --prepare --no-render
```

For changes to the desktop apps, theme, boot files or live image, test in a VM.
The [README.md](README.md#run-it-in-a-vm) has QEMU/KVM and VirtualBox steps.
State clearly in your Pull Request what you tested, in which VM or on which
hardware, and what you could not test.

## Strict technical rules

These rules apply to every contribution.

### 1. Use LF line endings

All shell scripts and config files must use LF (`\n`) line endings, never
Windows CRLF (`\r\n`). Check your changed files before you commit, for example:

```bash
git ls-files --eol scripts/ config/ packages/
```

### 2. Keep simulated telco features simulated

Simulated telco outages, roaming alerts and carrier profiles must remain purely
UI/visual simulations. They must never break real network connectivity or
system stability. Simulated features must not:

- change NetworkManager state, routes, DNS, firewall rules or other real
  network settings;
- block login, lock the screen, change system permissions or interrupt normal
  desktop use;
- hide or overwrite the real network readings next to the simulated content;
- contact a real carrier, support desk or other real service.

Every simulated screen, alert and report must stay clearly labelled as
simulated.

### 3. Keep the satire and disclaimers intact

Every Pull Request that touches UI or branding must keep the non-commercial
satire/parody disclaimers. The project is not affiliated with Vodafone, Optus,
Telstra or AT&T Inc. The AT&TT name ("America's Terrible & Trusted Telco") is a
fictional parody carrier.

- Do not copy exact corporate logos or other real provider artwork. Use the
  original VOTUSTEL artwork in `branding/` or create new original artwork.
- Keep the existing Vostok Linux note: "VOTUSTEL Linux is an independent
  Ubuntu-based parody project and is not affiliated with Vostok Linux".
- Keep the non-affiliation notes in the README, the apps and the installed
  system (see `apps/votustel_core/identity.py`).

## Pull Request author checklist

Copy this checklist into your Pull Request description and tick each item:

- [ ] I tested my change in a VM (QEMU/KVM or VirtualBox), or checked a
  docs-only change locally, and described what I tested.
- [ ] I verified LF (`\n`) line endings on all changed shell scripts and config
  files.
- [ ] I kept the parody disclaimers, the Vostok Linux note and the original
  branding rules intact.

## Licence

Code and documentation contributions are accepted under the MIT licence
([LICENSE](LICENSE)). Original artwork contributions are accepted under
CC BY-SA 4.0 ([LICENSE-ARTWORK](LICENSE-ARTWORK)).

## Questions

Open an issue on [GitHub Issues](https://github.com/DDRX7GR/votustel-linux/issues)
or read [BUILDING.md](BUILDING.md) and the other docs listed in
[README.md](README.md#documentation).

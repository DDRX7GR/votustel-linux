# Testing report and manual test plan

## Automated tests run in this build

### Desktop service

Command (repository root, Python 3.12 with `pytest` and `cryptography`):

```bash
python3 -m pytest -q tests/test_updates.py tests/test_companion.py
```

Result: **36 passed** (15 update tests + 21 companion tests).

Coverage:

- private file permissions and stable generated desktop identity
- deterministic six-digit pairing code; code changes with the transcript
- pairing window, TLS certificate binding, peer key validation
- complete Wi-Fi pairing, desktop approval, token issue, login, authenticated system info and revocation
- bad pairing proof and mismatched transcript rejected before desktop approval
- duplicate pairing refused, desktop rejection leaves no record
- login bound to device and transport, bad proof burns the nonce, challenge replay refused
- token expiry and unknown device
- system info real readings and honestly `unknown` quality without measurements
- settings allow-list, confirmation flag, invalid values, read-back verification, failed write reported as not applied
- sensitive settings pending until desktop approval; desktop rejection reported accurately
- update status with the pinned key; valid signed update found from a fake feed; valid update verification
- bad Ed25519 signature, tampered manifest bytes, wrong key, bad package, non-HTTPS URL, missing manifest
- wrong deb hash, wrong deb size, download/read failure, unreachable feed, invalid feed
- downgrade blocked and same version blocked
- minimum version enforced; wrong deb package name, version or unsafe member path rejected; missing `votustel-companiond` rejected
- installer failure reported plainly; no install attempted after a failed verification
- Android manifest verification and the pinned public key matches `update-signing-key.pub`
- message events and long-poll wake-up; phone cannot send desktop popups
- paired-device list and self-unpair
- real TLS 1.3 HTTPS listener on loopback with verified peer certificate fingerprint and authenticated API
- refusal to bind a public IP address
- Bluetooth framing over a local socket pair: encrypted hello, key agreement, pairing code parity with the desktop transcript, login, authenticated request, Wi-Fi-only refusal and tamper rejection
- local admin socket permissions, pairing window and message controls
- exact public disclaimer

These tests use a fake GNOME settings backend. They do not run `gsettings` against a real GNOME session.

### Android JVM tests

Command (from `mobile/`):

```bash
./gradlew testDebugUnitTest
```

Result: **8 passed** (`CompanionCryptoTest` 4, `UpdateVerifierTest` 4).

Coverage:

- canonical JSON key sorting and ASCII escaping, matching the desktop
- pairing-code parity with a fixed Python-generated transcript and expected code `810797`
- HKDF-SHA256 matches RFC 5869 test case 1
- both sides of a P-256 ECDH exchange derive the same 32-byte Bluetooth key and binding
- Ed25519 verification in pure Kotlin: RFC 8032 test vector, a real manifest signed with the project update key, tampered bytes and a malformed signature

### Existing repository tests

The original suite was run before and after the new work.

- Baseline before changes: 123 passed, 1 failed: `tests/test_metainfo.py::test_appstreamcli_validate_passes_for_every_metainfo_file` because `appstreamcli` is not installed on this machine.
- After changes, the same single environment-related failure remains; all other existing tests pass. New companion tests are additive.
- Total after changes: **159 passed, 1 failed** (the pre-existing missing `appstreamcli` check). The failure is unrelated to this project and was not hidden or weakened.

### APK, lint and emulator checks

- **Combined clean build (1.0.1):** `./gradlew --no-daemon clean assembleDebug assembleRelease --offline` passed in about 2 minutes 49 seconds with 0 OutOfMemory errors. Gradle heap is capped at 2048 MB, Kotlin daemon at 768 MB, one worker, no parallel project execution.
- **Release lint:** `lintVitalRelease` ran inside the combined build. `./gradlew --no-daemon lintRelease` also passed with **0 errors and 6 warnings**, all `GradleDependency` notices about newer AndroidX versions. Reports are copied to `mobile/dist/lint-report/`. The first lint run found one real error, `CoarseFineLocation`: Android 10-11 Bluetooth scanning requested fine location without coarse location. Both are now requested together and declared with `maxSdkVersion="30"`.
- **Signatures:** `apksigner verify` reports `Verifies` for both APKs with APK Signature Scheme v2. Release certificate subject is `CN=VOTUSTEL Companion NON-PRODUCTION`.
- **`aapt dump badging`:** release package `org.votustel.companion`, versionName `1.0.1`, versionCode `2`, minSdk 29, targetSdk 35, launchable activity `org.votustel.companion.MainActivity`. Debug package `org.votustel.companion.debug`. The release certificate stayed `CN=VOTUSTEL Companion NON-PRODUCTION` with SHA-256 `b71a0cbdca6c3c61b0088dd984ee8b3077f2e7bd49e8eab55d3932baf22056e3`.
- **Emulator:** the Android Emulator 37.3.10 ran with KVM on an API 35 x86_64 AOSP image, headless with software graphics. The debug APK installed with `adb install -r` (Success). `am start -W` reported `Status: ok`, cold launch 2.1 seconds. `dumpsys activity activities` showed the MainActivity as the top resumed activity. The process stayed alive and logcat showed no fatal exception. The screenshot showed the Dashboard with the VOTUSTEL navy/green theme, **Disconnected**, and the Discover computers button.
- APK sizes and SHA-256 hashes are in `mobile/README.md` and `mobile/dist/SHA256SUMS`.

### Signed update end-to-end checks

Feed and release: `https://github.com/DDRX7GR/votustel-linux/releases/tag/companion-update-1.0.0` (pre-release, id 499080025). Assets: `votustel-companion_1.0.1_all.deb` (58,142 bytes, SHA-256 `7352661f11c4dc5c9de5109ce50511f6eca1d402ad049d3f9c97a3fa48188353`), `votustel-update-desktop.json` (511 bytes, SHA-256 `b97b6f0c854982151b65ec8f7278f106bfce35d13586784bafd5d72ffc8475ac`) and `.sig` (SHA-256 `0db267ef6b7ac5458e641c9bb297b26deb644f5dd4314823d54b476e75cbb27b`), `votustel-update-android.json` (575 bytes, SHA-256 `e62e0438a3c4b196de1df85316677833dc0595e27b1e65053a75f1c3eedb9219`) and `.sig` (SHA-256 `97e3626b76dfc512cbb4d5e771e32da58d2b502ed7d6f910a68d20537d9ebaad`), both 1.0.1 APKs and `SHA256SUMS`.

- **Linux VM (desktop service, real network):** the corrected service was staged at version 1.0.0 with no dpkg package. `update-status` reported ready with installed 1.0.0. `update-check` against the live GitHub feed returned `available` 1.0.1 (58,142 bytes, SHA-256 `7352661f...`, release notes URL). `update-install` downloaded the `.deb` from the release, passed signature, size, SHA-256 and dpkg content checks, and refused only with `installer_unavailable`: "The administrator prompt (pkexec) or apt-get is not available. The update was verified but not installed." The minimal VM has no `pkexec`. The release `.deb` was then downloaded from GitHub, `sha256sum -c` passed, `apt-get install -y --no-install-recommends` installed 1.0.1, the user service restarted active (`status`: running), and `update-check` returned `downgrade_blocked` for the same version 1.0.1. Logs: workspace `vm/vm-update-check2.txt`.
- **Android emulator (API 35, real GitHub feed):** the published 1.0.0 APK predates the update screen, so a local test APK built from the new code with versionCode 1 / versionName 1.0.0 and signed with the same non-production release key was installed. Update management reported "Installed app 1.0.0 (version code 1)", found "Signed update 1.0.1 is available", downloaded and verified the 40.1 MB APK (SHA-256 `15e5874c0db3a08f...`), then handed it to Android's installer prompt "Do you want to update this app?" with CANCEL / UPDATE. UPDATE reinstalled the app; `dumpsys package` reported versionName 1.0.1, versionCode 2. A second check reported "The offered app update 1.0.1 is not newer than the installed version 1.0.1. Nothing was downloaded." Screenshots: workspace `screenshots/update-e2e/01..07`.
- **Not exercised end to end:** the real `pkexec` desktop administrator prompt (pkexec absent in the VM), the phone-to-desktop encrypted transport during an update check (the Android app checks the feed directly), and any physical phone.

## Not tested

These items are **untested** and must not be described as working:

- Installation or launch on any physical Android phone.
- Compose screens other than the emulator Dashboard launch view, navigation, dialogs, accessibility, rotation and small-screen behaviour on a real phone.
- Android Keystore key generation and signing on a phone. Only the JVM cryptographic helpers were unit tested. The emulator launch did not pair with a desktop.
- Android Bluetooth discovery, OS Bluetooth bonding, `BluetoothSocket`/RFCOMM, BlueZ `Profile1` registration and adapter alias/discoverability.
- mDNS discovery on a real LAN, Wi-Fi certificate pinning against Android's TLS stack, IPv4 manual connection, and Wi-Fi RSSI/link-speed readings.
- Android foreground service start, Android 13 notification permission flow, Android 14 foreground service type checks, Doze, task removal and background reconnection.
- A physical phone's installer prompt or lock-screen confirmation for the verified APK; only the API 35 emulator prompt was seen.
- The desktop `pkexec` administrator approval dialog for an update; the VM verified the package but lacks `pkexec`.
- Debug APK to release APK in-place update (different signing keys; Android correctly rejects that).
- `gsettings` reads/writes against a real VOTUSTEL/GNOME desktop.
- Linux system readings use real `/proc` and `shutil.disk_usage` code paths in tests, but were not compared on a VOTUSTEL desktop install.
- Packaging build (`make deb`, ISO build) with the new service and dependencies.
- Any hypervisor, bridged VM, NAT VM, port forwarding or Bluetooth passthrough.

## Manual test plan for Ohe

Use a test desktop and a test phone, not a main machine.

1. Build the desktop package or run the service from the checkout. Ensure `python3-cryptography` and `python3-dbus` are installed.
2. Start `votustel-companiond --no-bluetooth`, then `votustel-companion status`. Confirm it listens only on a private LAN address on 38465.
3. Install the debug APK. Open the app and confirm all ten screens from the menu. The dashboard must say Disconnected.
4. On the desktop run `votustel-companion pair`. On the phone open Device discovery, scan Wi-Fi, and tap the computer. Confirm the six-digit codes match. On the desktop answer yes. The phone should reach Connected computer and say Connected via Wi-Fi / LAN.
5. Force-stop or kill the desktop service before the desktop confirmation and confirm the phone reports failure, not success.
6. Open System information and compare readings with `hostname`, `/proc/uptime`, `free`, `df` and a short `top`/CPU sample.
7. Change a non-sensitive setting and verify it in GNOME Settings. Change a sensitive setting: it must be pending; run `votustel-companion changes` on the desktop and approve. Check that the app shows Applied only after approval. Reject another change and check that the app shows not applied.
8. Run `votustel-companion notify "Test message"` and confirm the message list and Android notification.
9. Open Update management. The Android section should check the signed feed directly. On a 1.0.0 install it should offer 1.0.1, verify the APK, show Downloaded and verified, and open Android's installer prompt; after UPDATE the installed version is 1.0.1. On the desktop run `votustel-companion update-status`, `update-check` and (when 1.0.1 is newer than the installed package) `update-install`; confirm the pkexec prompt appears and installs only the companion package.
10. On the desktop run `votustel-companion revoke <device-id>`. The phone should lose its saved pairing and show an honest disconnected/unpaired message.
11. Disconnect the phone and reconnect using the saved pairing. Change the desktop identity or certificate (fresh state folder) and confirm the phone refuses the connection.
12. For Bluetooth: start the service without `--no-bluetooth`, enable discoverability, run `votustel-companion pair --bluetooth`, and repeat code comparison. Confirm logs show the BlueZ profile if it works. If profile registration fails, report the error; do not mark Bluetooth as working.
13. Test bridged and NAT VM modes separately using `VM-COMPATIBILITY.md`. Do not assume Bluetooth passthrough works.

Report failures with desktop service logs, `adb logcat` from the phone, and the exact screen text.

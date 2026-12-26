# Testing report and manual test plan

## Automated tests run in this build

### Desktop service

Command (repository root, Python 3.12 with `pytest` and `cryptography`):

```bash
python3 -m pytest -q tests/test_companion.py
```

Result: **21 passed**.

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
- update status disabled with no trusted key; check/start refused; no key invented
- non-root test key rejected by the trusted-key loader
- Ed25519 manifest checks: valid signature, changed bytes, wrong key, bad package, non-HTTPS URL
- update file SHA-256 check, tamper detection, downgrade block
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

Result: **4 passed** (`CompanionCryptoTest`).

Coverage:

- canonical JSON key sorting and ASCII escaping, matching the desktop
- pairing-code parity with a fixed Python-generated transcript and expected code `810797`
- HKDF-SHA256 matches RFC 5869 test case 1
- both sides of a P-256 ECDH exchange derive the same 32-byte Bluetooth key and binding

### Existing repository tests

The original suite was run before and after the new work.

- Baseline before changes: 123 passed, 1 failed: `tests/test_metainfo.py::test_appstreamcli_validate_passes_for_every_metainfo_file` because `appstreamcli` is not installed on this machine.
- After changes, the same single environment-related failure remains; all other existing tests pass. New companion tests are additive.
- Total after changes: **144 passed, 1 failed** (the pre-existing missing `appstreamcli` check). The failure is unrelated to this project and was not hidden or weakened.

### APK, lint and emulator checks

- **Combined clean build:** `./gradlew --no-daemon clean assembleDebug assembleRelease` passed in 1 minute 28 seconds with 0 OutOfMemory errors. Gradle heap is capped at 2048 MB, Kotlin daemon at 768 MB, one worker, no parallel project execution.
- **Release lint:** `lintVitalRelease` ran inside the combined build. `./gradlew --no-daemon lintRelease` also passed with **0 errors and 6 warnings**, all `GradleDependency` notices about newer AndroidX versions. Reports are copied to `mobile/dist/lint-report/`. The first lint run found one real error, `CoarseFineLocation`: Android 10-11 Bluetooth scanning requested fine location without coarse location. Both are now requested together and declared with `maxSdkVersion="30"`.
- **Signatures:** `apksigner verify` reports `Verifies` for both APKs with APK Signature Scheme v2. Release certificate subject is `CN=VOTUSTEL Companion NON-PRODUCTION`.
- **`aapt dump badging`:** release package `org.votustel.companion`, versionName `1.0.0`, minSdk 29, targetSdk 35, launchable activity `org.votustel.companion.MainActivity`. Debug package `org.votustel.companion.debug`.
- **Emulator:** the Android Emulator 37.3.10 ran with KVM on an API 35 x86_64 AOSP image, headless with software graphics. The debug APK installed with `adb install -r` (Success). `am start -W` reported `Status: ok`, cold launch 2.1 seconds. `dumpsys activity activities` showed the MainActivity as the top resumed activity. The process stayed alive and logcat showed no fatal exception. The screenshot showed the Dashboard with the VOTUSTEL navy/green theme, **Disconnected**, and the Discover computers button.
- APK sizes and SHA-256 hashes are in `mobile/README.md` and `mobile/dist/SHA256SUMS`.

## Not tested

These items are **untested** and must not be described as working:

- Installation or launch on any physical Android phone.
- Compose screens other than the emulator Dashboard launch view, navigation, dialogs, accessibility, rotation and small-screen behaviour on a real phone.
- Android Keystore key generation and signing on a phone. Only the JVM cryptographic helpers were unit tested. The emulator launch did not pair with a desktop.
- Android Bluetooth discovery, OS Bluetooth bonding, `BluetoothSocket`/RFCOMM, BlueZ `Profile1` registration and adapter alias/discoverability.
- mDNS discovery on a real LAN, Wi-Fi certificate pinning against Android's TLS stack, IPv4 manual connection, and Wi-Fi RSSI/link-speed readings.
- Android foreground service start, Android 13 notification permission flow, Android 14 foreground service type checks, Doze, task removal and background reconnection.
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
9. Open Update management. Confirm installation is disabled with the Ed25519/signed-manifest explanation, both action buttons are disabled, and no progress is shown.
10. On the desktop run `votustel-companion revoke <device-id>`. The phone should lose its saved pairing and show an honest disconnected/unpaired message.
11. Disconnect the phone and reconnect using the saved pairing. Change the desktop identity or certificate (fresh state folder) and confirm the phone refuses the connection.
12. For Bluetooth: start the service without `--no-bluetooth`, enable discoverability, run `votustel-companion pair --bluetooth`, and repeat code comparison. Confirm logs show the BlueZ profile if it works. If profile registration fails, report the error; do not mark Bluetooth as working.
13. Test bridged and NAT VM modes separately using `VM-COMPATIBILITY.md`. Do not assume Bluetooth passthrough works.

Report failures with desktop service logs, `adb logcat` from the phone, and the exact screen text.

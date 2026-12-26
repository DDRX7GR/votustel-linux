# VOTUSTEL Mobile Companion

Android companion app for VOTUSTEL Linux desktop installs.

**SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra**

This is the required notice. It also appears in the app's About screen.

## What is here

- A native Kotlin and Jetpack Compose Android app (Android 10 / API 29 or newer).
- Ten screens: Dashboard, Device discovery, Connected computer, System information, Settings management, Update management, Messages and notifications, Paired devices, App settings, and About VOTUSTEL.
- Bluetooth Classic and Wi-Fi/LAN connectivity to the desktop service in `apps/votustel_companion/`.
- Local-only discovery, pairing and authentication. There is no cloud relay, internet discovery, remote desktop or public-internet access.

This is a real app with real local transports, cryptography, file/Keystore use and API calls. It is not a WebView or a static mock-up.

## Build requirements

- JDK 17
- Android SDK Platform 35 and Build Tools 35.0.0
- Network access for Gradle dependencies on the first build
- `local.properties` with `sdk.dir=/path/to/android-sdk` (not committed)

The project was built with Gradle 8.11.1, Android Gradle Plugin 8.7.3, Kotlin 2.0.21 and Compose BOM 2024.10.01.

```bash
cd mobile
export JAVA_HOME=/path/to/jdk-17
export ANDROID_HOME=/path/to/android-sdk
printf 'sdk.dir=%s\n' "$ANDROID_HOME" > local.properties
./gradlew testDebugUnitTest
./gradlew assembleDebug
./gradlew assembleRelease
```

An Android Studio user can open `mobile/` directly. Use a JDK 17 Gradle JDK and Android SDK 35.

Memory is capped in `mobile/gradle.properties`: Gradle heap 2048 MB, Kotlin daemon heap 768 MB, one Gradle worker, and no parallel project execution. This keeps the combined build stable on a modest cloud machine.

```bash
./gradlew --no-daemon assembleDebug assembleRelease
```

This exact combined command was run from a clean state and passed in 1 minute 28 seconds here. It includes `lintVitalRelease`. Do not add a higher `--max-workers` value on a 4 GB machine.

## Built APKs

Both APKs in `mobile/dist/` were built here and checked with `apksigner verify` and `aapt dump badging`.

| File | Size (bytes) | SHA-256 |
|---|---:|---|
| `dist/votustel-companion-1.0.0-debug.apk` | 57,490,304 | `4c0f1404e7500b08db62ef902d589ef78626d0c5611071fc316b0acbe54d452f` |
| `dist/votustel-companion-1.0.0-release-nonproduction.apk` | 41,972,379 | `c1015aac28b83d75da0a7b053c11fd5c5bdc513f6d71761377c71d1e7bdccae8` |

`dist/SHA256SUMS` repeats these hashes.

- Package: `org.votustel.companion` (debug uses `org.votustel.companion.debug`)
- Version: 1.0.0 (versionCode 1)
- Minimum Android: 10 (API 29)
- Target Android: 15 (API 35)
- Release certificate subject: `CN=VOTUSTEL Companion NON-PRODUCTION, O=VOTUSTEL fan project, C=AU`
- Release certificate SHA-256: `b71a0cbdca6c3c61b0088dd984ee8b3077f2e7bd49e8eab55d3932baf22056e3`

**The release APK is non-production signed.** The key and its password are deliberately outside this repository and are not in the documentation or build reports. The key was generated in the build workspace and is not a protected production identity.

### Replace the non-production signing key

1. Create a protected release key outside the repository, for example with `keytool` or Android Studio's key generator. Keep several safe backups: a different key cannot update an installed APK.
2. Create `mobile/keystore.properties` (mode 0600, ignored by Git) with:

   ```properties
   storeFile=/absolute/path/to/your-release.jks
   storePassword=...
   keyAlias=your-alias
   keyPassword=...
   ```

3. Increase `versionCode` and `versionName` in `mobile/app/build.gradle.kts` when you make a new release.
4. Run `./gradlew assembleRelease`.
5. Uninstall any copy signed with the old non-production key before installing the new APK. Android blocks an in-place update when the signing key changes.
6. Change or remove the `SIGNING_LABEL` text in `build.gradle.kts` only when the APK is really signed with the production key.

Never commit `keystore.properties`, the keystore, or the passwords. The repository `.gitignore` excludes them.

## What is implemented

### Connectivity

- **Wi-Fi/LAN:** mDNS discovery for `_votustel._tcp.local.`, plus manual IPv4 address and port entry. TLS 1.3 with a desktop certificate pinned by SHA-256 after the code comparison.
- **Bluetooth:** Android Bluetooth Classic discovery and RFCOMM. The service advertises a BlueZ RFCOMM profile with UUID `6f1c6f8e-5b8a-4f0e-9e3d-7c2b1a0d4e51`. The app derives an AES-256-GCM session key from ephemeral P-256 ECDH, HKDF-SHA256 and random nonces. Small JSON requests travel in encrypted frames.
- **Login:** after pairing, the phone signs a fresh desktop nonce with its Android Keystore key. The desktop returns a random one-hour token, keeps only its SHA-256, and the phone stores it encrypted with a separate Keystore AES key.
- **Revocation:** unpairing on the phone calls the desktop and clears local secrets. The desktop also can revoke any device; the connected phone receives a `device_revoked` event, stops, and clears its saved pairing.

### Management

- Real system readings from the desktop: hostname, version, uptime, CPU use, memory, storage, and connection method/quality. Bluetooth link quality is shown as **Not measured** when no real measurement exists.
- Seven allow-listed GNOME settings. Sensitive settings require in-app confirmation and a second approval on the desktop through `votustel-companion changes`. "Applied" is shown only after the desktop reads the value back.
- Desktop messages sent with `votustel-companion notify "text"` appear in Messages and can raise Android notifications while connected.
- A foreground service keeps event polling alive while connected, where Android permits it.

### Updates are deliberately disabled

Update management is implemented as a disabled, honest path. The desktop service does not contain a trusted Ed25519 update key, and no signed manifest is published yet.

- The Update management screen shows the installed version and a clear statement that installation is disabled.
- "Check for updates" and "Start supported update" are disabled.
- The API refuses update operations with `update_signing_not_configured`.
- No fake download or install progress is shown.
- A future real key must be placed at the system-owned path `/etc/votustel/update-signing-key.pub`. A future signed manifest format and verification helpers exist in `apps/votustel_companion/updates.py`.

Do not add a key to this repository or invent one to make the button work.

## Permissions

| Permission | Why |
|---|---|
| `INTERNET`, `ACCESS_NETWORK_STATE` | HTTPS to a paired desktop on the local network |
| `ACCESS_WIFI_STATE` | Read the phone's real Wi-Fi RSSI and link speed for quality display |
| `CHANGE_WIFI_MULTICAST_STATE` | Reserved for local multicast discovery |
| `BLUETOOTH` / `BLUETOOTH_ADMIN` (Android 10-11) | Bluetooth discovery and RFCOMM |
| `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION` (Android 10-11 only) | Android requires location for Bluetooth discovery; both are requested together |
| `BLUETOOTH_SCAN`, `BLUETOOTH_CONNECT` (Android 12+) | Bluetooth discovery and RFCOMM; scan uses `neverForLocation` |
| `POST_NOTIFICATIONS` (Android 13+) | Desktop message and connection notifications |
| `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_CONNECTED_DEVICE`, `FOREGROUND_SERVICE_DATA_SYNC` | Visible foreground service while connected |

The app does not request notifications access, contacts, storage, camera, microphone, location on Android 12+, or phone-state permissions. It does not collect analytics, accounts, payments or advertising identifiers.

## Tests, lint and emulator check

```bash
# From mobile/
./gradlew testDebugUnitTest
./gradlew lintRelease

# Desktop tests (from repository root, with pytest and cryptography)
python3 -m pytest -q tests/test_companion.py
```

- **Android JVM tests:** 4 passed. They cover canonical JSON, pairing-code parity with the desktop, RFC 5869 HKDF output and ECDH key agreement.
- **Desktop companion tests:** 21 passed. They cover cryptography, TLS, pairing, login, revocation, settings, updates-disabled, events, message delivery and encrypted Bluetooth framing.
- **Release lint:** `lintRelease` and release lint-vital are enabled. They pass with **0 errors and 6 warnings**. All six warnings are `GradleDependency` notices that newer AndroidX versions exist; the pinned versions are intentional. Reports are in `dist/lint-report/` (`lint-results-release.html`, `.xml`, `.txt`).
- **Emulator launch check:** an Android 15 (API 35, x86_64) emulator ran headless with KVM. The debug APK installed, the activity launched and resumed, the process stayed alive, and logcat showed no fatal exception. The Dashboard screenshot was viewed and showed the VOTUSTEL theme, **Disconnected**, and the Discover computers button. This checks only that the app opens on the emulator; it is not a real-phone test.

See `docs/companion/TESTING.md` for what was and was not tested.

## F-Droid and free-software notes

- Code is MIT. Original VOTUSTEL artwork is CC BY-SA 4.0.
- No Google Play services, Firebase, proprietary SDKs, ads or tracking.
- All dependencies are free and open source and come from Google Maven and Maven Central.
- The project is a standard Gradle Android project and can be built from source without the prebuilt APKs.
- F-Droid signs APKs with its own key. Do not add a production signing key to the repository or F-Droid build recipe.
- Before an F-Droid submission, add a fastlane/metadata or Triple-T metadata directory, confirm the licence, and check the current F-Droid inclusion rules. Those store metadata files are not added here.
- This release has not been submitted to F-Droid.

## Untested on real hardware

The following were **not** tested here: any physical Android phone, Android Bluetooth pairing or RFCOMM, BlueZ profile registration, mDNS on a real LAN, Wi-Fi certificate pinning against a phone, real background/Doze behaviour, hypervisor Bluetooth passthrough, or any VM network mode. The debug app was launched once on an emulator and the Dashboard was viewed, but the other screens, dialogs, discovery, pairing and connection flows were not clicked through on a device. See `docs/companion/TESTING.md` and `docs/companion/VM-COMPATIBILITY.md`.

## Licence and notices

- Code and documentation: MIT (root `LICENSE`).
- App icon uses the existing VOTUSTEL mark (`branding/generated/logo/votustel-mark-256.png`): CC BY-SA 4.0 (root `LICENSE-ARTWORK`).
- AndroidX, Kotlin, Compose and other libraries keep their own licences. See `THIRD_PARTY_NOTICES.md` and the dependency reports from Gradle.

**SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra**

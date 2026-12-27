# VOTUSTEL Mobile Companion

Android companion app for VOTUSTEL Linux desktop installs.

**SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra**

This is the required notice. It also appears in the app's About screen.

## What is here

- A native Kotlin and Jetpack Compose Android app (Android 10 / API 29 or newer).
- Ten screens: Dashboard, Device discovery, Connected computer, System information, Settings management, Update management, Messages and notifications, Paired devices, App settings, and About VOTUSTEL.
- Bluetooth Classic and Wi-Fi/LAN connectivity to the desktop service in `apps/votustel_companion/`.
- Local-only discovery, pairing and authentication. There is no cloud relay, internet discovery, remote desktop or public-internet access. The only internet access is the signed app-update check against the VOTUSTEL GitHub release feed.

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
| `dist/votustel-companion-1.0.1-debug.apk` | 57,539,492 | `eca8d6c7e6f7b85456f49353e3b972eb3c4561574d8566dafa8441bdee62004c` |
| `dist/votustel-companion-1.0.1-release-nonproduction.apk` | 42,021,563 | `15e5874c0db3a08f54eeddcd9ead34375f10ab1b54726db2a0066458ea7ca284` |

The same two APKs and manifests are uploaded to the pre-release `companion-update-1.0.0` at <https://github.com/DDRX7GR/votustel-linux/releases/tag/companion-update-1.0.0>. The older `companion-1.0.0-nonproduction` pre-release and the stable v1.0.x releases are unchanged.

`dist/SHA256SUMS` repeats these hashes.

- Package: `org.votustel.companion` (debug uses `org.votustel.companion.debug`)
- Version: 1.0.1 (versionCode 2)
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

### Updates are enabled (signed release feed)

The Update management screen works without a connected desktop for the Android app section, and shows the desktop update state when connected. The Android app checks the same signed feed directly, so a desktop connection is not required for an app update.

- The app pins the Ed25519 update public key `1963de1d9c42c2dc293a18d7cbf6338491eff374e2179fca7d40d1ac51836c91` as a constant in `security/UpdateVerifier.kt`. The private key is outside the repository and is not committed.
- Feed: `https://api.github.com/repos/DDRX7GR/votustel-linux/releases?per_page=30`. The app reads `votustel-update-android.json` and `votustel-update-android.json.sig` from the newest release that has them (currently pre-release `companion-update-1.0.0`).
- Verification: Ed25519 signature over the exact manifest bytes, schema 1, platform `android`, package name matches the installed app, file name is the versioned APK, size and SHA-256 match the downloaded APK, HTTPS URLs are under the `DDRX7GR/votustel-linux` release paths. Same version and older versions are refused (`not newer than the installed version`) and nothing is downloaded.
- Install: Android does not allow an app to install an APK silently. After the checks pass, the app opens a `PackageInstaller` session and Android shows its own installer prompt. The UI says this plainly and never shows fake progress. The `REQUEST_INSTALL_PACKAGES` permission lets the system prompt appear; the user still confirms the install.
- In-place update needs the same APK signing key as the installed app. This release is signed with the same non-production key as 1.0.0 (certificate SHA-256 `b71a0cbdca6c3c61b0088dd984ee8b3077f2e7bd49e8eab55d3932baf22056e3`), so 1.0.0 to 1.0.1 can update in place after the user allows installs and confirms. Changing to a different signing key later requires uninstalling the old app first. Debug and release builds use different keys and cannot replace each other.
- The published 1.0.0 APK predates this screen and has no update check. Install 1.0.1 once manually; later versions can use the in-app update path.
- Sign a manifest with `scripts/sign-update-manifest.py` (repository root). To replace the update key, follow `docs/companion/README.md`; the same new public key hex must go into `update-signing-key.pub`, `updates.py` and `UpdateVerifier.kt`, and the APK and manifests must be rebuilt and re-signed.
- Desktop companion updates through the app need a paired desktop; the desktop verifies the feed itself and uses `pkexec` for its own install.

## Permissions

| Permission | Why |
|---|---|
| `INTERNET`, `ACCESS_NETWORK_STATE` | HTTPS to a paired desktop on the local network, and the signed app-update check to the GitHub release feed |
| `ACCESS_WIFI_STATE` | Read the phone's real Wi-Fi RSSI and link speed for quality display |
| `CHANGE_WIFI_MULTICAST_STATE` | Reserved for local multicast discovery |
| `BLUETOOTH` / `BLUETOOTH_ADMIN` (Android 10-11) | Bluetooth discovery and RFCOMM |
| `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION` (Android 10-11 only) | Android requires location for Bluetooth discovery; both are requested together |
| `BLUETOOTH_SCAN`, `BLUETOOTH_CONNECT` (Android 12+) | Bluetooth discovery and RFCOMM; scan uses `neverForLocation` |
| `POST_NOTIFICATIONS` (Android 13+) | Desktop message and connection notifications |
| `REQUEST_INSTALL_PACKAGES` | Lets Android show its installer prompt for a verified downloaded APK; the app never installs silently |
| `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_CONNECTED_DEVICE`, `FOREGROUND_SERVICE_DATA_SYNC` | Visible foreground service while connected |

The app does not request notifications access, contacts, storage, camera, microphone, location on Android 12+, or phone-state permissions. It does not collect analytics, accounts, payments or advertising identifiers.

## Tests, lint and emulator checks

```bash
# From mobile/
./gradlew testDebugUnitTest
./gradlew lintRelease

# Desktop tests (from repository root, with pytest and cryptography)
python3 -m pytest -q tests/test_updates.py tests/test_companion.py
```

- **Android JVM tests:** 8 passed (`CompanionCryptoTest` 4, `UpdateVerifierTest` 4). Update tests cover an RFC 8032 Ed25519 vector, a real manifest signed with the project key, tampered manifest bytes and a malformed signature.
- **Desktop companion and update tests:** 36 passed. They cover cryptography, TLS, pairing, login, revocation, settings, messages, Bluetooth framing, valid signed update, bad signature, tampered bytes, wrong hash, wrong size, downgrade blocked, same version blocked, unreachable feed, missing manifest, wrong package and installer failure.
- **Full Python suite:** 159 passed, 1 failed. The failure is the pre-existing `tests/test_metainfo.py::test_appstreamcli_validate_passes_for_every_metainfo_file` because `appstreamcli` is not installed on this machine. It is unrelated and was not hidden.
- **APK build:** `./gradlew --no-daemon clean assembleDebug assembleRelease --offline` passed in about 2 minutes 49 seconds. `apksigner verify` confirms the release APK with the same non-production certificate. `aapt dump badging` shows versionName `1.0.1`, versionCode `2`.
- **Emulator end-to-end update (API 35):** the published 1.0.0 APK has no update screen, so a local test APK built from the new code with versionCode 1 / versionName 1.0.0, signed with the same non-production release key, was installed. Update management found the signed 1.0.1 manifest from the live release, downloaded and verified the APK (size 40.1 MB, SHA-256 prefix `15e5874c0db3a08f`), handed it to Android's installer (`Do you want to update this app?`), and after UPDATE installed version 1.0.1 (versionCode 2). A second check refused with "The offered app update 1.0.1 is not newer than the installed version 1.0.1. Nothing was downloaded." Screenshots are in the workspace `screenshots/update-e2e/`.
- **Linux VM end-to-end (desktop service):** from baseline 1.0.0 the live `update-check` reported 1.0.1 available (58142 bytes, SHA-256 `7352661f...`). `update-install` downloaded and verified the `.deb`, then refused with `installer_unavailable` because `pkexec` is absent in the minimal VM. The release `.deb` was then downloaded from GitHub, its SHA-256 checked, installed with `apt-get install`, the service restarted and reported installed 1.0.1; a second check refused the same version (`downgrade_blocked`).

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

The following were **not** tested here: any physical Android phone, a phone's real installer prompt, Android Bluetooth pairing or RFCOMM, BlueZ profile registration, mDNS on a real LAN, Wi-Fi certificate pinning against a phone, real background/Doze behaviour, hypervisor Bluetooth passthrough, or any VM network mode. The update flow was exercised on an API 35 emulator with a local test build; desktop update install was verified in the VM but its real `pkexec` administrator prompt could not run there because `pkexec` is not installed. Desktop-to-app update reporting over a real Wi-Fi pairing was not exercised. See `docs/companion/TESTING.md` and `docs/companion/VM-COMPATIBILITY.md`.

## Licence and notices

- Code and documentation: MIT (root `LICENSE`).
- App icon uses the existing VOTUSTEL mark (`branding/generated/logo/votustel-mark-256.png`): CC BY-SA 4.0 (root `LICENSE-ARTWORK`).
- AndroidX, Kotlin, Compose and other libraries keep their own licences. See `THIRD_PARTY_NOTICES.md` and the dependency reports from Gradle.

**SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra**

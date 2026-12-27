# Security notes

**SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra**

## Scope and trust boundaries

The companion has two local trust boundaries:

1. The phone and the desktop on the same LAN or within Bluetooth range.
2. A local desktop user and the privileged actions that user can approve.

There is no server on the public internet, no account service, no cloud relay and no remote desktop. The only outbound internet access is an update check: HTTPS to the GitHub releases API and to release assets under `github.com/DDRX7GR/votustel-linux/releases/download/`. No other host is accepted by the manifest checks.

## Keys, pairing and login

- **Phone identity:** ECDSA P-256 key generated in Android Keystore, alias `votustel_identity_p256_v1`, purpose SIGN only. The private key is non-exportable. The app signs the pairing confirmation and each login nonce.
- **Desktop identity:** ECDSA P-256 key generated on first start at `~/.config/votustel/companion/desktop-key.pem` (mode 0600). Its public key is advertised in `/v1/info` and bound into the pairing transcript.
- **Desktop TLS key and certificate:** separate EC P-256 key and self-signed certificate in the same private folder. TLS key mode 0600. TLS 1.3 is the minimum version. The certificate is not signed by a public CA; the phone pins its SHA-256 after the code comparison.
- **Pairing:** both screens show a six-digit code derived from the transcript (both identity public keys, both nonces, pairing ID, transport, and TLS fingerprint or encrypted Bluetooth channel binding). The desktop sends no code to the phone. The phone must prove its key by signing the transcript hash. The desktop user must approve with `votustel-companion pair` before any device record or token exists. Either side can cancel. One success closes the window.
- **Login:** the desktop issues a one-time random challenge. The phone signs `VOTUSTEL-AUTH-V1|transport|device_id|nonce`. A failed proof burns the nonce. On success the phone gets a random one-hour bearer token. The desktop stores only SHA-256 of tokens in `state.json`. Expired tokens are deleted.
- **Phone token storage:** encrypted at rest with AES-256-GCM using a non-exportable Android Keystore key. Android cloud backup and device transfer are disabled for pairing data.
- **Bluetooth channel:** ephemeral P-256 ECDH, HKDF-SHA256 with both nonces, AES-256-GCM with random 96-bit nonces and direction-specific associated data. The pairing code binds the Bluetooth channel key, so an active relay during first pairing changes the code. On later connections the app checks the saved desktop ID and public key.
- **No passwords:** the service has no password or password login. The pairing code is a comparison value, not an authentication secret. No credential is logged in plaintext.

## Revocation and access control

- Every authenticated API request needs a valid token tied to a still-existing device record.
- `DELETE /v1/devices/self` revokes the calling phone. A phone cannot revoke another phone; the desktop user runs `votustel-companion revoke <device-id>`.
- Desktop revocation deletes the device and all its tokens immediately. Connected sockets and event polls fail on the next request. The phone receives a `device_revoked` event and clears its local pairing, pin, token and saved desktop.
- The desktop admin socket controls pairing approval, setting approval, messages and revocation. It is local only, mode 0600 in a mode 0700 directory. It has no network listener.

## Desktop network defaults

- HTTPS binds only to private IPv4 addresses found on the computer. Public IP addresses are rejected, including by explicit `--bind`.
- No UPnP, NAT-PMP, port forwarding, public relay or cloud tunnel is created or requested.
- There is no plain HTTP mode.
- TLS certificate pinning means a changed desktop certificate or a different computer is refused until the phone pairs again.
- Request bodies over HTTPS are limited to 256 KiB. Bluetooth frames are limited to 65,536 bytes. Pairing requests are capped at five live requests; challenges are capped at 100 live entries and are bound to device and transport.
- Bluetooth `/v1/pair/start` overwrites `channel_binding` with the binding derived from the encrypted channel. A phone cannot choose it.
- Android sets `usesCleartextTraffic="false"`, disables backup, and accepts only `https://` URLs in the Wi-Fi transport.

## Settings and sensitive actions

- Only the seven named, user-level GNOME settings in `API.md` are accepted. No shell is used. No root action is reachable from the companion API.
- Every requested change needs the `confirmed: true` flag, which the app sends only after the user confirms in a dialog.
- Sensitive settings are queued, not applied. The desktop user must approve with `votustel-companion changes`.
- The result is read back from the desktop. The app reports Applied only when the read-back matches. Failure and rejection are shown as not applied.

## Updates and supply chain

- **Pinned update key:** both sides pin one Ed25519 public key. The desktop keeps it in `apps/votustel_companion/update-signing-key.pub`; the Android app keeps the same hex in `UpdateVerifier.kt`. The private key is stored outside the repository (currently `/workspace/chats/12bb828b05beacff6b89f491/signing/votustel-update-signing-key.ed25519`, mode 0600) and is excluded by `.gitignore`. The Android release APK signing key is separate and was not changed.
- **Feed:** the desktop reads the GitHub releases feed `https://api.github.com/repos/DDRX7GR/votustel-linux/releases?per_page=30`. The Android app reads the same feed directly. Both accept only `https://` URLs and verify the detached Ed25519 signature over the exact manifest bytes with the pinned key before trusting any field.
- **Manifest checks:** schema 1, platform, numeric version, minimum version, package name, safe file name, positive size with an upper bound, 64-character lowercase SHA-256, and release URLs under `https://github.com/DDRX7GR/votustel-linux/releases/`. Desktop manifests must name `votustel-companion` and `votustel-companion_<version>_all.deb`; Android manifests must name the installed application package and contain the version in the APK file name.
- **Download checks:** the downloaded file must match the signed size and SHA-256. The desktop then inspects the `.deb` with `dpkg-deb`: package name must be `votustel-companion`, version must match the manifest, every member path must be under `./usr/`, and `usr/bin/votustel-companiond` must be present.
- **Refusals:** older versions and the same version are refused (`downgrade_blocked`). A failed signature, size, hash, package name, version or path check refuses the update with a plain message and installs nothing. An unreachable feed is reported plainly.
- **Desktop install:** `pkexec apt-get install -y --no-install-recommends <verified local .deb>`. Only that one verified local companion package is named. No Ubuntu package, repository refresh or system upgrade is requested. The user approves the administrator prompt on the desktop.
- **Android install:** Android does not allow silent APK installs. The app verifies the manifest signature, package name, version code, minimum version, size and SHA-256, then opens a `PackageInstaller` session. Android shows its own installer confirmation and the user must approve it. An in-place update also requires the same APK signing key as the installed app; this non-production release uses the existing non-production key, so replacing that key requires uninstalling the old app first.
- **Stable VOTUSTEL Updater:** the existing VOTUSTEL Updater application, its stable v1.0.x releases and the stable Updater feed were not changed.
- **Private key handling:** never commit the private update key, the APK keystore or passwords. To replace the update key, follow the steps in `docs/companion/README.md`.

## Android permissions and data minimisation

- No account, analytics, ads, crash reporting, payment, contacts, storage, camera or microphone access.
- Location is requested only on Android 10-11 for Bluetooth discovery, as Android requires; Android 12+ Bluetooth scan uses `neverForLocation`.
- RSSI and link speed are sent only to the paired desktop as query values. They are not stored by the desktop.
- Messages sent with `votustel-companion notify` are stored in the user's private desktop state and the phone's in-memory list / received notifications. The desktop state keeps the last 200 messages. The phone API returns stored messages on refresh.

## Known limits and untested parts

- **No real-device test.** Bluetooth OS bonding, BlueZ profile registration, real RFCOMM links, mDNS, Android Keystore on a real phone, foreground-service behaviour and Doze are untested.
- The desktop admin socket is protected by user permissions. Any process running as the same desktop user can use it. It is not a defence against a compromised desktop user account.
- The pairing code is six digits. Online guessing during the short local window is limited by five live requests and desktop approval, not by a hardware security module. A local attacker able to make many pairing requests could trigger a request notification, but cannot pair without desktop approval.
- The desktop identity key is a mode-0600 file, not stored in a hardware token or OS keyring.
- The bearer token is valid for up to one hour and is not individually bound to a transport in the store; it is protected by the transport and by device revocation. An attacker who steals the token from a compromised phone still needs network access to the desktop and the token has a short life.
- TLS certificate validity is ten years because it is self-signed and pinned. Revocation is done by unpairing, not by a CRL/OCSP service.
- Hostname verification is replaced by exact certificate pinning because the desktop certificate is self-signed and the desktop address can change. Before pinning exists, the pairing transcript binds the observed certificate fingerprint; a mismatch at the desktop stops pairing.
- No third-party security audit or penetration test was done.
- F-Droid has not reviewed or accepted this app.

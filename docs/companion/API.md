# Companion API specification (protocol version 1)

This is the shared local API used by the Android app over both transports. Requests and responses are JSON objects in UTF-8.

- Success: HTTP-style status 200-299 and `{"ok": true, ...}`.
- Error: `{"ok": false, "error": {"code": "machine_code", "message": "plain text"}}`.
- `message` is safe to show to a user and is never replaced with a joke.
- Android parses endpoints from the raw response body. It only accepts `https://` and disables clear text traffic.

## Transport matrix

| Operation | HTTPS Wi-Fi/LAN | Bluetooth RFCOMM |
|---|---|---|
| Discovery and pairing | mDNS, manual IP | Bluetooth Classic discovery, RFCOMM |
| System information | Yes | Yes |
| Allow-listed settings | Yes | Yes |
| Messages and events | Yes | Yes |
| Update status | Yes | Yes |
| Update check / transfer / install | Yes (disabled until a real signed setup exists) | Refused with `wifi_required` |

Both transports call `CompanionService.handle()` on the desktop. Bluetooth is not treated as a high-bandwidth replacement for Wi-Fi.

## Wi-Fi/LAN transport

- TCP port: 38465.
- TLS 1.3 only. The desktop uses a self-signed EC P-256 certificate generated on first start.
- After pairing, the phone pins the SHA-256 of the desktop certificate DER. The pinned certificate and the identity key are stored in the user's private VOTUSTEL config folder.
- Default bind: private IPv4 addresses only (RFC 1918 and link-local). The server refuses public addresses.
- Discovery: mDNS service type `_votustel._tcp.local.` with TXT fields `id`, `name`, `fp` when `avahi-publish-service` is installed.
- Request body limit: 256 KiB. No bulk transfer endpoint exists yet.

## Bluetooth transport

UUID: `6f1c6f8e-5b8a-4f0e-9e3d-7c2b1a0d4e51` (Bluetooth Classic RFCOMM, BlueZ Profile1 external profile).

Each frame is a 4-byte big-endian length followed by a UTF-8 JSON object. The maximum frame is 65,536 bytes.

### Handshake

1. Phone sends plaintext:
   ```json
   {"type":"hello","version":1,"device_id":"...","device_pub":"base64 DER P-256 SPKI","ephemeral_pub":"base64 DER P-256 SPKI","nonce":"base64 16+ bytes"}
   ```
2. Desktop replies plaintext:
   ```json
   {"type":"hello","version":1,"desktop_id":"dt-...","desktop_name":"hostname","desktop_pubkey":"base64 DER","ephemeral_pub":"base64 DER","nonce":"base64 32 bytes"}
   ```
3. Both sides compute:
   - `shared = ECDH(own ephemeral private key, peer ephemeral public key)`
   - `key = HKDF-SHA256(ikm=shared, salt=phone_nonce || desktop_nonce, info="VOTUSTEL-BT-V1", length=32)`
   - `channel_binding = lowercase(base64(SHA256("VOTUSTEL-BT-BIND-V1" || key)))`

After the hello, every frame is encrypted with AES-256-GCM:

```json
{"n":"base64 random 12-byte nonce","c":"base64 ciphertext and 16-byte tag"}
```

The additional authenticated data is `phone->desktop` for phone requests and `desktop->phone` for desktop replies. A bad tag closes the connection. The service binds the pairing code to this channel by setting `channel_binding` in `/v1/pair/start`; a phone cannot supply a different value over Bluetooth.

### API envelope inside the encrypted channel

```json
{"id":7,"method":"GET","path":"/v1/system/info","body":{},"token":"..."}
{"id":7,"status":200,"body":{"ok":true}
```

`token` may be `null` for unauthenticated endpoints. A reply must have the same `id`.

When reconnecting to a saved pairing, the phone checks the `desktop_id` and `desktop_pubkey` in the hello against its saved record and stops if they differ. The pairing code binds the desktop key and channel on first pairing.

## Public endpoints

### `GET /v1/info`

No authentication. Returns service name, protocol version, VOTUSTEL display version, exact disclaimer, `pairing_open`, `desktop_id`, `desktop_name`, `desktop_pubkey`, and `cert_fingerprint`. It returns no private key, token or device list.

### `POST /v1/pair/start`

Available only while a desktop pairing window is open (default 180 seconds from `votustel-companion pair`). Request:

```json
{
  "device_id": "phone UUID-like text",
  "device_name": "Pixel on the desk",
  "device_pub": "base64 DER P-256 SPKI",
  "client_nonce": "base64 16+ random bytes",
  "channel_binding": "TLS cert SHA-256 hex for Wi-Fi; set by desktop for Bluetooth"
}
```

Wi-Fi requires `channel_binding == cert_fingerprint`; otherwise the desktop returns `channel_binding_mismatch`. For Bluetooth the desktop replaces `channel_binding` with the binding derived above.

The desktop creates a random `pairing_id` and `desktop_nonce` and returns a transcript object:

```json
{
  "v": 1,
  "pairing_id": "...",
  "transport": "wifi",
  "device_id": "...",
  "device_name": "...",
  "device_pub": "...",
  "client_nonce": "...",
  "desktop_id": "dt-...",
  "desktop_pubkey": "...",
  "desktop_nonce": "...",
  "channel_binding": "..."
}
```

Pairing code:

```text
code = decimal(first 8 bytes of SHA-256("VOTUSTEL-PAIR-CODE-V1|" || canonical_json(transcript)),
               unsigned big-endian) mod 1_000_000, zero-padded to 6 digits
```

`canonical_json` sorts object keys, has no spaces and escapes all non-ASCII characters as `\uXXXX`, matching Python `json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=True)`. The desktop stores the transcript hash as base64 SHA-256. The phone computes the code itself from the returned transcript. The desktop does not send the code to the phone.

The request expires after 120 seconds. At most five live requests are kept. A paired device identifier cannot pair again until revoked.

### `POST /v1/pair/confirm`

Request:

```json
{
  "pairing_id": "...",
  "device_id": "...",
  "transcript_hash": "base64 SHA-256 of canonical transcript",
  "signature": "base64 DER ECDSA P-256 SHA-256 signature over: VOTUSTEL-PAIR-CONFIRM-V1|<transcript_hash>"
}
```

- Phone sends this only after the user taps "Codes match, continue".
- Desktop verifies the proof with the phone public key from the pairing request.
- First valid call marks the phone confirmed and returns **202** `waiting_for_desktop`; no device record or token is saved yet.
- A desktop user must approve the same code with `votustel-companion pair` (over the private admin socket). Approval and a valid phone confirmation create the device record and a one-hour bearer token. Repeating the same signed confirm returns **200** `paired` with `token`, `expires_in`, `desktop_id` and `desktop_name` until the request expires.
- Rejection or expiry creates no record. A successful pairing closes the pairing window and removes other pending requests.
- Five bad signatures remove the pending request.

## Login and revocation

### `POST /v1/auth/challenge`

Request: `{"device_id":"..."}`. A paired device gets `nonce` (random base64, 90-second life), `expires_in`, `device_id` and `desktop_id`. Unknown or revoked devices get `403 device_not_authorised` with the same generic text.

### `POST /v1/auth/verify`

Request: `{"device_id":"...","nonce":"...","signature":"..."}`.

Signed text (UTF-8):

```text
VOTUSTEL-AUTH-V1|<transport>|<device_id>|<nonce>
```

`transport` is `wifi` or `bluetooth`. A challenge is bound to one device and transport. Any failed signature burns the nonce. On success the service returns a one-hour random token. The desktop stores only `SHA-256(token)` in `state.json`. Expired tokens are deleted.

### `GET /v1/devices` and `DELETE /v1/devices/{id}`

Lists devices with `device_id`, `name`, `public_key`, `paired_at`, `last_seen`, `paired_transport`, plus `this_device_id`. `DELETE /v1/devices/self` (or the caller's own ID) unpairs the calling phone and invalidates its tokens. Deleting another device is refused with `desktop_approval_required`; the desktop user revokes other devices with `votustel-companion revoke <device-id>`.

Revocation deletes the device record and all its tokens, and emits `device_revoked`. A connected phone receives this event, stops its session, and removes its local pairing.

All remaining endpoints need `Authorization: Bearer <token>` for HTTPS. Bluetooth sends the same token in the encrypted envelope's `token` field.

## Management endpoints

### `GET /v1/system/info`

Optional query values: `rssi_dbm` (-120 to 0), `link_speed_mbps` (0 to 100000). Invalid values are ignored. Returns:

- `hostname`, `version`, `version_source`, `os_name`
- `uptime_seconds` (from `/proc/uptime`)
- `cpu_percent` (two `/proc/stat` samples, 0.15 s apart)
- `memory` (`total_bytes`, `available_bytes`, `used_bytes`, `percent`)
- `storage` (`total_bytes`, `free_bytes`, `used_bytes`, `percent` for `/`)
- `connection` (`method`, `level`, `rssi_dbm`, `link_speed_mbps`)
- `generated_at` (Unix seconds)

Quality mapping when RSSI is supplied: `excellent` ≥ -55, `good` ≥ -67, `fair` ≥ -75, otherwise `weak`. Without an RSSI the level is `unknown`, and the app shows "Not measured". The service never invents a quality value.

### `GET /v1/settings`

Returns allow-listed settings with `key`, `label`, `type`, `sensitive`, `choices`, `min`, `max`, `value`, `available`, plus `pending_changes`.

| Key | Schema | Type | Sensitive | Limits |
|---|---|---|---|---|
| `color-scheme` | `org.gnome.desktop.interface` | choice | No | `default`, `prefer-dark`, `prefer-light` |
| `clock-show-seconds` | `org.gnome.desktop.interface` | bool | No | |
| `enable-animations` | `org.gnome.desktop.interface` | bool | No | |
| `text-scaling-factor` | `org.gnome.desktop.interface` | number | No | 0.8 to 2.0 |
| `show-banners` | `org.gnome.desktop.notifications` | bool | Yes | |
| `lock-enabled` | `org.gnome.desktop.screensaver` | bool | Yes | |
| `idle-delay` | `org.gnome.desktop.session` | uint | Yes | 60 to 3600 seconds |

No arbitrary command, schema or key is accepted. Desktop changes use `gsettings get` and `gsettings set` with argument arrays and no shell.

### `POST /v1/settings/propose`

Request: `{"key":"...","value":...,"confirmed":true}`. Missing confirmation is refused. Unknown keys and invalid values are refused before any desktop write.

- Non-sensitive: applies immediately, reads the value back, and returns `status: "applied"` only when the read-back matches. A mismatch returns `status: "not_applied"` and `applied: false`.
- Sensitive: saves a pending change and returns **202** `pending_desktop_approval`. Nothing is written to the desktop yet. A desktop user must approve with `votustel-companion changes`.

### `GET /v1/settings/changes/{change_id}`

Returns `status` (`pending_desktop_approval`, `applied`, `not_applied`, `rejected_on_desktop`), `applied` (true only for verified `applied`), and a plain message.

### `GET /v1/updates/status`

Returns `installed_version`, `installed_version_source`, `available_version`, `state`, `can_check`, `can_install`, `reason`, `supported_package`, `requires_desktop_approval`.

In this release the state is `disabled_unsigned_updates`, `can_check` and `can_install` are false, and `reason` says that a trusted Ed25519 update signing key and signed manifest must be published first. `available_version` is null.

### `POST /v1/updates/check` and `POST /v1/updates/start`

Bluetooth receives `403 wifi_required`. HTTPS currently receives `403 update_signing_not_configured` because `/etc/votustel/update-signing-key.pub` does not exist. No download or installation happens.

#### Future signed update format

The trusted public key will be root-owned, regular, not group/world writable, at `/etc/votustel/update-signing-key.pub` in Ed25519 PEM or OpenSSH public-key format. No key is shipped now.

A manifest is exact UTF-8 JSON bytes, signed with Ed25519 over those exact bytes. The detached signature is raw 64-byte Ed25519 signature bytes, base64 encoded:

```json
{
  "schema": 1,
  "version": "1.0.3",
  "package_name": "votustel-desktop_1.0.3_all.deb",
  "sha256": "64 lowercase hex characters",
  "url": "https://..."
}
```

Checks in `updates.py`: signature, schema 1, numeric version newer than installed, package name matching `votustel-desktop_<version>_all.deb`, 64-character lowercase SHA-256, HTTPS URL, and SHA-256 of the staged file. `start()` remains unimplemented after key loading, so even with a key it fails closed with `update_source_not_configured` until a signed source and installer path are added and tested. Any future install must use the existing local administrator prompt. Never add an unsigned fallback.

### `GET /v1/messages`

Returns up to the last 200 desktop messages: `id`, `seq`, `text`, `source`, `time`. Phone-to-desktop popups are refused with `405 method_not_allowed`.

### `GET /v1/events?after=<seq>&wait=<seconds>`

Returns `events` with `seq > after` and `last_seq`. `wait` is clamped to 0-25 seconds. For Bluetooth the app uses `wait=0` and polls every 2.5 seconds, because a long poll would block the single RFCOMM channel.

Event types:

- `service_started` (seq 0, informational)
- `connection` — a device authenticated
- `device_paired`, `device_revoked`
- `setting_change` — change finished on the desktop
- `message` — new desktop message, with the full message object
- `update_available` — reserved for a future signed update source

Events are kept in memory (last 300). Messages persist in `state.json`.

## Local admin protocol

Unix stream socket, one JSON line request and one JSON line response. Directory mode 0700, socket mode 0600. Commands: `status`, `pairing_open`, `pairing_close`, `pairing_pending`, `pairing_decide`, `devices`, `revoke`, `changes_pending`, `change_decide`, `message`. The Android app has no route to this socket.

## Desktop file locations

- Identity key, TLS key, state: `~/.config/votustel/companion/` (directory 0700, files 0600; TLS certificate 0644).
- Admin socket: `$XDG_RUNTIME_DIR/votustel-companion/admin.sock`, fallback `/tmp/votustel-companion-<uid>/admin.sock` with a 0700 directory.
- Trusted update key: `/etc/votustel/update-signing-key.pub` (absent by design).

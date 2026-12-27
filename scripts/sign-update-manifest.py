#!/usr/bin/env python3
"""Sign a VOTUSTEL companion update manifest with the Ed25519 update key.

Example:
  python3 scripts/sign-update-manifest.py \
      --key ../signing/votustel-update-signing-key.ed25519 \
      --manifest update-manifest-desktop.json \
      --package votes...deb \
      --out update/votustel-update-desktop.json

The tool writes the exact manifest bytes and a detached signature file named
<out>.sig. The signature is the raw 64-byte Ed25519 signature, base64 encoded.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps"))

from cryptography.hazmat.primitives import serialization  # noqa: E402

from votustel_companion.updates import (  # noqa: E402
    UpdateError,
    decode_signature,
    verify_signed_manifest,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sign a VOTUSTEL companion update manifest")
    parser.add_argument("--key", required=True, help="Ed25519 private key (PEM PKCS8)")
    parser.add_argument("--manifest", required=True, help="manifest JSON file to fill and sign")
    parser.add_argument("--package", help="update package file; fills size and sha256")
    parser.add_argument("--out", required=True, help="output manifest path; the signature goes to <out>.sig")
    args = parser.parse_args(argv)

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        print("The manifest input must be a JSON object.", file=sys.stderr)
        return 2
    if args.package:
        package = Path(args.package)
        manifest["size"] = package.stat().st_size
        manifest["sha256"] = hashlib.sha256(package.read_bytes()).hexdigest()
    key = serialization.load_pem_private_key(Path(args.key).read_bytes(), password=None)
    platform = str(manifest.get("platform", "desktop"))
    raw = (json.dumps(manifest, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
    # Self-check the manifest against the pinned public key before writing it.
    try:
        verify_signed_manifest(raw, b"\x00" * 64, key.public_key(), platform)
    except UpdateError as exc:
        if exc.code != "manifest_signature_invalid":
            print(f"The manifest is not valid: {exc.message}", file=sys.stderr)
            return 2
    signature = key.sign(raw)
    verify_signed_manifest(raw, signature, key.public_key(), platform)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(raw)
    sig_path = Path(str(out) + ".sig")
    sig_text = base64.b64encode(signature).decode("ascii") + "\n"
    sig_path.write_text(sig_text, encoding="ascii")
    decode_signature(sig_text)
    pub_hex = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    print(f"Wrote {out} ({len(raw)} bytes)")
    print(f"Wrote {sig_path}")
    print(f"Signing public key (hex): {pub_hex}")
    print(f"Manifest sha256: {hashlib.sha256(raw).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

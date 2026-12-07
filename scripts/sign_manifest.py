"""
scripts/sign_manifest.py — Sign releases/latest.json before publishing.

Run this locally (where the private key lives) before pushing latest.json.

Usage:
    python scripts/sign_manifest.py releases/latest.json
    python scripts/sign_manifest.py releases/latest.json --key path/to/key.pem

The script:
  1. Reads the manifest JSON.
  2. Removes any existing "signature" field.
  3. Sorts keys and serialises to compact JSON (canonical form).
  4. Signs with Ed25519 private key.
  5. Writes the signature back into the manifest file as "signature" (base64).
"""

import argparse
import base64
import json
import os
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key

DEFAULT_KEY = os.path.join(os.path.dirname(__file__), "..", "bivault_update_private.pem")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", help="Path to latest.json")
    parser.add_argument("--key", default=DEFAULT_KEY, help="Path to PEM private key")
    args = parser.parse_args()

    if not os.path.exists(args.key):
        sys.exit(f"Private key not found: {args.key}\nRun scripts/gen_update_key.py first.")

    with open(args.key, "rb") as f:
        private_key: Ed25519PrivateKey = load_pem_private_key(f.read(), password=None)

    with open(args.manifest) as f:
        manifest = json.load(f)

    # Remove old signature if present
    manifest.pop("signature", None)

    # Canonical payload: sorted keys, compact JSON
    canonical = json.dumps(
        {k: manifest[k] for k in sorted(manifest)},
        separators=(",", ":"),
    ).encode()

    signature = private_key.sign(canonical)
    manifest["signature"] = base64.b64encode(signature).decode()

    with open(args.manifest, "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")

    print(f"Signed: {args.manifest}")
    print(f"Signature: {manifest['signature'][:40]}...")


if __name__ == "__main__":
    main()

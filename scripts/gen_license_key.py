"""
scripts/gen_license_key.py — Issue a signed license file for a customer.

This script runs on YOUR machine (where the private key lives).
Never run it on the customer's machine or in CI.

Usage:
    python scripts/gen_license_key.py \\
        --shop-id    "bdd18da1-8ef3-4c4e-bad6-0681cc658fbf" \\
        --shop-name  "Kerala Traders" \\
        --licensee   "Rajan Varghese" \\
        --expires    "2027-12-31" \\
        --tier       standard \\
        --max-users  3 \\
        --features   pos accounting inventory \\
        --out        kerala_traders.lic

    # First-time setup (run once):
    python scripts/gen_license_key.py --setup-keys
"""

import argparse
import base64
import json
import os
import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

DEFAULT_KEY = Path(__file__).parent.parent / "bivault_license_private.pem"
DEFAULT_PUB = Path(__file__).parent.parent / "bivault_license_public.b64"


def setup_keys():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import (
        Encoding, NoEncryption, PrivateFormat, PublicFormat,
    )

    private_key = Ed25519PrivateKey.generate()
    public_key  = private_key.public_key()

    priv_pem = private_key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    pub_raw  = public_key.public_bytes(Encoding.Raw, PublicFormat.Raw)
    pub_b64  = base64.b64encode(pub_raw).decode()

    DEFAULT_KEY.write_bytes(priv_pem)
    DEFAULT_KEY.chmod(0o600)
    DEFAULT_PUB.write_text(pub_b64 + "\n")

    print(f"Private key: {DEFAULT_KEY}  ← keep offline, never commit")
    print(f"Public  key: {DEFAULT_PUB}")
    print()
    print("Paste the public key into core/licensing.py as LICENSE_PUBLIC_KEY_B64:")
    print(pub_b64)


def issue_license(args) -> dict:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    if not DEFAULT_KEY.exists():
        sys.exit("Private key not found. Run with --setup-keys first.")

    private_key: Ed25519PrivateKey = load_pem_private_key(
        DEFAULT_KEY.read_bytes(), password=None
    )

    today = datetime.now(timezone.utc).date().isoformat()
    payload = {
        "license_id": str(uuid.uuid4()),
        "shop_id":    args.shop_id or str(uuid.uuid4()),
        "shop_name":  args.shop_name,
        "licensee":   args.licensee,
        "issued_at":  today,
        "expires_at": args.expires,
        "tier":       args.tier,
        "max_users":  args.max_users,
        "features":   args.features,
    }

    canonical = json.dumps(
        {k: payload[k] for k in sorted(payload)},
        separators=(",", ":"),
    ).encode()

    signature = private_key.sign(canonical)

    return {
        "version":   1,
        "payload":   payload,
        "signature": base64.b64encode(signature).decode(),
    }


def main():
    parser = argparse.ArgumentParser(description="Issue a BIVAULT license")
    parser.add_argument("--setup-keys", action="store_true",
                        help="Generate the license keypair (run once)")
    parser.add_argument("--shop-id",    default=None)
    parser.add_argument("--shop-name",  default="")
    parser.add_argument("--licensee",   default="")
    parser.add_argument("--expires",    default=str(date.today().replace(year=date.today().year + 1)))
    parser.add_argument("--tier",       default="standard",
                        choices=["trial", "standard", "professional"])
    parser.add_argument("--max-users",  type=int, default=3)
    parser.add_argument("--features",   nargs="+",
                        default=["pos", "accounting", "inventory"])
    parser.add_argument("--out",        default=None,
                        help="Output .lic filename (default: <shop_name>.lic)")
    args = parser.parse_args()

    if args.setup_keys:
        setup_keys()
        return

    if not args.shop_name:
        sys.exit("--shop-name is required")

    doc = issue_license(args)
    out_path = args.out or f"{args.shop_name.replace(' ', '_')}.lic"
    with open(out_path, "w") as f:
        json.dump(doc, f, indent=2)
        f.write("\n")

    print(f"License written: {out_path}")
    print(f"  Shop:    {doc['payload']['shop_name']}")
    print(f"  Tier:    {doc['payload']['tier']}")
    print(f"  Expires: {doc['payload']['expires_at']}")
    print(f"  ID:      {doc['payload']['license_id']}")
    print()
    print("Send this .lic file to the customer. They drop it into the app.")


if __name__ == "__main__":
    main()

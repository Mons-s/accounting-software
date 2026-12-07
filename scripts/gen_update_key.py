"""
scripts/gen_update_key.py — Generate the Ed25519 keypair for update signing.

Run ONCE. Store the private key somewhere safe (password manager, offline USB).
Paste the public key into core/updater.py as UPDATE_PUBLIC_KEY_B64.

Usage:
    python scripts/gen_update_key.py

Output:
    bivault_update_private.pem  — KEEP OFFLINE, never commit
    Public key (base64):        — paste into core/updater.py
"""

import base64
import os

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding, NoEncryption, PrivateFormat, PublicFormat,
)

private_key = Ed25519PrivateKey.generate()
public_key  = private_key.public_key()

priv_pem = private_key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
pub_raw   = public_key.public_bytes(Encoding.Raw, PublicFormat.Raw)

priv_path = os.path.join(os.path.dirname(__file__), "..", "bivault_update_private.pem")
with open(priv_path, "wb") as f:
    f.write(priv_pem)
os.chmod(priv_path, 0o600)

print("Private key written to: bivault_update_private.pem")
print("  → Add this file to .gitignore. Store it securely offline.")
print()
print("Paste this public key into core/updater.py as UPDATE_PUBLIC_KEY_B64:")
print(base64.b64encode(pub_raw).decode())

"""
Encrypts sensitive credential strings stored in the SQLite database.

AES-256-GCM via pycryptodome (already a project dependency).
The 32-byte master key is stored in a machine-specific file:
  Frozen app : %LOCALAPPDATA%\\Bivault\\.key
  Dev mode   : ~/.bivault/.key

On Windows with pywin32 installed the key file is additionally wrapped
with DPAPI (CryptProtectData), tying it to the Windows user account.
Without pywin32 the raw key is written with mode 0o600 — inaccessible
to other OS users on a properly configured system.

Encrypted blobs are stored as  "ENC:<base64>"  so old plaintext rows
(written before this module existed) are accepted and migrated
transparently: decrypt("plain_text") returns "plain_text" unchanged.
"""
from __future__ import annotations

import base64
import os
import sys
from typing import Optional

ENC_PREFIX = "ENC:"
_KEY: Optional[bytes] = None


# ---------------------------------------------------------------------------
# Key file location
# ---------------------------------------------------------------------------

def _key_dir() -> str:
    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or os.path.dirname(sys.executable)
        return os.path.join(base, "Bivault")
    return os.path.join(os.path.expanduser("~"), ".bivault")


def _key_path() -> str:
    d = _key_dir()
    os.makedirs(d, mode=0o700, exist_ok=True)
    return os.path.join(d, ".key")


# ---------------------------------------------------------------------------
# Optional DPAPI wrapping (Windows only, requires pywin32)
# ---------------------------------------------------------------------------

def _dpapi_wrap(data: bytes) -> bytes:
    """Wrap key bytes with Windows DPAPI if available; return raw otherwise."""
    try:
        import win32crypt  # type: ignore[import]
        return win32crypt.CryptProtectData(data, "bivault-key", None, None, None, 0)
    except Exception:
        return data


def _dpapi_unwrap(blob: bytes) -> bytes:
    """Unwrap DPAPI-wrapped bytes; return as-is if DPAPI unavailable."""
    try:
        import win32crypt  # type: ignore[import]
        return win32crypt.CryptUnprotectData(blob, None, None, None, 0)[1]
    except Exception:
        return blob


# ---------------------------------------------------------------------------
# Key management
# ---------------------------------------------------------------------------

def _load_key() -> bytes:
    global _KEY
    if _KEY is not None:
        return _KEY

    path = _key_path()
    if os.path.exists(path):
        raw = open(path, "rb").read()
        candidate = _dpapi_unwrap(raw)
        if len(candidate) == 32:
            _KEY = candidate
            return _KEY
        # File corrupt or truncated — regenerate below

    # First run: generate and persist a new key
    key = os.urandom(32)
    blob = _dpapi_wrap(key)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(blob)
    _KEY = key
    return _KEY


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def encrypt(value: str) -> str:
    """
    Encrypt *value* and return  "ENC:<base64>".
    Returns the original string unchanged on any error so data is never lost.
    Empty strings pass through as-is.
    Already-encrypted values (prefix "ENC:") are returned unchanged.
    """
    if not value or value.startswith(ENC_PREFIX):
        return value
    try:
        from Crypto.Cipher import AES          # pycryptodome
        from Crypto.Random import get_random_bytes
        key   = _load_key()
        nonce = get_random_bytes(12)
        cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
        ct, tag = cipher.encrypt_and_digest(value.encode("utf-8"))
        blob = nonce + tag + ct                # 12 + 16 + len(plaintext) bytes
        return ENC_PREFIX + base64.b64encode(blob).decode()
    except Exception:
        return value  # never lose data on encrypt failure


def decrypt(value: str) -> str:
    """
    Decrypt an  "ENC:<base64>"  string.
    Plain-text strings (no prefix) are returned unchanged — this lets the
    module handle rows that were written before encryption was introduced.
    Returns the original on any decryption error.
    """
    if not value or not value.startswith(ENC_PREFIX):
        return value  # plain text or empty — pass through
    try:
        from Crypto.Cipher import AES
        key  = _load_key()
        blob = base64.b64decode(value[len(ENC_PREFIX):])
        nonce, tag, ct = blob[:12], blob[12:28], blob[28:]
        cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
        return cipher.decrypt_and_verify(ct, tag).decode("utf-8")
    except Exception:
        return value  # return raw on failure rather than raising

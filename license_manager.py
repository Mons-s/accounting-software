"""
License validation for Bivault.
Called at startup; exits the process if the license is invalid.
"""
# Supabase project endpoint (not a secret — just the API base URL)
_SUPABASE_PROJECT_REF = "fxrkulyjyutzsuwdwwsf"
# Anon key: public-facing JWT for calling Edge Functions (not a database secret)
_SUPABASE_ANON_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImZ4cmt1bHlqeXV0enN1d2R3d3NmIiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODcwMzE1NzksImV4cCI6MjEwMjYwNzU3OX0"
    ".OBNkIk9DFop2DC4E3ncaUyM9O1jdfAwfpIs836d0lC0"
)
import base64
import hashlib
import json
import os
import re
import socket
import sys
import uuid
from datetime import datetime, timezone
from typing import Tuple

_GRACE_DAYS = 30

# Ed25519 public key (DER/SPKI, 44 bytes, hex).
# Matching private key lives in Supabase secret ED25519_PRIVATE_KEY_B64 — never in the binary.
_PUB_KEY_HEX = (
    "302a300506032b6570032100"
    "390d3e64d3706956ab9f1b176d0ffad05a1fbf8e484d36e3f19a037d3b69359f"
)

if getattr(sys, "frozen", False):
    _base = os.environ.get("LOCALAPPDATA") or os.path.dirname(sys.executable)
    _APP_DIR = os.path.join(_base, "Bivault")
    os.makedirs(_APP_DIR, exist_ok=True)
else:
    _APP_DIR = os.path.dirname(os.path.abspath(__file__))

_CACHE_FILE = os.path.join(_APP_DIR, ".lic")


def get_machine_id() -> str:
    """Stable hardware fingerprint: SHA256(MAC + hostname)[:32]."""
    raw = f"{uuid.getnode()}:{socket.gethostname()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _read_cache() -> dict:
    try:
        with open(_CACHE_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}


def _write_cache(shop_id: str, machine_id: str, token: str = "", expires_at: str = "") -> None:
    try:
        existing = _read_cache()
        data = {
            "shop_id": shop_id,
            "machine_id": machine_id,
            "expires_at": expires_at or existing.get("expires_at", ""),
            "token": token or existing.get("token", ""),
            "last_verified": datetime.now(timezone.utc).isoformat(),
        }
        with open(_CACHE_FILE, "w") as f:
            json.dump(data, f)
    except Exception:
        pass


def _extract_project_ref(pg_url: str) -> str:
    m = re.search(r'://postgres\.([a-z0-9]+)', pg_url)
    return m.group(1) if m else ""


def _get_signed_token(shop_id: str, machine_id: str, pg_url: str) -> dict:
    """Call the sign-license Edge Function to get a server-signed token."""
    try:
        project_ref = _extract_project_ref(pg_url)
        if not project_ref:
            return {}
        url = f"https://{project_ref}.supabase.co/functions/v1/sign-license"
        import requests as _req
        _headers = {
            "apikey": _SUPABASE_ANON_KEY,
            "Authorization": f"Bearer {_SUPABASE_ANON_KEY}",
        }
        resp = _req.post(
            url,
            json={"shop_id": shop_id, "machine_id": machine_id},
            headers=_headers,
            timeout=10,
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return {}


def _verify_token(token: str, shop_id: str, machine_id: str, expires_at: str) -> bool:
    """Verify Ed25519 signature. Returns False on any failure."""
    try:
        from Crypto.PublicKey import ECC
        from Crypto.Signature import eddsa
        pub_key = ECC.import_key(bytes.fromhex(_PUB_KEY_HEX))
        verifier = eddsa.new(pub_key, "rfc8032")
        message = f"{shop_id}:{machine_id}:{expires_at}".encode()
        sig = base64.b64decode(token)
        verifier.verify(message, sig)
        return True
    except Exception:
        return False


def _cache_valid(shop_id: str, machine_id: str) -> bool:
    cache = _read_cache()
    if cache.get("shop_id") != shop_id:
        return False
    if cache.get("machine_id") != machine_id:
        return False
    try:
        from datetime import timedelta
        now = datetime.now(timezone.utc)
        expires_at = cache.get("expires_at", "")
        token = cache.get("token", "")

        if not (expires_at and token):
            return False

        expires_dt = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))

        # Reject tokens with a future-dated expires_at beyond reasonable server drift
        if expires_dt > now + timedelta(days=_GRACE_DAYS + 1):
            return False

        # Signature must always verify — this is the only trust anchor
        if not _verify_token(token, shop_id, machine_id, expires_at):
            return False

        # Primary path: token not yet expired
        if now <= expires_dt:
            return True

        # Grace-period path: token recently expired but signature is valid
        # Window is anchored to the server-signed expires_at, not any client field
        return now <= expires_dt + timedelta(days=_GRACE_DAYS)

    except Exception:
        return False


def activate(activation_key: str) -> Tuple[bool, str, dict]:
    """
    Call the activate-license Edge Function with an activation key.
    Returns (True, "OK", {shop_id, pg_url, client_name, plan}) on success,
    or (False, error_message, {}) on failure.
    """
    machine_id = get_machine_id()
    try:
        import requests as _req
        url = f"https://{_SUPABASE_PROJECT_REF}.supabase.co/functions/v1/activate-license"
        _headers = {
            "apikey": _SUPABASE_ANON_KEY,
            "Authorization": f"Bearer {_SUPABASE_ANON_KEY}",
        }
        resp = _req.post(
            url,
            json={"activation_key": activation_key.strip(), "machine_id": machine_id},
            headers=_headers,
            timeout=15,
        )
        data = resp.json()
        if resp.status_code == 200:
            return True, "OK", data
        return False, data.get("error", "Activation failed. Please try again."), {}
    except Exception as exc:
        return False, f"Cannot reach activation server.\nCheck your internet connection and try again.\n({exc})", {}


def check_license(pg_url: str, shop_id: str) -> Tuple[bool, str]:
    """
    Validate license against Supabase.
    Returns (True, "OK") on success, (True, "offline") within grace period,
    or (False, error_message) if rejected.
    """
    machine_id = get_machine_id()

    try:
        import psycopg2
        import psycopg2.extras

        conn = psycopg2.connect(pg_url, connect_timeout=8)
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SET search_path TO accounting, public")
        # Set app.shop_id so RLS policies can filter correctly.
        # SET LOCAL on a custom GUC needs no superuser privilege.
        cur.execute("SELECT set_config('app.shop_id', %s, false)", (shop_id,))

        cur.execute("SELECT * FROM licenses WHERE shop_id = %s", (shop_id,))
        row = cur.fetchone()

        if not row:
            conn.close()
            return False, "License not found.\nContact support to activate your license."

        if not row["is_active"]:
            conn.close()
            return False, "Your license has been deactivated.\nContact support to reactivate."

        # Expiry check
        if row["expiry_date"]:
            expiry = row["expiry_date"]
            if hasattr(expiry, "isoformat"):
                expiry_date = expiry
            else:
                from datetime import date as _date
                expiry_date = _date.fromisoformat(str(expiry))
            if expiry_date < datetime.now().date():
                conn.close()
                return False, (
                    f"License expired on {expiry_date}.\n"
                    f"Contact support to renew your subscription."
                )

        # Machine ID check / first-run lock
        stored = row.get("machine_id")
        if not stored:
            cur.execute(
                "UPDATE licenses SET machine_id = %s, last_seen = NOW() WHERE shop_id = %s",
                (machine_id, shop_id),
            )
        elif stored != machine_id:
            conn.close()
            return False, (
                "This license is registered to a different machine.\n"
                "Contact support to transfer your license to this PC."
            )
        else:
            cur.execute(
                "UPDATE licenses SET last_seen = NOW() WHERE shop_id = %s",
                (shop_id,),
            )

        conn.commit()
        conn.close()

        # Always stamp last_verified so the grace period is anchored to this check
        _write_cache(shop_id, machine_id)

        # Also try to get a server-signed token (extends the primary path)
        signed = _get_signed_token(shop_id, machine_id, pg_url)
        if signed.get("token") and signed.get("expires_at"):
            _write_cache(shop_id, machine_id, signed["token"], signed["expires_at"])

        return True, "OK"

    except Exception:
        # Network / DB unreachable — fall back to grace-period cache
        if _cache_valid(shop_id, machine_id):
            return True, "offline"
        return False, (
            f"Unable to verify license (no internet connection).\n"
            f"The {_GRACE_DAYS}-day offline grace period has expired.\n"
            f"Please connect to the internet and restart the app."
        )

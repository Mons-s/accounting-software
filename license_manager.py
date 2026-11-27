"""
License validation for StockAccounts Pro.
Called at startup; exits the process if the license is invalid.
"""
import hashlib
import hmac as _hmac
import json
import os
import socket
import sys
import uuid
from datetime import datetime, timedelta
from typing import Tuple

_CACHE_SECRET = b"SAP_lic_7f3a9c2e4b8d1f6a"  # embedded signing key

_GRACE_DAYS = 3

if getattr(sys, "frozen", False):
    _APP_DIR = os.path.dirname(sys.executable)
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


def _sign(shop_id: str, machine_id: str, validated_at: str) -> str:
    msg = f"{shop_id}:{machine_id}:{validated_at}".encode()
    return _hmac.new(_CACHE_SECRET, msg, hashlib.sha256).hexdigest()


def _write_cache(shop_id: str, machine_id: str) -> None:
    try:
        validated_at = datetime.now().isoformat()
        data = {
            "shop_id": shop_id,
            "machine_id": machine_id,
            "validated_at": validated_at,
            "sig": _sign(shop_id, machine_id, validated_at),
        }
        with open(_CACHE_FILE, "w") as f:
            json.dump(data, f)
    except Exception:
        pass


def _cache_valid(shop_id: str, machine_id: str) -> bool:
    cache = _read_cache()
    if cache.get("shop_id") != shop_id:
        return False
    if cache.get("machine_id") != machine_id:
        return False
    try:
        validated_at_str = cache.get("validated_at", "")
        validated_at = datetime.fromisoformat(validated_at_str)
        # Reject future-dated timestamps (clock manipulation)
        if validated_at > datetime.now():
            return False
        # Verify HMAC — reject any manually edited cache
        expected = _sign(shop_id, machine_id, validated_at_str)
        if not _hmac.compare_digest(cache.get("sig", ""), expected):
            return False
        return datetime.now() - validated_at < timedelta(days=_GRACE_DAYS)
    except Exception:
        return False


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
            # First run — lock to this machine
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

        _write_cache(shop_id, machine_id)
        return True, "OK"

    except Exception:
        # Network / DB unreachable — fall back to grace period cache
        if _cache_valid(shop_id, machine_id):
            return True, "offline"
        return False, (
            f"Unable to verify license (no internet connection).\n"
            f"The {_GRACE_DAYS}-day offline grace period has expired.\n"
            f"Please connect to the internet and restart the app."
        )

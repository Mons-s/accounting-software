"""
core/licensing.py — Offline license validation for BIVAULT.

Design
------
A license is a JSON file (.lic) signed with an Ed25519 private key that
only the developer holds. The matching public key is embedded here.
Validation is fully offline — no network call needed.

License file format (license.lic)
----------------------------------
{
  "version": 1,
  "payload": {
    "license_id": "<uuid>",
    "shop_id":    "<uuid>",
    "shop_name":  "Kerala Traders",
    "licensee":   "Owner Name",
    "issued_at":  "2026-01-01",
    "expires_at": "2027-01-01",
    "tier":       "standard",        # trial | standard | professional
    "max_users":  3,
    "features":   ["pos","accounting","inventory"]
  },
  "signature": "<base64 Ed25519 sig over canonical payload JSON>"
}

Enforcement
-----------
- Valid + not expired  → full access
- Valid + within 7-day grace period → full access + expiry warning
- Valid + expired      → read-only mode (no new invoices/purchases)
- Missing / invalid    → app shows activation screen, read-only until licensed

The developer uses a SEPARATE keypair from the update-signing key.
"""

from __future__ import annotations

import base64
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from pathlib import Path

# ── License public key ────────────────────────────────────────────────────────
# Generated with scripts/gen_license_key.py — the private key stays offline.
# Replace the placeholder string below with your real public key before shipping.
# In a frozen (PyInstaller) build this constant is baked in at compile time and
# the env override is intentionally ignored, so no one on the client machine
# can substitute a different key to forge licenses.

LICENSE_PUBLIC_KEY_B64 = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="  # replace before release

# Dev-only override: only honoured when NOT running as a frozen executable.
if not getattr(sys, "frozen", False):
    LICENSE_PUBLIC_KEY_B64 = os.environ.get(
        "BIVAULT_LICENSE_PUBLIC_KEY", LICENSE_PUBLIC_KEY_B64
    )

GRACE_PERIOD_DAYS = 7


# ── Types ─────────────────────────────────────────────────────────────────────

class LicenseTier(str, Enum):
    TRIAL        = "trial"
    STANDARD     = "standard"
    PROFESSIONAL = "professional"


class LicenseStatus(str, Enum):
    VALID      = "valid"
    GRACE      = "grace"       # expired but within grace period
    EXPIRED    = "expired"
    INVALID    = "invalid"     # bad signature or malformed
    MISSING    = "missing"     # no license file found


@dataclass
class LicenseInfo:
    status:      LicenseStatus
    license_id:  str = ""
    shop_id:     str = ""
    shop_name:   str = ""
    licensee:    str = ""
    issued_at:   str = ""
    expires_at:  str = ""
    tier:        LicenseTier = LicenseTier.TRIAL
    max_users:   int = 1
    features:    list[str] = field(default_factory=list)
    days_left:   int = 0        # negative = days past expiry
    error:       str = ""

    @property
    def is_active(self) -> bool:
        """True when the app should allow write operations."""
        return self.status in (LicenseStatus.VALID, LicenseStatus.GRACE)

    @property
    def read_only(self) -> bool:
        return not self.is_active


# ── License file location ─────────────────────────────────────────────────────

def _license_path() -> Path:
    """
    Returns the expected path to license.lic.
    Mirrors the same LOCALAPPDATA logic used in database.py for SQLite.
    """
    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or os.path.dirname(sys.executable)
        return Path(base) / "Bivault" / "license.lic"
    # Dev: check the project root
    here = Path(__file__).resolve().parent.parent
    return here / "license.lic"


# ── Signature verification ────────────────────────────────────────────────────

def _verify_payload_signature(payload: dict, signature_b64: str) -> None:
    """
    Raise ValueError if the Ed25519 signature on the canonical payload is invalid.
    """
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    pub_bytes = base64.b64decode(LICENSE_PUBLIC_KEY_B64)
    if pub_bytes == b"\x00" * 32:
        raise ValueError("License public key not configured.")

    pub_key   = Ed25519PublicKey.from_public_bytes(pub_bytes)
    canonical = json.dumps(
        {k: payload[k] for k in sorted(payload)},
        separators=(",", ":"),
    ).encode()
    sig = base64.b64decode(signature_b64)
    try:
        pub_key.verify(sig, canonical)
    except InvalidSignature:
        raise ValueError("License signature is invalid.")


# ── Core validation ───────────────────────────────────────────────────────────

def _read_local_shop_id() -> str | None:
    """
    Return the shop_id stored in the local config (config.json).
    Returns None if the config is absent or has no shop_id — validation
    skips the binding check in that case (first activation on a fresh install).
    """
    here = Path(__file__).resolve().parent.parent
    config_path = here / "config.json"
    try:
        with open(config_path) as f:
            cfg = json.load(f)
        return cfg.get("shop_id") or None
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def load_and_validate(license_path: Path | None = None) -> LicenseInfo:
    """
    Load license.lic from disk and validate it.
    Returns a LicenseInfo for every outcome — never raises.
    """
    path = license_path or _license_path()

    if not path.exists():
        return LicenseInfo(status=LicenseStatus.MISSING, error="No license file found.")

    try:
        with open(path) as f:
            doc = json.load(f)
    except Exception as exc:
        return LicenseInfo(status=LicenseStatus.INVALID, error=f"Cannot read license: {exc}")

    try:
        if doc.get("version") != 1:
            raise ValueError(f"Unknown license version: {doc.get('version')}")

        payload   = doc["payload"]
        signature = doc["signature"]
        _verify_payload_signature(payload, signature)

        # Shop binding: reject a license issued for a different shop.
        # Skipped on a fresh install that has no config.json yet (first activation).
        local_shop_id = _read_local_shop_id()
        if local_shop_id and payload["shop_id"] != local_shop_id:
            raise ValueError(
                f"This license was issued for shop '{payload['shop_id']}', "
                f"not this installation ('{local_shop_id}')."
            )

        expires = date.fromisoformat(payload["expires_at"])
        today   = datetime.now(timezone.utc).date()
        delta   = (expires - today).days

        if delta >= 0:
            status = LicenseStatus.VALID
        elif delta >= -GRACE_PERIOD_DAYS:
            status = LicenseStatus.GRACE
        else:
            status = LicenseStatus.EXPIRED

        return LicenseInfo(
            status      = status,
            license_id  = payload["license_id"],
            shop_id     = payload["shop_id"],
            shop_name   = payload["shop_name"],
            licensee    = payload["licensee"],
            issued_at   = payload["issued_at"],
            expires_at  = payload["expires_at"],
            tier        = LicenseTier(payload.get("tier", "standard")),
            max_users   = int(payload.get("max_users", 1)),
            features    = list(payload.get("features", [])),
            days_left   = delta,
        )

    except Exception as exc:
        return LicenseInfo(status=LicenseStatus.INVALID, error=str(exc))


def install_license_from_string(raw: str, license_path: Path | None = None) -> LicenseInfo:
    """
    Parse and validate a license JSON string, then save it to disk.
    Returns the validated LicenseInfo on success; raises ValueError on failure.
    Used by the activation UI when the user pastes a license key or drops a .lic file.
    """
    try:
        doc = json.loads(raw)
    except Exception:
        raise ValueError("Not valid JSON — please paste the full contents of your license.lic file.")

    # Validate before saving — never write an invalid license to disk
    path = license_path or _license_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    # Write to a temp path first so the existing license isn't overwritten on failure
    tmp = path.with_suffix(".lic.tmp")
    with open(tmp, "w") as f:
        json.dump(doc, f, indent=2)

    info = load_and_validate(tmp)
    if info.status == LicenseStatus.INVALID:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"License validation failed: {info.error}")

    tmp.replace(path)
    return info


# ── Cached state (single process) ────────────────────────────────────────────

_cached_license: LicenseInfo | None = None


def get_license(force_reload: bool = False) -> LicenseInfo:
    """Return the cached license, loading from disk on first call."""
    global _cached_license
    if _cached_license is None or force_reload:
        _cached_license = load_and_validate()
    return _cached_license

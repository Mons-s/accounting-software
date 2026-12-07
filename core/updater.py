"""
core/updater.py — Auto-update logic for BIVAULT desktop app.

Security model
--------------
1. The manifest (latest.json) is signed with an Ed25519 private key that
   never leaves the developer's machine. The matching public key is embedded
   here. An attacker who compromises GitHub or performs a MITM cannot forge
   a valid signature without the private key.

2. Both the manifest URL and the installer download URL are validated:
   - must be HTTPS
   - host must be in ALLOWED_UPDATE_HOSTS

3. SHA256 of the downloaded installer is verified against the value in the
   signed manifest, so the manifest signature covers the hash.

4. On Windows the Authenticode publisher is checked before launch.

Releasing an update
-------------------
  1. Build the new installer.
  2. python scripts/sign_manifest.py releases/latest.json  (uses offline key)
  3. Push latest.json to GitHub. The signature field is now in the file.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

from packaging.version import Version

# ── Security constants ────────────────────────────────────────────────────────

# Ed25519 public key (base64-encoded raw 32 bytes).
# Generated once with scripts/gen_update_key.py — the private key stays offline.
# Replace this placeholder with the real key before shipping.
UPDATE_PUBLIC_KEY_B64 = os.environ.get(
    "BIVAULT_UPDATE_PUBLIC_KEY",
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",  # placeholder — replace before release
)

# Only these hosts are allowed as sources for the manifest and installer.
ALLOWED_UPDATE_HOSTS = {
    "raw.githubusercontent.com",
    "github.com",
    "objects.githubusercontent.com",
    "releases.githubusercontent.com",
}

MANIFEST_URL = os.environ.get(
    "BIVAULT_UPDATE_MANIFEST_URL",
    "https://raw.githubusercontent.com/Mons-s/accounting-software/master/releases/latest.json",
)


# ── URL validation ────────────────────────────────────────────────────────────

def _require_safe_url(url: str) -> None:
    """Raise ValueError if the URL is not HTTPS from an allowed host."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Update URL must use HTTPS, got: {parsed.scheme}://")
    host = parsed.hostname or ""
    if host not in ALLOWED_UPDATE_HOSTS:
        raise ValueError(f"Update URL host '{host}' is not in the allowlist.")


# ── Ed25519 manifest signature verification ───────────────────────────────────

def _verify_manifest_signature(manifest_bytes: bytes, signature_b64: str) -> None:
    """
    Verify the Ed25519 signature on the raw manifest bytes.
    Raises ValueError if the signature is invalid or the key is a placeholder.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.exceptions import InvalidSignature

    pub_key_bytes = base64.b64decode(UPDATE_PUBLIC_KEY_B64)
    if pub_key_bytes == b"\x00" * 32:
        raise ValueError(
            "Update public key is not configured — cannot verify manifest signature."
        )

    public_key = Ed25519PublicKey.from_public_bytes(pub_key_bytes)
    signature  = base64.b64decode(signature_b64)
    try:
        public_key.verify(signature, manifest_bytes)
    except InvalidSignature:
        raise ValueError("Manifest signature verification failed — refusing update.")


# ── Authenticode check (Windows only) ────────────────────────────────────────

def _check_authenticode(path: str, expected_publisher: str = "Moncy") -> None:
    """
    Verify the Windows Authenticode signature and publisher of the installer.
    Raises ValueError if unsigned or signed by an unexpected publisher.
    Skipped on non-Windows platforms.
    """
    if sys.platform != "win32":
        return
    result = subprocess.run(
        ["powershell", "-NonInteractive", "-Command",
         f"(Get-AuthenticodeSignature '{path}').Status"],
        capture_output=True, text=True, timeout=15,
    )
    status = result.stdout.strip()
    if status != "Valid":
        raise ValueError(f"Installer Authenticode signature status: '{status}' (expected Valid).")

    result2 = subprocess.run(
        ["powershell", "-NonInteractive", "-Command",
         f"(Get-AuthenticodeSignature '{path}').SignerCertificate.Subject"],
        capture_output=True, text=True, timeout=15,
    )
    subject = result2.stdout.strip()
    if expected_publisher.lower() not in subject.lower():
        raise ValueError(
            f"Installer publisher '{subject}' does not match expected '{expected_publisher}'."
        )


# ── Data types ────────────────────────────────────────────────────────────────

@dataclass
class UpdateInfo:
    current_version: str
    latest_version: str
    download_url: str
    sha256: str
    release_notes: str
    update_available: bool


_cached_result: UpdateInfo | None = None
_check_lock = threading.Lock()


# ── Core logic ────────────────────────────────────────────────────────────────

def _read_local_version() -> str:
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    version_file = os.path.join(here, "VERSION")
    try:
        with open(version_file) as f:
            return f.read().strip()
    except FileNotFoundError:
        return "0.0.0"


def check_for_update(timeout: int = 10) -> UpdateInfo:
    """
    Fetch and verify the remote manifest, compare with local VERSION.
    Raises on network error or signature failure — caller handles gracefully.
    """
    global _cached_result
    with _check_lock:
        if _cached_result is not None:
            return _cached_result

        _require_safe_url(MANIFEST_URL)

        req = urllib.request.Request(
            MANIFEST_URL,
            headers={"User-Agent": "BIVAULT-Updater/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            manifest_bytes = resp.read()

        manifest = json.loads(manifest_bytes.decode())

        # Verify Ed25519 signature. The manifest JSON contains a "signature"
        # field; we verify over the bytes with that field removed so the
        # canonical signed payload is deterministic.
        signature_b64 = manifest.pop("signature", None)
        if signature_b64:
            # Re-serialise without the signature field for verification
            canonical = json.dumps(
                {k: manifest[k] for k in sorted(manifest)},
                separators=(",", ":"),
            ).encode()
            _verify_manifest_signature(canonical, signature_b64)
        else:
            # No signature present — refuse unless running in dev mode
            if os.environ.get("BIVAULT_ALLOW_UNSIGNED_MANIFEST") != "1":
                raise ValueError(
                    "Manifest has no signature. Set BIVAULT_ALLOW_UNSIGNED_MANIFEST=1 "
                    "only in development."
                )

        download_url = manifest["url"]
        _require_safe_url(download_url)

        current = _read_local_version()
        latest  = manifest["version"]
        result = UpdateInfo(
            current_version  = current,
            latest_version   = latest,
            download_url     = download_url,
            sha256           = manifest["sha256"],
            release_notes    = manifest.get("release_notes", ""),
            update_available = Version(latest) > Version(current),
        )
        _cached_result = result
        return result


def invalidate_cache() -> None:
    global _cached_result
    with _check_lock:
        _cached_result = None


def download_installer(update: UpdateInfo, progress_callback=None) -> str:
    """
    Download the installer; verify SHA256. Returns local temp path.
    Raises ValueError on hash mismatch or URL validation failure.
    """
    _require_safe_url(update.download_url)

    suffix = ".exe" if sys.platform == "win32" else ".pkg"
    fd, path = tempfile.mkstemp(prefix="bivault_update_", suffix=suffix)
    os.close(fd)

    req = urllib.request.Request(
        update.download_url,
        headers={"User-Agent": "BIVAULT-Updater/1.0"},
    )
    hasher = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=120) as resp:
        total = int(resp.headers.get("Content-Length", 0))
        downloaded = 0
        with open(path, "wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
                hasher.update(chunk)
                downloaded += len(chunk)
                if progress_callback:
                    progress_callback(downloaded, total)

    actual = hasher.hexdigest()
    if actual.lower() != update.sha256.lower():
        os.unlink(path)
        raise ValueError(f"SHA256 mismatch: expected {update.sha256}, got {actual}")

    return path


def launch_installer_and_exit(installer_path: str) -> None:
    """
    Verify Authenticode, then launch the NSIS installer silently.
    This function never returns — the process exits after spawning the installer.
    """
    _check_authenticode(installer_path)

    if sys.platform == "win32":
        subprocess.Popen(
            [installer_path, "/S"],
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        )
    else:
        subprocess.Popen([installer_path])

    import time; time.sleep(1)
    os._exit(0)  # os._exit avoids atexit handlers that could block shutdown


# ── Background startup check ──────────────────────────────────────────────────

def start_background_check() -> None:
    """Call once at app startup — non-blocking."""
    def _run():
        try:
            check_for_update()
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()

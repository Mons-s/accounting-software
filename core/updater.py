"""
core/updater.py — Auto-update logic for BIVAULT desktop app.

Flow:
  1. On startup, background thread calls check_for_update().
  2. If a newer version exists, the FastAPI /update/check endpoint
     returns the new version info to the React frontend.
  3. User clicks "Update Now" → frontend calls /update/download.
  4. This module downloads the installer, verifies SHA256, then
     calls /update/install which runs it silently and exits the app.

The update manifest is a JSON file hosted at MANIFEST_URL.
Publish a new release by updating that file + uploading the .exe.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import threading
import urllib.request
from dataclasses import dataclass
from packaging.version import Version

# ── Configuration ──────────────────────────────────────────────────────────────

MANIFEST_URL = os.environ.get(
    "BIVAULT_UPDATE_MANIFEST_URL",
    "https://raw.githubusercontent.com/Mons-s/accounting-software/master/releases/latest.json",
)

# ── State shared between background check and API layer ───────────────────────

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
    """Return the app's current version string from the VERSION file."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    version_file = os.path.join(here, "VERSION")
    try:
        with open(version_file) as f:
            return f.read().strip()
    except FileNotFoundError:
        return "0.0.0"


def check_for_update(timeout: int = 10) -> UpdateInfo:
    """
    Fetch the remote manifest and compare with the local VERSION.
    Returns UpdateInfo. Caches the result — safe to call repeatedly.
    Raises on network error (caller should handle gracefully).
    """
    global _cached_result
    with _check_lock:
        if _cached_result is not None:
            return _cached_result

        import json
        req = urllib.request.Request(
            MANIFEST_URL,
            headers={"User-Agent": "BIVAULT-Updater/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            manifest = json.loads(resp.read().decode())

        current = _read_local_version()
        latest  = manifest["version"]
        result = UpdateInfo(
            current_version  = current,
            latest_version   = latest,
            download_url     = manifest["url"],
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
    Download the installer to a temp file. Returns the local path.
    progress_callback(bytes_so_far, total_bytes) is optional.
    Verifies SHA256 after download; raises ValueError if mismatch.
    """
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

    actual_sha256 = hasher.hexdigest()
    if actual_sha256.lower() != update.sha256.lower():
        os.unlink(path)
        raise ValueError(
            f"SHA256 mismatch: expected {update.sha256}, got {actual_sha256}"
        )

    return path


def launch_installer_and_exit(installer_path: str) -> None:
    """
    Launch the installer silently (/S flag for NSIS) then exit this process.
    The installer replaces the app files and can optionally restart the app.
    """
    if sys.platform == "win32":
        # NSIS silent install — no UAC prompt if the user has write access
        subprocess.Popen(
            [installer_path, "/S"],
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        )
    else:
        subprocess.Popen([installer_path])

    # Give the installer a moment to start before this process exits
    import time; time.sleep(1)
    sys.exit(0)


# ── Background startup check ──────────────────────────────────────────────────

def start_background_check() -> None:
    """Call this once at app startup — non-blocking."""
    def _run():
        try:
            check_for_update()
        except Exception:
            pass  # network unavailable — silently skip

    threading.Thread(target=_run, daemon=True).start()

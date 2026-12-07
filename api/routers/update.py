"""
api/routers/update.py — Auto-update endpoints.

Security notes
--------------
- This router is only mounted in local/desktop mode (never cloud).
- All mutating endpoints require the X-BIVAULT-LOCAL-TOKEN header.
  The token is a cryptographically random secret generated at process
  startup, shared with the PyWebView shell via get_local_token().
  Custom headers force a CORS preflight, so browsers enforce CORS before
  any cross-origin page can reach these endpoints.
- POST /install requires explicit user confirmation (confirmed=true).

Endpoints
---------
GET  /update/check       → version info
POST /update/download    → starts background download
GET  /update/progress    → 0-100 progress
POST /update/install     → launch installer + exit (requires confirmed=true)
"""

from __future__ import annotations

import os
import secrets
import threading
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException

from core.updater import (
    UpdateInfo,
    check_for_update,
    download_installer,
    invalidate_cache,
    launch_installer_and_exit,
    start_background_check,
)

router = APIRouter(prefix="/update", tags=["update"])

# ── Per-launch secret token ───────────────────────────────────────────────────
# Generated once when this module is imported (i.e. at process startup).
# The PyWebView shell reads this via get_local_token() and injects it into
# the React app as window.__BIVAULT_LOCAL_TOKEN__ before loading the page.

_LOCAL_TOKEN = secrets.token_hex(32)


def get_local_token() -> str:
    """Return the per-launch secret. Call from the PyWebView startup code."""
    return _LOCAL_TOKEN


def _verify_token(token: str | None) -> None:
    """Raise 403 if the token is missing or wrong."""
    if not token or not secrets.compare_digest(token, _LOCAL_TOKEN):
        raise HTTPException(status_code=403, detail="Invalid or missing local token.")


# ── In-memory download state ──────────────────────────────────────────────────

_download_state: dict[str, Any] = {
    "status": "idle",        # idle | downloading | ready | error
    "progress": 0,           # 0-100
    "installer_path": None,
    "error": None,
}
_download_lock = threading.Lock()


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/check")
async def get_update_check(
    force: bool = False,
    x_bivault_local_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_token(x_bivault_local_token)
    if force:
        invalidate_cache()
    try:
        info: UpdateInfo = check_for_update()
        return {
            "update_available": info.update_available,
            "current_version":  info.current_version,
            "latest_version":   info.latest_version,
            "release_notes":    info.release_notes,
        }
    except Exception as exc:
        return {
            "update_available": False,
            "current_version":  None,
            "latest_version":   None,
            "release_notes":    "",
            "error":            str(exc),
        }


@router.post("/download")
async def start_download(
    background_tasks: BackgroundTasks,
    x_bivault_local_token: str | None = Header(default=None),
) -> dict[str, str]:
    _verify_token(x_bivault_local_token)

    with _download_lock:
        if _download_state["status"] == "downloading":
            return {"status": "already_downloading"}
        _download_state.update({"status": "downloading", "progress": 0,
                                 "installer_path": None, "error": None})

    try:
        info = check_for_update()
    except Exception as exc:
        with _download_lock:
            _download_state.update({"status": "error", "error": str(exc)})
        raise HTTPException(status_code=503, detail="Cannot reach update server")

    if not info.update_available:
        with _download_lock:
            _download_state["status"] = "idle"
        return {"status": "no_update"}

    def _do_download():
        def _progress(done: int, total: int) -> None:
            if total:
                with _download_lock:
                    _download_state["progress"] = int(done * 100 / total)

        try:
            path = download_installer(info, progress_callback=_progress)
            with _download_lock:
                _download_state.update({"status": "ready",
                                         "installer_path": path,
                                         "progress": 100})
        except Exception as exc:
            with _download_lock:
                _download_state.update({"status": "error", "error": str(exc)})

    background_tasks.add_task(_do_download)
    return {"status": "started"}


@router.get("/progress")
async def get_download_progress(
    x_bivault_local_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_token(x_bivault_local_token)
    with _download_lock:
        return {
            "status":   _download_state["status"],
            "progress": _download_state["progress"],
            "error":    _download_state["error"],
        }


@router.post("/install")
async def install_update(
    confirmed: bool = False,
    x_bivault_local_token: str | None = Header(default=None),
) -> dict[str, str]:
    """
    Launch the downloaded installer and exit.
    Requires confirmed=true (explicit user confirmation in the UI)
    plus the local token header.
    """
    _verify_token(x_bivault_local_token)

    if not confirmed:
        raise HTTPException(
            status_code=400,
            detail="Pass confirmed=true to confirm you want to install the update.",
        )

    with _download_lock:
        if _download_state["status"] != "ready":
            raise HTTPException(
                status_code=409,
                detail=f"Installer not ready (status={_download_state['status']})",
            )
        path = _download_state["installer_path"]

    # Spawn installer in a thread; the process will exit inside launch_installer_and_exit.
    # The client will see the connection drop — it should handle that gracefully.
    threading.Thread(
        target=lambda: launch_installer_and_exit(path),
        daemon=True,
    ).start()
    return {"status": "installing"}

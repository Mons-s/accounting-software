"""
api/routers/update.py — Auto-update endpoints.

GET  /update/check      → version info + whether an update is available
POST /update/download   → starts background download, returns task id
GET  /update/progress   → download progress (0-100)
POST /update/install    → launches installer and exits the app
"""

from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException

from core.updater import (
    UpdateInfo,
    check_for_update,
    download_installer,
    invalidate_cache,
    launch_installer_and_exit,
    start_background_check,
)

router = APIRouter(prefix="/update", tags=["update"])

# ── In-memory download state (single-process, single-install) ─────────────────

_download_state: dict[str, Any] = {
    "status": "idle",      # idle | downloading | ready | error
    "progress": 0,         # 0-100
    "installer_path": None,
    "error": None,
}
_download_lock = threading.Lock()


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/check")
async def get_update_check(force: bool = False) -> dict[str, Any]:
    """
    Returns current and latest version.
    Pass ?force=true to bypass the cache and re-fetch the manifest.
    """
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
        # Network unavailable — not an error from the app's perspective
        return {
            "update_available": False,
            "current_version":  None,
            "latest_version":   None,
            "release_notes":    "",
            "error":            str(exc),
        }


@router.post("/download")
async def start_download(background_tasks: BackgroundTasks) -> dict[str, str]:
    """Kick off a background download of the latest installer."""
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
                pct = int(done * 100 / total)
                with _download_lock:
                    _download_state["progress"] = pct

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
async def get_download_progress() -> dict[str, Any]:
    """Poll this while /download is running."""
    with _download_lock:
        return {
            "status":   _download_state["status"],
            "progress": _download_state["progress"],
            "error":    _download_state["error"],
        }


@router.post("/install")
async def install_update() -> dict[str, str]:
    """
    Launch the downloaded installer and exit the app process.
    The installer replaces the binaries; the app restarts automatically.
    Call this only after /progress returns status=ready.
    """
    with _download_lock:
        if _download_state["status"] != "ready":
            raise HTTPException(
                status_code=409,
                detail=f"Installer not ready (status={_download_state['status']})",
            )
        path = _download_state["installer_path"]

    # FastAPI will never send this response — the process exits first.
    # The client should handle the connection drop gracefully.
    threading.Thread(
        target=lambda: launch_installer_and_exit(path),
        daemon=True,
    ).start()
    return {"status": "installing"}

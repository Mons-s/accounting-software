"""
desktop.py — BIVAULT Desktop Shell (PyWebView + FastAPI)

Launches the FastAPI server in a background thread, waits for it to
be ready, then opens a native window via PyWebView / Edge WebView2.

Usage:
    python desktop.py              # production: serves built React app
    set BIVAULT_DEV=1 && python desktop.py  # dev: opens Vite at :5173

Requirements (in addition to requirements-api.txt):
    pip install -r requirements-desktop.txt
"""
from __future__ import annotations

import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

# ── Stable per-installation JWT secret ────────────────────────────────────────
# Stored in ~/.bivault/jwt_secret so sessions survive app restarts.
_SECRET_DIR  = Path.home() / ".bivault"
_SECRET_FILE = _SECRET_DIR / "jwt_secret"
try:
    if _SECRET_FILE.exists():
        _jwt_secret = _SECRET_FILE.read_text().strip()
    else:
        # Create directory owner-only (0o700); on Windows, %USERPROFILE% ACLs
        # already restrict access — the mode flag is advisory there.
        _SECRET_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            os.chmod(_SECRET_DIR, 0o700)
        except (NotImplementedError, OSError):
            pass

        _jwt_secret = os.urandom(32).hex()

        # Write with O_CREAT | O_EXCL so another process can't race us,
        # and open with mode 0o600 (owner read/write only).
        try:
            _fd = os.open(str(_SECRET_FILE), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(_fd, "w") as _f:
                _f.write(_jwt_secret)
        except (NotImplementedError, AttributeError, OSError):
            # Windows: O_EXCL may not be available via all Python builds;
            # fall back to write_text — the file is in a per-user profile path.
            _SECRET_FILE.write_text(_jwt_secret)

    os.environ.setdefault("BIVAULT_JWT_SECRET", _jwt_secret)
except OSError:
    pass  # fall back to per-process random secret

# ── Server port ────────────────────────────────────────────────────────────────
_PORT = int(os.environ.get("BIVAULT_PORT", "8765"))

# ── Dev mode: use Vite dev server instead of built dist ───────────────────────
_DEV_MODE = os.environ.get("BIVAULT_DEV", "0") == "1"
_DIST     = Path(__file__).parent / "frontend" / "dist"


# ── FastAPI server thread ──────────────────────────────────────────────────────
def _run_server() -> None:
    import uvicorn
    from api.main import app as _app
    uvicorn.run(
        _app,
        host="127.0.0.1",
        port=_PORT,
        log_level="warning",
        access_log=False,
    )


def _wait_ready(timeout: int = 20) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(
                f"http://127.0.0.1:{_PORT}/health", timeout=1
            )
            return True
        except Exception:
            time.sleep(0.3)
    return False


# ── Entry point ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    _server = threading.Thread(target=_run_server, daemon=True)
    _server.start()

    print("Starting BIVAULT…", flush=True)
    if not _wait_ready():
        print(
            f"[desktop] FastAPI did not start on port {_PORT} within 20 s.",
            file=sys.stderr,
        )
        sys.exit(1)

    if _DEV_MODE or not _DIST.exists():
        _url = "http://localhost:5173"
        print(f"[desktop] Dev mode → {_url}")
    else:
        _url = f"http://127.0.0.1:{_PORT}"
        print(f"[desktop] Production → {_url}")

    import webview  # type: ignore[import-untyped]

    _window = webview.create_window(
        title="BIVAULT",
        url=_url,
        width=1400,
        height=820,
        min_size=(1024, 600),
        text_select=False,
        zoomable=True,
    )
    webview.start(debug=_DEV_MODE)

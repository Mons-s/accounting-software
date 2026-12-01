"""
Background update checker for Bivault.
Checks a version.json file in Supabase Storage at startup.

Setup (one-time, in Supabase dashboard):
  1. Storage → New bucket → name: "updates" → Public: ON
  2. Upload a file named "version.json" with content:
     {"version": "1.0.1", "url": "https://bivault.in/download"}
  3. When you release a new build, update version.json — that's it.

Usage (already wired in main.py):
  auto_updater.check_in_background(callback)
"""
import threading

APP_VERSION = "1.0.0"

# Public Supabase Storage URL — no auth needed to read this file
_SUPABASE_PROJECT_REF = "fxrkulyjyutzsuwdwwsf"
_VERSION_URL = (
    f"https://{_SUPABASE_PROJECT_REF}.supabase.co"
    f"/storage/v1/object/public/updates/version.json"
)


def check_in_background(notify_callback=None) -> None:
    """
    Start a daemon thread to check for updates silently.
    If a newer version is found, notify_callback(latest_version, download_url) is called
    from the background thread — use `root.after(0, ...)` if updating UI from it.
    """
    t = threading.Thread(
        target=_check, args=(notify_callback,), daemon=True, name="update-check"
    )
    t.start()


def _check(notify_callback) -> None:
    try:
        import requests
        resp = requests.get(_VERSION_URL, timeout=8)
        if resp.status_code != 200:
            return
        data = resp.json()
        latest = str(data.get("version", "")).strip()
        url = str(data.get("url", "")).strip()
        if latest and _is_newer(latest, APP_VERSION):
            if notify_callback:
                notify_callback(latest, url)
    except Exception:
        pass  # network unavailable or bucket not set up yet — silent skip


def _is_newer(latest: str, current: str) -> bool:
    try:
        def to_tuple(v: str):
            return tuple(int(x) for x in v.lstrip("v").split("."))
        return to_tuple(latest) > to_tuple(current)
    except Exception:
        return False

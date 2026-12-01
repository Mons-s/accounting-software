"""
Global crash handler for Bivault.
Writes unhandled exceptions to crash_report.log and shows a support dialog.
Install once at startup: crash_handler.install()
"""
import os
import sys
import traceback
from datetime import datetime

if getattr(sys, "frozen", False):
    _base = os.environ.get("LOCALAPPDATA") or os.path.dirname(sys.executable)
    _APP_DIR = os.path.join(_base, "Bivault")
    os.makedirs(_APP_DIR, exist_ok=True)
else:
    _APP_DIR = os.path.dirname(os.path.abspath(__file__))

CRASH_LOG = os.path.join(_APP_DIR, "crash_report.log")
_MAX_LOG_BYTES = 512 * 1024  # rotate at 512 KB so the file never grows unbounded


def _rotate_if_large():
    try:
        if os.path.exists(CRASH_LOG) and os.path.getsize(CRASH_LOG) > _MAX_LOG_BYTES:
            old = CRASH_LOG + ".old"
            if os.path.exists(old):
                os.remove(old)
            os.rename(CRASH_LOG, old)
    except Exception:
        pass


def _write_crash(exc_type, exc_value, exc_tb, app_version: str = ""):
    _rotate_if_large()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    ver_tag = f"  v{app_version}" if app_version else ""
    entry = f"\n{'=' * 60}\n{timestamp}{ver_tag}\n{tb_text}"
    try:
        with open(CRASH_LOG, "a", encoding="utf-8") as f:
            f.write(entry)
    except Exception:
        pass


def _show_dialog(exc_type, exc_value):
    try:
        import tkinter as _tk
        from tkinter import messagebox as _mb
        root = _tk.Tk()
        root.withdraw()
        _mb.showerror(
            "Bivault — Unexpected Error",
            f"Something went wrong and Bivault needs to close.\n\n"
            f"A crash report has been saved to:\n{CRASH_LOG}\n\n"
            f"Please send this file to Bivault support so we can fix the issue.\n\n"
            f"Error: {exc_type.__name__}: {exc_value}",
        )
        root.destroy()
    except Exception:
        pass


def _handle(exc_type, exc_value, exc_tb):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_tb)
        return
    # Import app_version lazily so this module has no hard dependencies
    try:
        from auto_updater import APP_VERSION
    except Exception:
        APP_VERSION = ""
    _write_crash(exc_type, exc_value, exc_tb, APP_VERSION)
    _show_dialog(exc_type, exc_value)


def install():
    """Register the global crash handler. Call once before mainloop."""
    sys.excepthook = _handle

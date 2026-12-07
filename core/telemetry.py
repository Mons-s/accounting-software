"""
core/telemetry.py — Error reporting via Sentry for BIVAULT.

What gets reported
------------------
- Unhandled Python exceptions (stack trace, line number, local variables)
- FastAPI request errors (route, status code — NOT request body)
- SQLAlchemy errors
- App version, shop_id (UUID only), license tier

What is explicitly NEVER sent
------------------------------
- Customer names, phone numbers, addresses
- Invoice amounts, product names, prices
- Any value from invoice_items, clients, vendors, products tables
- Passwords, tokens, API keys

Usage
-----
Call init_telemetry() once at process startup (api/main.py lifespan).
The Sentry DSN is a write-only URL — it can submit errors but cannot
read your project data, so it is safe to embed in the binary.

To get your DSN: https://sentry.io → New Project → Python
Then set BIVAULT_SENTRY_DSN or replace the constant below.
"""

from __future__ import annotations

import os
import sys
from typing import Any

# ── DSN ───────────────────────────────────────────────────────────────────────
# Replace this with your real Sentry DSN before shipping.
# In dev, override with the BIVAULT_SENTRY_DSN environment variable.

_SENTRY_DSN = "https://examplePublicKey@o0.ingest.sentry.io/0"  # replace

if not getattr(sys, "frozen", False):
    _SENTRY_DSN = os.environ.get("BIVAULT_SENTRY_DSN", _SENTRY_DSN)

# Set to False to disable reporting (e.g. for on-premise clients who opt out).
TELEMETRY_ENABLED = os.environ.get("BIVAULT_TELEMETRY", "1") == "1"

# ── PII scrubber (allowlist approach) ────────────────────────────────────────
# We drop everything that could contain data values and keep only structural
# information (file paths, line numbers, function names, exception types).
# An allowlist is safer than a denylist: new columns or variable names
# cannot accidentally leak through.

# Breadcrumb categories that carry no user data and are safe to keep.
_SAFE_CRUMB_CATEGORIES = {"navigation", "ui.click", "lifecycle"}


def _scrub_frames(frames: list[dict]) -> None:
    """Drop local variables from every stack frame."""
    for frame in frames:
        frame["vars"] = {}


def _scrub_event(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    """
    Sentry before_send hook — allowlist scrubber.

    Keeps: exception type, file path, function name, line number.
    Drops: all local variables, exception messages, breadcrumb data/messages,
           request body/headers/cookies/query_string/env, URL query params,
           log entry text, extra context, thread frames.
    """
    # ── Top-level fields that can carry log message text or arbitrary extras ──
    event.pop("logentry", None)
    event.pop("message",  None)
    event.pop("extra",    None)

    # ── Exception values ──────────────────────────────────────────────────────
    for exc in event.get("exception", {}).get("values", []):
        # Keep the exception TYPE (e.g. "ValueError") but drop the message,
        # which may contain SQL fragments or customer data.
        exc["value"] = exc.get("type", "Error")
        _scrub_frames(exc.get("stacktrace", {}).get("frames", []))

    # ── Thread stack traces (also carry local variables) ──────────────────────
    for thread in event.get("threads", {}).get("values", []):
        _scrub_frames(thread.get("stacktrace", {}).get("frames", []))

    # ── Breadcrumbs ──────────────────────────────────────────────────────────
    scrubbed_crumbs = []
    for crumb in event.get("breadcrumbs", {}).get("values", []):
        category = crumb.get("category", "")
        # Drop SQL query breadcrumbs and anything with unknown category
        if category not in _SAFE_CRUMB_CATEGORIES:
            continue
        # Keep category + level only; drop message and data payload
        scrubbed_crumbs.append({"category": category, "level": crumb.get("level", "info")})
    if "breadcrumbs" in event:
        event["breadcrumbs"]["values"] = scrubbed_crumbs

    # ── Request ───────────────────────────────────────────────────────────────
    req = event.get("request")
    if req:
        for key in ("data", "cookies", "headers", "query_string", "env"):
            req.pop(key, None)
        # Strip query params from the URL itself
        if "url" in req:
            req["url"] = req["url"].split("?", 1)[0]

    return event


def _scrub_transaction(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    """
    Sentry before_send_transaction hook.

    Performance transactions are separate from error events and not filtered by
    before_send. Span descriptions can contain raw SQL or URLs; data dicts can
    contain query params or response bodies. Strip them all.
    """
    event.pop("extra", None)

    for span in event.get("spans", []):
        span.pop("description", None)
        span.pop("data",        None)

    # Also scrub the root transaction span
    event.pop("description", None)

    req = event.get("request")
    if req:
        for key in ("data", "cookies", "headers", "query_string", "env"):
            req.pop(key, None)
        if "url" in req:
            req["url"] = req["url"].split("?", 1)[0]

    return event


# ── Initialisation ────────────────────────────────────────────────────────────

def init_telemetry(
    version: str,
    shop_id: str = "unknown",
    license_tier: str = "unknown",
) -> None:
    """
    Initialise Sentry. Call once from api/main.py lifespan.
    Safe to call when sentry-sdk is not installed — degrades gracefully.
    """
    if not TELEMETRY_ENABLED:
        return

    if not _SENTRY_DSN or "examplePublicKey" in _SENTRY_DSN:
        # DSN is still the placeholder — skip silently
        return

    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.logging import LoggingIntegration
        import logging

        sentry_sdk.init(
            dsn=_SENTRY_DSN,
            release=f"bivault@{version}",
            environment="production" if getattr(sys, "frozen", False) else "development",
            integrations=[
                FastApiIntegration(transaction_style="endpoint"),
                # SqlalchemyIntegration intentionally omitted — it records full
                # SQL queries as breadcrumbs which may contain customer data.
                LoggingIntegration(level=logging.WARNING, event_level=logging.ERROR),
            ],
            traces_sample_rate=0.1,
            send_default_pii=False,
            # Belt-and-suspenders: SDK-level local variable capture disabled
            # in addition to our before_send scrubber clearing frame vars.
            include_local_variables=False,
            before_send=_scrub_event,
            before_send_transaction=_scrub_transaction,
        )

        # Tag every event with the shop and license context (UUIDs only — no names)
        with sentry_sdk.configure_scope() as scope:
            scope.set_tag("shop_id",      shop_id)
            scope.set_tag("license_tier", license_tier)
            scope.set_tag("platform",     sys.platform)

    except ImportError:
        pass  # sentry-sdk not installed — silent no-op


def capture_exception(exc: BaseException) -> None:
    """Manually report a caught exception (e.g. in a background thread)."""
    if not TELEMETRY_ENABLED:
        return
    try:
        import sentry_sdk
        sentry_sdk.capture_exception(exc)
    except ImportError:
        pass


def set_user_context(user_id: str, role: str) -> None:
    """
    Set the current user on the Sentry scope.
    Only the internal user UUID and role are sent — never the user's name.
    """
    try:
        import sentry_sdk
        sentry_sdk.set_user({"id": user_id, "role": role})
    except ImportError:
        pass


def clear_user_context() -> None:
    try:
        import sentry_sdk
        sentry_sdk.set_user(None)
    except ImportError:
        pass

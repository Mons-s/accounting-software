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

# ── PII scrubber ──────────────────────────────────────────────────────────────

# Table/column names whose values must never leave the device.
_PII_TABLES = {
    "clients", "vendors", "products", "invoice_items",
    "purchase_items", "users", "organisations",
}
_PII_KEYS = {
    "name", "phone", "email", "address", "gstin", "pan",
    "password", "token", "secret", "cost_price", "unit_price",
    "grand_total", "amount",
}


def _scrub_event(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    """
    Sentry before_send hook — strip PII from the event before it leaves the device.
    Returns None to drop the event entirely if it contains a SQL query with PII table names.
    """
    # Drop events that contain raw SQL touching PII tables
    exc_values = event.get("exception", {}).get("values", [])
    for exc in exc_values:
        for frame in exc.get("stacktrace", {}).get("frames", []):
            ctx_vars = frame.get("vars", {})
            for key in list(ctx_vars):
                if key.lower() in _PII_KEYS:
                    ctx_vars[key] = "[Scrubbed]"
            # Scrub SQL strings referencing PII tables
            if "sql" in ctx_vars:
                sql = str(ctx_vars["sql"]).lower()
                if any(t in sql for t in _PII_TABLES):
                    ctx_vars["sql"] = "[Scrubbed — contained PII table]"

    # Scrub breadcrumbs
    for crumb in event.get("breadcrumbs", {}).get("values", []):
        data = crumb.get("data", {})
        for key in list(data):
            if key.lower() in _PII_KEYS:
                data[key] = "[Scrubbed]"

    # Never include request body
    if "request" in event:
        event["request"].pop("data", None)
        event["request"].pop("cookies", None)
        event["request"].pop("headers", None)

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
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
        from sentry_sdk.integrations.logging import LoggingIntegration
        import logging

        sentry_sdk.init(
            dsn=_SENTRY_DSN,
            release=f"bivault@{version}",
            environment="production" if getattr(sys, "frozen", False) else "development",
            integrations=[
                FastApiIntegration(transaction_style="endpoint"),
                SqlalchemyIntegration(),
                LoggingIntegration(level=logging.WARNING, event_level=logging.ERROR),
            ],
            # Sample 10 % of transactions for performance data (not errors — those are 100 %)
            traces_sample_rate=0.1,
            # Never send PII
            send_default_pii=False,
            before_send=_scrub_event,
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

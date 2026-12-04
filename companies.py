"""Multi-company registry — stores list of companies and active selection in companies.json."""
import json
import os
import sys
import uuid
from datetime import date

if getattr(sys, "frozen", False):
    _base = os.environ.get("LOCALAPPDATA") or os.path.dirname(sys.executable)
    _app_dir = os.path.join(_base, "Bivault")
    os.makedirs(_app_dir, exist_ok=True)
else:
    _app_dir = os.path.dirname(os.path.abspath(__file__))

_REGISTRY = os.path.join(_app_dir, "companies.json")


def _load() -> dict:
    if os.path.exists(_REGISTRY):
        try:
            with open(_REGISTRY, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"companies": [], "active_id": ""}


def _save(reg: dict) -> None:
    with open(_REGISTRY, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=2)


def list_companies() -> list:
    return _load()["companies"]


def get_active_id() -> str:
    return _load().get("active_id", "")


def get_active_company():
    reg = _load()
    for c in reg["companies"]:
        if c["id"] == reg.get("active_id"):
            return c
    return reg["companies"][0] if reg["companies"] else None


def set_active_company(company_id: str) -> None:
    reg = _load()
    reg["active_id"] = company_id
    _save(reg)


def add_company(name: str) -> dict:
    reg = _load()
    cid = str(uuid.uuid4())[:8]
    db_path = os.path.join(_app_dir, f"accounting_{cid}.db")
    company = {
        "id": cid,
        "name": name.strip(),
        "db_path": db_path,
        "created": str(date.today()),
    }
    reg["companies"].append(company)
    _save(reg)
    return company


def rename_company(company_id: str, new_name: str) -> None:
    reg = _load()
    for c in reg["companies"]:
        if c["id"] == company_id:
            c["name"] = new_name.strip()
    _save(reg)


def remove_company(company_id: str) -> None:
    reg = _load()
    reg["companies"] = [c for c in reg["companies"] if c["id"] != company_id]
    if reg.get("active_id") == company_id:
        reg["active_id"] = reg["companies"][0]["id"] if reg["companies"] else ""
    _save(reg)


def ensure_default() -> dict:
    """On first run (no companies.json), register the existing accounting.db as Default Company."""
    reg = _load()
    if reg["companies"]:
        return get_active_company()
    # Migrate existing database as default company
    existing_db = os.path.join(_app_dir, "accounting.db")
    company = {
        "id": "default",
        "name": "Default Company",
        "db_path": existing_db,
        "created": str(date.today()),
    }
    reg["companies"].append(company)
    reg["active_id"] = "default"
    _save(reg)
    return company


def apply_active() -> dict:
    """
    Ensure a default company exists, then point db_connection at the active company's DB file.
    Returns the active company dict.
    """
    import db_connection
    company = ensure_default()
    if company:
        db_connection.set_sqlite_path(company["db_path"])
    return company

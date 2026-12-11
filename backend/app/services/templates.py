"""Template packs: templates/<id>/manifest.json (+ optional template.html / style.css).
Adding a template = adding a folder. There is deliberately no template editor."""
import json
import os
import re
from functools import lru_cache

from flask import current_app

ORDER = ["invoice", "quote", "delivery-note", "proforma", "credit-note"]
TYPE_TO_ID = {"INVOICE": "invoice", "QUOTE": "quote", "DELIVERY NOTE": "delivery-note",
              "PROFORMA": "proforma", "CREDIT NOTE": "credit-note"}
ID_TO_TYPE = {v: k for k, v in TYPE_TO_ID.items()}
DEFAULT_FEATURES = dict(show_prices=True, show_totals=True, show_bank=True, show_vat=True, show_quote_ref=True,
                        show_po=True, show_due_date=True, show_service_date=True, show_tracking=False,
                        show_delivery=False, show_signature=False)


def _dir():
    return current_app.config["TEMPLATES_DIR"]


def sanitise_id(i: str) -> str:
    return re.sub(r"[^a-z0-9\-]", "", (i or "").lower())


def id_for_type(t: str) -> str:
    return TYPE_TO_ID.get((t or "").strip().upper(), "invoice")


def type_for_id(i: str) -> str:
    return ID_TO_TYPE.get(i, i.upper().replace("-", " "))


def _load_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            m = json.load(f)
        return m if isinstance(m, dict) else None
    except (OSError, ValueError):
        return None


def get(tid: str):
    tid = sanitise_id(tid)
    m = _load_file(os.path.join(_dir(), tid, "manifest.json")) if tid else None
    if m is None:
        return None
    m["features"] = {**DEFAULT_FEATURES, **m.get("features", {})}
    m.setdefault("id", tid)
    m["type"] = type_for_id(tid)
    return m


def all_templates():
    out, seen = [], set()
    for tid in ORDER:
        m = get(tid)
        if m:
            out.append(m)
            seen.add(tid)
    for name in sorted(os.listdir(_dir())):
        if name.startswith("_") or name in seen or not os.path.isfile(os.path.join(_dir(), name, "manifest.json")):
            continue
        m = get(name)
        if m:
            out.append(m)
    return out


def features_for_type(t):
    m = get(id_for_type(t))
    return {**DEFAULT_FEATURES, **(m or {}).get("features", {})}


def defaults_for_type(t):
    m = get(id_for_type(t))
    return (m or {}).get("defaults", {})


def prefix_for_type(t: str) -> str:
    m = get(id_for_type(t))
    if m and (m.get("numbering") or {}).get("prefix"):
        return m["numbering"]["prefix"]
    clean = re.sub(r"[^A-Z]", "", (t or "").strip().upper())
    return clean[:3] or "DOC"


def read_text(tid: str, name: str, fallback_base=True):
    folder_id = "_base" if tid == "_base" else sanitise_id(tid)     # sanitise_id() would strip the underscore
    for folder in (folder_id, "_base") if fallback_base else (folder_id,):
        p = os.path.join(_dir(), folder, name)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                return f.read()
    return None

"""Demo mode (portfolio): no login, fictional data, safe to expose publicly.

Enabled with DEMO_MODE=1. Everybody acts as the demo user, account/security actions are refused, writes are
capped per table, and the data is re-seeded every DEMO_RESET_MINUTES (lazily, on the first request after the delay).
Every name, address, IBAN and e-mail below is fictional (example domains, zero-filled bank numbers).
"""
import json
import os
import threading
from datetime import date, datetime, timedelta, timezone

from flask import current_app, jsonify, request
from sqlalchemy import text

from . import crypto
from .extensions import db

DEMO_EMAIL = "demo@example.com"

ISSUER = {
    "name": "Lumen Studio SARL", "address": "12 Rue des Lilas", "city": "75011 Paris — France",
    "email": "hello@lumen-studio.example",
    "legal": "SARL — Share capital: 10 000,00 €\nRCS Paris 000 000 000\nVAT# FR00 000000000", "logo_base64": "",
}
BANK = {
    "label": "Bank Details EUR - Demo Bank, France", "beneficiary": "LUMEN STUDIO SARL",
    "bank_name": "DEMO BANK", "bank_address": "1 Avenue de l'Exemple, 75001 Paris, France",
    "iban": "FR76 0000 0000 0000 0000 0000 000", "bic": "DEMOFRPP",
}
FOOTER_CONTACT = "If you have any questions, please contact us.\n• hello@lumen-studio.example"

CUSTOMERS = [
    dict(name="Orbit Labs GmbH", address="Torstraße 100", city="10119 Berlin — Germany", contact="Anna Weber",
         phone="+49 30 0000 0000", vat="DE000000000"),
    dict(name="Maple & Co", address="8 Quai Saint-Antoine", city="69002 Lyon — France", contact="Julien Moreau",
         phone="+33 4 00 00 00 00", vat="FR00 000000001"),
    dict(name="Café Sunrise SAS", address="22 Rue de la Paix", city="13001 Marseille — France", contact="Sofia Marchetti",
         phone="+33 4 00 00 00 01", vat="FR00 000000002"),
    dict(name="Verdant Foods", address="5 Cours du Chapeau Rouge", city="33000 Bordeaux — France", contact="Hugo Lambert",
         phone="+33 5 00 00 00 00", vat="FR00 000000003"),
    dict(name="Atlas Robotics", address="3 Allée Jean Jaurès", city="31000 Toulouse — France", contact="Camille Roux",
         phone="+33 5 00 00 00 01", vat="FR00 000000004"),
    dict(name="Northgate Travel Ltd", address="14 Market Street", city="Manchester M1 1PW — United Kingdom",
         contact="Oliver Hughes", phone="+44 161 000 0000", vat="GB000000000"),
]

# reference, title, unit, price, description
ITEMS = [
    ("WEB-001", "Website design (5 pages)", "package", 2400, "Responsive design, 5 pages, two revision rounds."),
    ("WEB-002", "Website development", "day", 520, "Front-end and back-end development, per day."),
    ("BRD-001", "Brand identity pack", "package", 1800, "Logo, colour palette, typography, brand guidelines."),
    ("BRD-002", "Logo design", "package", 650, "Three concepts, vector files included."),
    ("UX-001", "UX workshop", "half-day", 480, "Facilitated workshop with stakeholders and user journeys."),
    ("SEO-001", "SEO audit", "package", 750, "Technical and content audit with a prioritised action plan."),
    ("CPY-001", "Copywriting", "page", 120, "Web copy per page, proofread."),
    ("PHO-001", "Photo shoot", "half-day", 420, "On-site shoot, 20 retouched pictures."),
    ("HOS-001", "Hosting & maintenance", "year", 360, "Managed hosting, backups, security updates."),
    ("RET-001", "Monthly retainer", "month", 900, "Up to 8 hours of support and small changes per month."),
    ("API-001", "API integration", "day", 560, "Integration with third-party services."),
    ("TRN-001", "Team training", "session", 650, "On-site training session for up to 8 people."),
]
PRICE = {r[0]: r for r in ITEMS}


def line(ref, qty, price=None, note=None):
    r = PRICE[ref]
    return {"reference": ref, "name": r[1], "description": note if note is not None else r[4],
            "unit_price": float(r[3] if price is None else price), "qty": qty, "is_free": False}


def _doc(base, type_, number, d, customer, items, status, **extra):
    c = customer
    doc = dict(base)
    doc.update(type=type_, number=number, date=d.isoformat(), customer=dict(c), items=items, **extra)
    return doc, status


def _documents(today: date):
    from .services import data as D
    out = []

    def mk(type_, days_ago, cust, items, status, prefix_n, **extra):
        d = today - timedelta(days=days_ago)
        base = D.default_document(type_)
        base["currency"], base["currency_symbol"] = "EUR", "€"
        prefix = {"INVOICE": "INV", "QUOTE": "QUO", "PROFORMA": "PRO", "CREDIT NOTE": "CN", "DELIVERY NOTE": "DN"}[type_]
        number = f"{prefix}-{d:%Y%m%d}-{prefix_n}"
        extra.setdefault("due_date", (d + timedelta(days=30)).isoformat())
        out.append(_doc(base, type_, number, d, CUSTOMERS[cust], items, status, **extra))

    mk("INVOICE", 82, 1, [line("BRD-001", 1), line("BRD-002", 1)], "paid", 1, vat_rate=20, amount_paid=3394.0,
       show_amount_paid=True, notes="Thank you — paid by bank transfer.")
    mk("INVOICE", 64, 0, [line("WEB-001", 1), line("CPY-001", 5)], "paid", 1, vat_rate=19, amount_paid=3570.0,
       show_amount_paid=True, po_number="PO-2290")
    mk("INVOICE", 47, 2, [line("PHO-001", 2), line("CPY-001", 3)], "paid", 1, vat_rate=20, amount_paid=1440.0,
       show_amount_paid=True)
    mk("INVOICE", 33, 3, [line("SEO-001", 1), line("UX-001", 2)], "final", 1, vat_rate=20,
       notes="Payment due within 30 days.")
    mk("INVOICE", 21, 4, [line("API-001", 6), line("HOS-001", 1)], "final", 1, vat_rate=20, po_number="AR-2026-114")
    mk("INVOICE", 9, 1, [line("RET-001", 3)], "draft", 1, vat_rate=20,
       service_date_start=(today - timedelta(days=100)).isoformat(), service_date_end=(today - timedelta(days=10)).isoformat())
    mk("INVOICE", 3, 5, [line("WEB-002", 8), line("TRN-001", 1, note="Remote training, 2 hours.")], "draft", 1,
       vat_rate=0, vat_mention="VAT not applicable — reverse charge (export outside France).")
    mk("QUOTE", 40, 4, [line("WEB-001", 1, price=2800), line("API-001", 4)], "final", 1, vat_rate=20,
       due_date=(today + timedelta(days=5)).isoformat())
    mk("QUOTE", 12, 2, [line("BRD-001", 1), line("PHO-001", 1)], "draft", 1, vat_rate=20)
    mk("PROFORMA", 26, 5, [line("API-001", 5), line("TRN-001", 2)], "final", 1, vat_rate=0)
    mk("CREDIT NOTE", 18, 0, [line("CPY-001", -2, note="Two pages removed from scope")], "final", 1, vat_rate=19)
    mk("DELIVERY NOTE", 15, 3, [line("PHO-001", 1, note="Printed photo book, 30 pages")], "final", 1,
       tracking="1Z999AA10123456784", carrier="DHL Express",
       delivery_address="Verdant Foods — Warehouse B\n5 Cours du Chapeau Rouge, 33000 Bordeaux",
       estimated_delivery=(today - timedelta(days=13)).isoformat(), po_number="VF-0412")
    return out


NOTES = [
    ("", "Welcome to the demo", "This is a portfolio demo of DocEditor: create invoices, quotes, proformas, credit notes and "
     "delivery notes with a live A4 preview. Everything here is fictional and resets automatically.", "[]"),
    ("", "Ideas", "• Try the *Paste JSON* button — it accepts documents generated by an AI assistant.\n"
     "• Duplicate a document, or convert the draft quote into an invoice.\n• Download the PDF from the editor.", "[]"),
]

_lock = threading.Lock()
_state = {"last": None}


def _wipe():
    from .models import AppLog, Customer, Document, DocumentNumber, Item, Note
    for m in (Document, DocumentNumber, Customer, Item, Note, AppLog):
        db.session.query(m).delete()
    db.session.commit()


def seed():
    """(Re)create the demo user and fictional data."""
    from .models import Customer, Document, DocumentNumber, Item, Note, User
    from .services import accounts, data as D
    ensure_schema()
    _wipe()
    if not User.query.filter_by(email=DEMO_EMAIL).first():
        db.session.add(User(name="Demo User", email=DEMO_EMAIL,
                            password_hash=accounts.hash_password(os.urandom(18).hex())))
        db.session.commit()
    for c in CUSTOMERS:
        D.create_customer(c)
    for ref, title, unit, price, desc in ITEMS:
        D.create_item({"reference": ref, "title": title, "unit": unit, "price": price, "description": desc})
    today = date.today()
    counters = {}
    for doc, status in _documents(today):
        row = D.create_document(doc, status)
        pfx, key, n = row.number.split("-")[0], row.number.split("-")[1], int(row.number.split("-")[2])
        counters[(pfx, key)] = max(n, counters.get((pfx, key), 0))
    for (pfx, key), n in counters.items():
        db.session.add(DocumentNumber(prefix=pfx, date_key=key, counter=n))
    uid = User.query.filter_by(email=DEMO_EMAIL).first().id
    for url, title, body, images in NOTES:
        db.session.add(Note(user_id=uid, url=url, title=title, body=body, images=images))
    db.session.commit()
    _state["last"] = datetime.now(timezone.utc)


def ensure_schema():
    if db.engine.dialect.name == "sqlite":
        db.session.execute(text("PRAGMA journal_mode=WAL"))
        db.create_all()
        db.session.commit()


def is_seeded() -> bool:
    from .models import User
    try:
        return User.query.first() is not None
    except Exception:
        db.session.rollback()
        return False


def info() -> dict:
    minutes = current_app.config["DEMO_RESET_MINUTES"]
    last = _state["last"]
    nxt = (last + timedelta(minutes=minutes)).isoformat() if last and minutes else None
    return {"enabled": True, "reset_minutes": minutes, "next_reset": nxt}


BLOCKED = ("/api/v1/profile", "/api/v1/auth/forgot", "/api/v1/auth/reset", "/api/v1/auth/login",
           "/api/v1/auth/2fa", "/api/v1/settings/import")
CAPPED = {"/api/v1/documents": "Document", "/api/v1/customers": "Customer", "/api/v1/items": "Item", "/api/v1/notes": "Note"}


def _refuse(msg, status=403, code="demo_disabled"):
    r = jsonify({"ok": False, "error": msg, "code": code})
    r.status_code = status
    return r


def init_app(app):
    with app.app_context():
        ensure_schema()
        if not is_seeded():
            seed()
        else:
            _state["last"] = datetime.now(timezone.utc)

    @app.before_request
    def _demo_gate():
        p = request.path
        if not p.startswith("/api/"):
            return None
        minutes = app.config["DEMO_RESET_MINUTES"]
        last = _state["last"]
        if minutes and last and datetime.now(timezone.utc) - last > timedelta(minutes=minutes) and _lock.acquire(blocking=False):
            try:
                seed()
            finally:
                _lock.release()
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return None
        if p.startswith(BLOCKED) or p.endswith("/email"):
            return _refuse("This action is disabled in the public demo.")
        model = CAPPED.get(p.rstrip("/"))
        if model and request.method == "POST":
            from . import models
            if db.session.query(getattr(models, model)).count() >= app.config["DEMO_MAX_ROWS"]:
                return _refuse("Demo limit reached — the data resets automatically.", 429, "demo_limit")
        return None

"""Documents, customers, items: persistence, numbering, upsert, duplicate, convert, bulk import."""
import json
import re
from datetime import date as _date, datetime

from sqlalchemy import text

from .. import crypto, util
from ..extensions import db
from ..models import Customer, Document, Item
from ..util import ApiError, now
from . import templates as tpl

STATUSES = ("draft", "final", "paid")
CUSTOMER_FIELDS = ("name", "address", "city", "contact", "phone", "vat")


def _s(v):
    return "" if v is None else str(v).strip()


def valid_date(v):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", _s(v))
    if not m:
        return None
    try:
        return _date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None


def valid_datetime(v):
    v = _s(v)
    if not v:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(v[:19], fmt)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(v).replace(tzinfo=None)
    except ValueError:
        return None


def iso(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else None


# ── documents ────────────────────────────────────────────────
def doc_data(row: Document) -> dict:
    try:
        d = json.loads(crypto.decrypt(row.data) or "{}")
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def doc_summary(row: Document) -> dict:
    return dict(id=row.id, type=row.type, number=row.number, date=row.date.isoformat(), status=row.status,
                template_id=row.template_id, customer=crypto.decrypt(row.customer),
                created_at=iso(row.created_at), updated_at=iso(row.updated_at))


def doc_full(row: Document) -> dict:
    return {**doc_summary(row), "data": doc_data(row)}


def list_documents(q="", type_="", status="", date_from="", date_to=""):
    qry = Document.query
    if type_:
        qry = qry.filter(Document.type == type_)
    if status in STATUSES:
        qry = qry.filter(Document.status == status)
    df, dt = valid_date(date_from), valid_date(date_to)
    if df and re.match(r"^\d{4}-\d{2}-\d{2}$", date_from):
        qry = qry.filter(Document.date >= df)
    if dt and re.match(r"^\d{4}-\d{2}-\d{2}$", date_to):
        qry = qry.filter(Document.date <= dt)
    rows = qry.order_by(Document.date.desc(), Document.updated_at.desc()).all()
    out = [doc_summary(r) for r in rows]   # customer is encrypted: search in Python
    if q:
        ql = q.lower()
        out = [d for d in out if ql in d["number"].lower() or ql in d["customer"].lower()]
    return out


def get_document(doc_id: int) -> Document:
    row = db.session.get(Document, doc_id)
    if not row:
        raise ApiError("Document not found", 404, "not_found")
    return row


def _fill(row: Document, data: dict, status=None):
    row.type = _s(data.get("type") or "INVOICE").upper()[:50]
    row.number = _s(data.get("number"))[:100]
    row.date = valid_date(data.get("date")) or _date.today()
    row.template_id = tpl.id_for_type(row.type)
    cust = _s((data.get("customer") or {}).get("name") if isinstance(data.get("customer"), dict) else "")
    row.customer = crypto.encrypt(cust)
    row.data = crypto.encrypt(json.dumps(data, ensure_ascii=False))
    if status in STATUSES:
        row.status = status


def create_document(data: dict, status="draft") -> Document:
    row = Document()
    row.status = "draft"
    _fill(row, data, status)
    db.session.add(row)
    upsert_customer(data.get("customer"))
    db.session.commit()
    return row


def update_document(doc_id: int, data: dict, status=None) -> Document:
    row = get_document(doc_id)
    _fill(row, data, status)
    upsert_customer(data.get("customer"))
    db.session.commit()
    return row


def delete_document(doc_id: int):
    db.session.delete(get_document(doc_id))
    db.session.commit()


def duplicate_document(doc_id: int) -> Document:
    src = get_document(doc_id)
    data = doc_data(src)
    data["number"] = (data.get("number") or src.number) + "-COPY"
    return create_document(data, "draft")


def convert_quote(doc_id: int, force=False) -> Document:
    q = get_document(doc_id)
    if q.type != "QUOTE":
        raise ApiError("Only a quote can be converted to an invoice", 422, "not_a_quote")
    if not force and q.number:
        existing = [r.number for r in Document.query.filter_by(type="INVOICE").all()
                    if doc_data(r).get("quote_ref") == q.number]
        if existing:
            raise ApiError("This quote was already converted", 409, "already_converted", invoices=existing)
    data = doc_data(q)
    number = next_number("INVOICE")["number"]
    data.update(type="INVOICE", number=number, date=_date.today().isoformat(), due_date="", quote_ref=q.number,
                po_number=str(data.get("po_number") or ""), tracking="", amount_paid=0, show_amount_paid=False,
                template_id="invoice")
    return create_document(data, "draft")


# ── numbering: PREFIX-YYYYMMDD-N, atomic ─────────────────────
def next_number(type_: str) -> dict:
    from sqlalchemy.exc import OperationalError
    for attempt in range(6):          # concurrent first-of-the-day seeding can deadlock: retry
        try:
            return _next_number(type_)
        except OperationalError as e:
            db.session.rollback()
            if attempt == 5 or not e.orig.args or e.orig.args[0] not in (1213, 1205, "database is locked"):
                raise
            import time, random
            time.sleep(random.uniform(0.01, 0.05))


def _next_number(type_: str) -> dict:
    prefix, key = tpl.prefix_for_type(type_), _date.today().strftime("%Y%m%d")
    if db.engine.dialect.name == "sqlite":          # demo mode: SQLite serialises writers, so plain SQL is atomic
        db.session.execute(text("INSERT OR IGNORE INTO document_numbers (prefix, date_key, counter) VALUES (:p, :d, 0)"),
                           {"p": prefix, "d": key})
        db.session.execute(text("UPDATE document_numbers SET counter = counter + 1 WHERE prefix = :p AND date_key = :d"),
                           {"p": prefix, "d": key})
        counter = int(db.session.execute(text("SELECT counter FROM document_numbers WHERE prefix = :p AND date_key = :d"),
                                          {"p": prefix, "d": key}).scalar())
        db.session.commit()
        return {"number": f"{prefix}-{key}-{counter}", "prefix": prefix, "counter": counter}
    # NB: do not rely on INSERT..ON DUPLICATE + LAST_INSERT_ID(): on the INSERT path MySQL returns the row's
    # AUTO_INCREMENT id instead (the first number of a new day would be wrong). Seed the row, then bump atomically.
    db.session.execute(text("INSERT IGNORE INTO document_numbers (prefix, date_key, counter) VALUES (:p, :d, 0)"),
                       {"p": prefix, "d": key})
    db.session.execute(text("UPDATE document_numbers SET counter = LAST_INSERT_ID(counter + 1) "
                            "WHERE prefix = :p AND date_key = :d"), {"p": prefix, "d": key})
    counter = int(db.session.execute(text("SELECT LAST_INSERT_ID()")).scalar())
    db.session.commit()
    return {"number": f"{prefix}-{key}-{counter}", "prefix": prefix, "counter": counter}


def peek_number(type_: str) -> dict:
    prefix, key = tpl.prefix_for_type(type_), _date.today().strftime("%Y%m%d")
    cur = db.session.execute(text("SELECT counter FROM document_numbers WHERE prefix=:p AND date_key=:d"),
                             {"p": prefix, "d": key}).scalar()
    c = int(cur) + 1 if cur is not None else 1
    return {"number": f"{prefix}-{key}-{c}", "prefix": prefix, "counter": c}


def default_document(type_="INVOICE") -> dict:
    type_ = _s(type_ or "INVOICE").upper()
    td = tpl.defaults_for_type(type_)
    doc = {
        "type": type_, "template_id": tpl.id_for_type(type_), "number": "", "date": _date.today().isoformat(),
        "due_date": "", "service_date_start": "", "service_date_end": "", "po_number": "", "quote_ref": "",
        "tracking": "", "delivery_address": "", "carrier": "", "estimated_delivery": "", "received_by": "",
        "issuer": {"name": "NOVOCIB SAS", "address": "BD de Chatillon, Quai Jean Voisin",
                   "city": "62200 Boulogne-sur-Mer — France", "email": "lbalakireva@novocib.com",
                   "legal": "SAS, société par actions simplifiée — Share capital: 260 158,00 €\n"
                            "EORI# FR48237937700047\nVAT# FR90 482 379 377", "logo_base64": ""},
        "customer": {k: "" for k in CUSTOMER_FIELDS},
        "currency": "EUR", "currency_symbol": "€", "items": [], "vat_rate": 0, "amount_paid": 0,
        "show_amount_paid": False, "balance_label": td.get("balance_label", "TOTAL DUE"),
        "vat_mention": td.get("vat_mention", ""),
        "notes": "", "terms": td.get("terms", "PAYMENT IMMEDIATE UPON RECEIPT, by credit card or wire transfer."),
        "bank": {"label": "Bank Details EUR - Banque Populaire, France", "beneficiary": "SAS NOVOCIB",
                 "bank_name": "BANQUE POPULAIRE AUVERGNE RHÔNE ALPES (BPAURA)",
                 "bank_address": "215 Avenue Jean Jaurès, 69007 Lyon, France",
                 "iban": "FR76 1680 7004 0081 0876 0421 151", "bic": "CCBPFRPPGRE"},
        "footer_thanks": "Thank you for your business!",
        "footer_contact": "If you have any questions, please contact us.\n• lbalakireva@novocib.com",
    }
    from flask import current_app
    if current_app.config.get("DEMO_MODE"):
        from .. import demo
        doc["issuer"], doc["bank"] = demo.ISSUER, demo.BANK
        doc["footer_contact"] = demo.FOOTER_CONTACT
    return doc


# ── customers (every text column encrypted) ──────────────────
def cust_dict(c: Customer) -> dict:
    return {"id": c.id, **{k: crypto.decrypt(getattr(c, k)) for k in CUSTOMER_FIELDS},
            "created_at": iso(c.created_at), "updated_at": iso(c.updated_at)}


def _all_customers():
    return [(c, cust_dict(c)) for c in Customer.query.order_by(Customer.id).all()]


def find_customer_by_name(name: str):
    n = name.lower()
    for c, d in _all_customers():
        if d["name"].lower() == n:
            return c
    return None


def list_customers(q=""):
    out = [d for _, d in _all_customers()]
    if q:
        ql = q.lower()
        out = [d for d in out if ql in d["name"].lower() or ql in d["city"].lower() or ql in d["contact"].lower()]
    return sorted(out, key=lambda d: d["name"].lower())


def _cust_input(src) -> dict:
    src = src if isinstance(src, dict) else {}
    return {k: _s(src.get(k)) for k in CUSTOMER_FIELDS}


def _set_cust(c: Customer, vals: dict):
    for k in CUSTOMER_FIELDS:
        setattr(c, k, crypto.encrypt(vals[k]))


def create_customer(src) -> Customer:
    v = _cust_input(src)
    if not v["name"]:
        raise ApiError("Name is required", 422, "validation")
    c = Customer()
    _set_cust(c, v)
    db.session.add(c)
    db.session.commit()
    return c


def update_customer(cid: int, src) -> Customer:
    c = db.session.get(Customer, cid)
    if not c:
        raise ApiError("Customer not found", 404, "not_found")
    v = _cust_input(src)
    if not v["name"]:
        raise ApiError("Name is required", 422, "validation")
    _set_cust(c, v)
    db.session.commit()
    return c


def upsert_customer(src):
    """Called on every document save: create the customer if new, refresh its details otherwise."""
    v = _cust_input(src)
    if not v["name"]:
        return
    c = find_customer_by_name(v["name"])
    if c is None:
        c = Customer()
        db.session.add(c)
    _set_cust(c, v)


def delete_row(model, rid):
    row = db.session.get(model, rid)
    if not row:
        raise ApiError("Not found", 404, "not_found")
    db.session.delete(row)
    db.session.commit()


# ── items ────────────────────────────────────────────────────
def item_dict(i: Item) -> dict:
    return {"id": i.id, "reference": i.reference, "title": i.title, "unit": i.unit, "price": float(i.price),
            "description": i.description, "created_at": iso(i.created_at), "updated_at": iso(i.updated_at)}


def list_items(q=""):
    qry = Item.query
    if q:
        like = f"%{q}%"
        qry = qry.filter(Item.reference.like(like) | Item.title.like(like) | Item.description.like(like))
    return [item_dict(i) for i in qry.order_by(Item.title).all()]


def _item_input(src) -> dict:
    src = src if isinstance(src, dict) else {}
    try:
        price = round(float(src.get("price") or 0), 2)
    except (TypeError, ValueError):
        raise ApiError("Price must be a number", 422, "validation")
    return {"reference": _s(src.get("reference"))[:100], "title": _s(src.get("title"))[:255],
            "unit": _s(src.get("unit"))[:100], "price": price, "description": _s(src.get("description"))}


def _need_item(v):
    if not v["reference"]:
        raise ApiError("Reference is required", 422, "validation")
    if not v["title"]:
        raise ApiError("Title is required", 422, "validation")


def create_item(src) -> Item:
    v = _item_input(src)
    _need_item(v)
    i = Item(**v)
    db.session.add(i)
    db.session.commit()
    return i


def update_item(iid: int, src) -> Item:
    i = db.session.get(Item, iid)
    if not i:
        raise ApiError("Item not found", 404, "not_found")
    v = _item_input(src)
    _need_item(v)
    for k, val in v.items():
        setattr(i, k, val)
    db.session.commit()
    return i


# ── bulk import (idempotent) ─────────────────────────────────
def _res():
    return {"imported": 0, "skipped": 0, "failed": 0, "errors": []}


def import_documents(entries) -> dict:
    res = _res()
    for n, e in enumerate(entries, 1):
        label = f"#{n}"
        try:
            if not isinstance(e, dict):
                raise ValueError("not an object")
            data = e["data"] if isinstance(e.get("data"), dict) else dict(e)
            if not any(k in data for k in ("items", "customer", "type")):
                raise ValueError("not a document")
            type_ = _s(data.get("type") or "INVOICE").upper() or "INVOICE"
            number = _s(data.get("number"))
            label = f"{type_} {number}" if number else label
            data["type"] = type_
            if data.get("service_date") and not data.get("service_date_start"):
                data["service_date_start"] = data["service_date"]
            data.pop("service_date", None)
            for k in ("service_date_start", "service_date_end", "po_number"):
                data.setdefault(k, "")
            if number and Document.query.filter_by(type=type_, number=number).first():
                res["skipped"] += 1
                continue
            created = valid_datetime(e.get("created_at")) or now()
            updated = valid_datetime(e.get("updated_at")) or created
            st = e.get("status") if e.get("status") in STATUSES else "draft"
            d = valid_date(data.get("date")) or created.date()
            data["date"] = d.isoformat()
            row = Document(created_at=created, updated_at=updated)
            _fill(row, data, st)
            db.session.add(row)
            cust = data.get("customer") if isinstance(data.get("customer"), dict) else {}
            if _s(cust.get("name")) and not find_customer_by_name(_s(cust["name"])):
                c = Customer()
                _set_cust(c, _cust_input(cust))
                db.session.add(c)
            db.session.commit()
            res["imported"] += 1
        except Exception as ex:  # one bad entry never aborts the batch
            db.session.rollback()
            res["failed"] += 1
            res["errors"].append(f"{label}: {ex}")
    return res


def import_customers(rows) -> dict:
    res = _res()
    for n, r in enumerate(rows, 1):
        name = _s(r.get("name")) if isinstance(r, dict) else ""
        try:
            if not name:
                raise ValueError("name is required")
            if find_customer_by_name(name):
                res["skipped"] += 1
                continue
            create_customer(r)
            res["imported"] += 1
        except Exception as ex:
            db.session.rollback()
            res["failed"] += 1
            res["errors"].append(f"{name or '#%d' % n}: {ex}")
    return res


def import_items(rows) -> dict:
    res = _res()
    for n, r in enumerate(rows, 1):
        ref = _s(r.get("reference")) if isinstance(r, dict) else ""
        try:
            if not isinstance(r, dict):
                raise ValueError("not an object")
            if Item.query.filter(db.func.lower(Item.reference) == ref.lower()).first():
                res["skipped"] += 1
                continue
            r = dict(r)
            try:
                float(r.get("price"))
            except (TypeError, ValueError):
                r["price"] = 0
            create_item(r)
            res["imported"] += 1
        except Exception as ex:
            db.session.rollback()
            res["failed"] += 1
            res["errors"].append(f"{ref or '#%d' % n}: {ex}")
    return res

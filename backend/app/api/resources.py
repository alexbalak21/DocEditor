import base64
import glob
import json
import os
import re
from datetime import datetime

import nacl.exceptions
import nacl.secret
import nacl.utils
from flask import Blueprint, Response, current_app, g, jsonify, request

from .. import auth, crypto, mailer, util
from ..extensions import db
from ..models import Customer, Document, Item, Note
from ..services import data as svc
from ..services import rendering, templates as tpl
from ..util import ApiError, body

bp = Blueprint("resources", __name__, url_prefix="/api/v1")
MAX_DOCS, MAX_ROWS = 200, 500


@bp.before_request
def _guard():
    if request.endpoint and request.endpoint != "resources.health" and request.method != "OPTIONS":
        return auth.login_required(lambda: None)()


@bp.get("/health")
def health():
    return jsonify({"ok": True, "pdf": rendering.pdf_available()})


# ── documents ────────────────────────────────────────────────
@bp.get("/documents")
def documents():
    a = request.args
    return jsonify({"documents": svc.list_documents(a.get("q", "").strip(), a.get("type", ""), a.get("status", ""),
                                                   a.get("from", ""), a.get("to", ""))})


@bp.get("/documents/default")
def doc_default():
    return jsonify({"data": svc.default_document(request.args.get("type", "INVOICE"))})


@bp.get("/documents/export")
def doc_export():
    rows = Document.query.order_by(Document.created_at, Document.id).all()
    docs = [{"id": r.id, "status": r.status, "created_at": svc.iso(r.created_at), "updated_at": svc.iso(r.updated_at),
             "data": svc.doc_data(r)} for r in rows]
    return jsonify({"format": "doceditor-export", "version": 1, "exported_at": datetime.now().astimezone().isoformat(),
                    "count": len(docs), "documents": docs})


@bp.post("/documents/import")
def doc_import():
    b = request.get_json(silent=True)
    entries = b.get("documents") if isinstance(b, dict) else b
    if not isinstance(entries, list):
        raise ApiError("Send {documents: [...]}", 422, "validation")
    if len(entries) > MAX_DOCS:
        raise ApiError(f"At most {MAX_DOCS} documents per request.", 413, "too_many")
    res = svc.import_documents(entries)
    util.info("documents.import", **{k: v for k, v in res.items() if k != "errors"})
    return jsonify(res)


@bp.get("/documents/<int:did>")
def doc_get(did):
    return jsonify({"document": svc.doc_full(svc.get_document(did))})


@bp.post("/documents")
def doc_create():
    b = body()
    data = b.get("data") if isinstance(b.get("data"), dict) else svc.default_document(b.get("type", "INVOICE"))
    row = svc.create_document(data, b.get("status", "draft"))
    return jsonify({"id": row.id}), 201


@bp.put("/documents/<int:did>")
def doc_update(did):
    b = body()
    if not isinstance(b.get("data"), dict):
        raise ApiError("data is required", 422, "validation")
    row = svc.update_document(did, b["data"], b.get("status"))
    return jsonify({"id": row.id})


@bp.delete("/documents/<int:did>")
def doc_delete(did):
    svc.delete_document(did)
    util.info("document.deleted", uid=g.user.id, id=did)
    return jsonify({"ok": True})


@bp.post("/documents/<int:did>/duplicate")
def doc_dup(did):
    return jsonify({"id": svc.duplicate_document(did).id}), 201


@bp.post("/documents/<int:did>/convert")
def doc_convert(did):
    row = svc.convert_quote(did, bool(body().get("force")))
    return jsonify({"id": row.id, "number": row.number}), 201


# ── numbers ──────────────────────────────────────────────────
@bp.get("/numbers/peek")
def num_peek():
    return jsonify(svc.peek_number(request.args.get("type", "INVOICE")))


@bp.post("/numbers/next")
def num_next():
    t = body().get("type") or request.args.get("type", "INVOICE")
    return jsonify(svc.next_number(t))


# ── templates + render + pdf + email ─────────────────────────
@bp.get("/templates")
def templates():
    return jsonify({"templates": tpl.all_templates()})


@bp.get("/templates/<tid>")
def template(tid):
    m = tpl.get(tid)
    if not m:
        raise ApiError("Template not found", 404, "not_found")
    return jsonify({"template": m, "defaults": svc.default_document(m["type"])})


@bp.post("/render")
def render():
    data = body().get("data")
    if not isinstance(data, dict):
        raise ApiError("data is required", 422, "validation")
    return jsonify({"html": rendering.render_page(data)})


@bp.get("/documents/<int:did>/render")
def doc_render(did):
    html = rendering.render_page(svc.doc_data(svc.get_document(did)))
    return Response(html, mimetype="text/html")


def _pdf_for(did):
    if not rendering.pdf_available():
        raise ApiError("Server-side PDF is not available on this host. Use Print → Save as PDF.", 501, "pdf_unavailable")
    row = svc.get_document(did)
    return row, rendering.render_pdf(svc.doc_data(row))


def _pdf_name(row):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", f"{row.type}-{row.number or row.id}").strip("-") + ".pdf"


@bp.get("/documents/<int:did>/pdf")
def doc_pdf(did):
    row, pdf = _pdf_for(did)
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{_pdf_name(row)}"'})


@bp.post("/documents/<int:did>/email")
def doc_email(did):
    b = body()
    to = str(b.get("to", "")).strip()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", to):
        raise ApiError("Enter a valid recipient address.", 422, "validation")
    row, pdf = _pdf_for(did)
    d = svc.doc_data(row)
    subject = str(b.get("subject") or f"{row.type} {row.number}").strip()[:200]
    msg = str(b.get("message") or "").strip()[:2000]
    issuer = (d.get("issuer") or {}).get("name", "")
    plain = (msg + "\n\n" if msg else "") + f"Please find {row.type} {row.number} attached.\n{issuer}"
    from markupsafe import escape
    html = "<p>" + str(escape(plain)).replace("\n", "<br>") + "</p>"
    try:
        mailer.send(to, "", subject, html, plain, attachments=[(_pdf_name(row), pdf, "application/pdf")])
    except Exception as e:
        util.error("document.email_failed", uid=g.user.id, id=did, error=str(e))
        raise ApiError("The email could not be sent. Check the mail settings.", 502, "mail_failed")
    util.info("document.emailed", uid=g.user.id, id=did, to=to)
    return jsonify({"ok": True})


# ── customers ────────────────────────────────────────────────
@bp.get("/customers")
def customers():
    return jsonify({"customers": svc.list_customers(request.args.get("q", "").strip())})


@bp.get("/customers/export")
def customers_export():
    rows = [{k: c[k] for k in svc.CUSTOMER_FIELDS} for c in svc.list_customers()]
    return jsonify({"format": "doceditor-customers", "version": 1, "count": len(rows), "customers": rows})


@bp.post("/customers/import")
def customers_import():
    b = request.get_json(silent=True)
    rows = b.get("customers") if isinstance(b, dict) else b
    if not isinstance(rows, list):
        raise ApiError("Send {customers: [...]}", 422, "validation")
    if len(rows) > MAX_ROWS:
        raise ApiError(f"At most {MAX_ROWS} customers per request.", 413, "too_many")
    return jsonify(svc.import_customers(rows))


@bp.get("/customers/<int:cid>")
def customer_get(cid):
    c = db.session.get(Customer, cid)
    if not c:
        raise ApiError("Customer not found", 404, "not_found")
    return jsonify({"customer": svc.cust_dict(c)})


@bp.post("/customers")
def customer_create():
    return jsonify({"id": svc.create_customer(body()).id}), 201


@bp.put("/customers/<int:cid>")
def customer_update(cid):
    return jsonify({"id": svc.update_customer(cid, body()).id})


@bp.delete("/customers/<int:cid>")
def customer_delete(cid):
    svc.delete_row(Customer, cid)
    return jsonify({"ok": True})


# ── items ────────────────────────────────────────────────────
@bp.get("/items")
def items():
    return jsonify({"items": svc.list_items(request.args.get("q", "").strip())})


@bp.get("/items/export")
def items_export():
    rows = [{k: i[k] for k in ("reference", "title", "unit", "price", "description")} for i in svc.list_items()]
    return jsonify({"format": "doceditor-items", "version": 1, "count": len(rows), "items": rows})


@bp.post("/items/import")
def items_import():
    b = request.get_json(silent=True)
    rows = b.get("items") if isinstance(b, dict) else b
    if not isinstance(rows, list):
        raise ApiError("Send {items: [...]}", 422, "validation")
    if len(rows) > MAX_ROWS:
        raise ApiError(f"At most {MAX_ROWS} items per request.", 413, "too_many")
    return jsonify(svc.import_items(rows))


@bp.get("/items/<int:iid>")
def item_get(iid):
    i = db.session.get(Item, iid)
    if not i:
        raise ApiError("Item not found", 404, "not_found")
    return jsonify({"item": svc.item_dict(i)})


@bp.post("/items")
def item_create():
    return jsonify({"id": svc.create_item(body()).id}), 201


@bp.put("/items/<int:iid>")
def item_update(iid):
    return jsonify({"id": svc.update_item(iid, body()).id})


@bp.delete("/items/<int:iid>")
def item_delete(iid):
    svc.delete_row(Item, iid)
    return jsonify({"ok": True})


# ── notes ────────────────────────────────────────────────────
def _note_json(n, users=None):
    try:
        imgs = json.loads(n.images or "[]")
    except ValueError:
        imgs = []
    return {"id": n.id, "url": n.url, "title": n.title, "body": n.body, "images": imgs,
            "created_at": svc.iso(n.created_at), "user_id": n.user_id}


@bp.get("/notes")
def notes():
    limit = min(int(request.args.get("limit", 500)), 500)
    return jsonify({"notes": [_note_json(n) for n in Note.query.order_by(Note.created_at.desc(), Note.id.desc()).limit(limit)]})


@bp.post("/notes")
def note_create():
    b = body()
    text = str(b.get("body", "")).strip()
    images = b.get("images") if isinstance(b.get("images"), list) else []
    images = [i for i in images[:10] if isinstance(i, str) and i.startswith("data:image/") and len(i) <= 5 * 1024 * 1024]
    if not text and not images:
        raise ApiError("Note is empty.", 422, "validation")
    n = Note(user_id=g.user.id, url=str(b.get("url", "")).strip()[:500], title=str(b.get("title", "")).strip()[:255],
             body=text, images=json.dumps(images))
    db.session.add(n)
    db.session.commit()
    util.info("note.created", uid=g.user.id, note_id=n.id, images=len(images))
    return jsonify({"id": n.id}), 201


@bp.delete("/notes/<int:nid>")
def note_delete(nid):
    svc.delete_row(Note, nid)
    return jsonify({"ok": True})


# ── logs (daily files, newest first) ─────────────────────────
def _log_files():
    return sorted(glob.glob(os.path.join(current_app.config["LOG_DIR"], "app-*.log")), reverse=True)


def _pick(name):
    for f in _log_files():
        if os.path.basename(f) == os.path.basename(name or ""):
            return f
    return None


@bp.get("/logs")
def logs():
    files = _log_files()
    active = _pick(request.args.get("file")) or (files[0] if files else None)
    lines = []
    if active:
        with open(active, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()[-2000:]
    level, q = request.args.get("level", "").upper(), request.args.get("q", "")
    if level:
        lines = [l for l in lines if f"[{level}]" in l]
    if q:
        lines = [l for l in lines if q.lower() in l.lower()]
    lines.reverse()
    return jsonify({"files": [os.path.basename(f) for f in files], "file": os.path.basename(active) if active else None,
                    "total": len(lines), "per_page": 300, "lines": lines[:300]})


@bp.get("/logs/download")
def logs_download():
    f = _pick(request.args.get("file"))
    if not f:
        raise ApiError("Log file not found.", 404, "not_found")
    with open(f, "rb") as fh:
        return Response(fh.read(), mimetype="text/plain",
                        headers={"Content-Disposition": f'attachment; filename="{os.path.basename(f)}"'})


# ── settings: stats, full export (plain / encrypted), full import ──
def _full_payload():
    docs = [{"id": r.id, "status": r.status, "created_at": svc.iso(r.created_at), "updated_at": svc.iso(r.updated_at),
             "data": svc.doc_data(r)} for r in Document.query.order_by(Document.created_at, Document.id)]
    custs = [{k: c[k] for k in svc.CUSTOMER_FIELDS} for c in svc.list_customers()]
    items = [{k: i[k] for k in ("reference", "title", "unit", "price", "description")} for i in svc.list_items()]
    return {"format": "doceditor-export", "version": 2, "exported_at": datetime.now().astimezone().isoformat(),
            "counts": {"documents": len(docs), "customers": len(custs), "items": len(items)},
            "documents": docs, "customers": custs, "items": items}


@bp.get("/settings/stats")
def settings_stats():
    return jsonify({"documents": Document.query.count(), "customers": Customer.query.count(),
                    "items": Item.query.count(), "notes": Note.query.count(),
                    "pdf": rendering.pdf_available(), "mail_driver": current_app.config["MAIL_DRIVER"]})


@bp.post("/settings/export")
def settings_export():
    p = _full_payload()
    util.info("settings.export.plain", counts=json.dumps(p["counts"]))
    return jsonify(p)


@bp.post("/settings/export/encrypted")
def settings_export_enc():
    pw = str(body().get("passphrase", "")).strip()
    if len(pw) < 4:
        raise ApiError("Encryption passphrase must be at least 4 characters.", 422, "validation")
    nonce = nacl.utils.random(24)
    plain = json.dumps(_full_payload(), ensure_ascii=False, separators=(",", ":")).encode()
    cipher = nacl.secret.SecretBox(crypto.passphrase_key(pw)).encrypt(plain, nonce).ciphertext
    util.info("settings.export.encrypted")
    return jsonify({"format": "doceditor-encrypted", "version": 2, "exported_at": datetime.now().astimezone().isoformat(),
                    "nonce": base64.b64encode(nonce).decode(), "data": base64.b64encode(cipher).decode()})


def _import_payload(p):
    out = {}
    for key, fn, cap in (("documents", svc.import_documents, None), ("customers", svc.import_customers, None),
                         ("items", svc.import_items, None)):
        rows = p.get(key)
        out[key] = fn(rows) if isinstance(rows, list) and rows else {"imported": 0, "skipped": 0, "failed": 0, "errors": []}
    return out


@bp.post("/settings/import")
def settings_import():
    b = body()
    p, pw = b.get("payload"), str(b.get("passphrase", "")).strip()
    if not isinstance(p, dict):
        raise ApiError("No payload provided — send the parsed JSON object.", 422, "validation")
    fmt = p.get("format", "")
    if fmt == "doceditor-encrypted":
        if not pw:
            raise ApiError("This export is encrypted — a passphrase is required.", 422, "passphrase_required")
        try:
            nonce, cipher = base64.b64decode(p["nonce"], validate=True), base64.b64decode(p["data"], validate=True)
            inner = json.loads(nacl.secret.SecretBox(crypto.passphrase_key(pw)).decrypt(cipher, nonce))
        except (KeyError, ValueError):
            raise ApiError("Encrypted export is malformed.", 422, "validation")
        except nacl.exceptions.CryptoError:
            raise ApiError("Decryption failed — wrong passphrase or tampered file.", 422, "decrypt_failed")
        if not isinstance(inner, dict):
            raise ApiError("Decrypted data is not valid JSON.", 422, "validation")
        results = _import_payload(inner)
    elif fmt == "doceditor-export":
        results = _import_payload(p)
    else:
        raise ApiError(f'Unknown export format: "{fmt}".', 422, "validation")
    summary = " · ".join(f"{k.capitalize()}: {r['imported']} imported, {r['skipped']} skipped"
                         + (f", {r['failed']} failed" if r["failed"] else "") for k, r in results.items())
    util.info("settings.import", **{k: r["imported"] for k, r in results.items()})
    return jsonify({"results": results, "summary": summary})

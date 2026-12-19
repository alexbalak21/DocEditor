import json
import re

from flask import Blueprint, Response, g, jsonify, request

from .. import auth as A, mailer, util
from ..models import Customer, Item
from ..services import data as D, rendering as R, templates as T
from ..util import ApiError, body

bp = Blueprint("documents", __name__)
guard = A.login_required
admin = A.admin_required
MAX_DOCS, MAX_ROWS = 200, 500


def _data_in(b):
    d = b.get("data")
    if not isinstance(d, dict):
        raise ApiError("Missing 'data' object.", 422, "validation")
    return d


@bp.get("/documents")
@guard
def list_docs():
    a = request.args
    return jsonify({"ok": True, "documents": D.list_documents(
        a.get("q", "").strip(), a.get("type", "").strip(), a.get("status", "").strip(),
        a.get("date_from", ""), a.get("date_to", ""))})


@bp.get("/documents/default")
@guard
def default_doc():
    return jsonify({"ok": True, "data": D.default_document(request.args.get("type", "INVOICE"))})


@bp.get("/documents/export")
@admin
def export_docs():
    docs = [{"id": d["id"], "status": d["status"], "created_at": d["created_at"], "updated_at": d["updated_at"],
             "data": d["data"]} for d in (D.doc_full(r) for r in D.Document.query.order_by(D.Document.created_at, D.Document.id))]
    return jsonify({"format": "doceditor-export", "version": 1, "exported_at": util.now().isoformat(),
                    "count": len(docs), "documents": docs})


@bp.post("/documents/import")
@admin
def import_docs():
    docs = body().get("documents")
    if not isinstance(docs, list):
        raise ApiError("Send {documents:[...]}.", 422, "validation")
    if len(docs) > MAX_DOCS:
        raise ApiError(f"At most {MAX_DOCS} documents per request.", 413, "too_many")
    res = D.import_documents(docs)
    util.info("documents.import", **{k: v for k, v in res.items() if k != "errors"})
    return jsonify({"ok": True, **res})


@bp.get("/documents/<int:did>")
@guard
def get_doc(did):
    return jsonify({"ok": True, "document": D.doc_full(D.get_document(did))})


@bp.post("/documents")
@guard
def create_doc():
    b = body()
    data = b["data"] if isinstance(b.get("data"), dict) else D.default_document(b.get("type", "INVOICE"))
    row = D.create_document(data, b.get("status", "draft"), g.user.id)
    util.info("document.created", uid=g.user.id, id=row.id, type=row.type)
    return jsonify({"ok": True, "id": row.id}), 201


@bp.put("/documents/<int:did>")
@guard
def update_doc(did):
    b = body()
    row = D.update_document(did, _data_in(b), b.get("status"))
    return jsonify({"ok": True, "id": row.id, "updated_at": D.iso(row.updated_at)})


@bp.delete("/documents/<int:did>")
@guard
def delete_doc(did):
    row = D.get_document(did)
    if g.user.role != "admin" and not (row.created_by == g.user.id and row.status == "draft"):
        raise ApiError("Only an administrator can delete this document (you can delete your own drafts).", 403, "forbidden")
    D.delete_document(did)
    util.info("document.deleted", uid=g.user.id, id=did)
    return jsonify({"ok": True})


@bp.post("/documents/<int:did>/duplicate")
@guard
def duplicate(did):
    return jsonify({"ok": True, "id": D.duplicate_document(did, g.user.id).id}), 201


@bp.post("/documents/<int:did>/convert")
@guard
def convert(did):
    row = D.convert_quote(did, bool(body().get("force")), g.user.id)
    return jsonify({"ok": True, "id": row.id, "number": row.number}), 201


# ── numbers ──────────────────────────────────────────────────
@bp.post("/numbers/next")
@guard
def number_next():
    return jsonify({"ok": True, **D.next_number(body().get("type") or request.args.get("type", "INVOICE"))})


@bp.get("/numbers/peek")
@guard
def number_peek():
    return jsonify({"ok": True, **D.peek_number(request.args.get("type", "INVOICE"))})


# ── templates + rendering ────────────────────────────────────
@bp.get("/templates")
@guard
def templates():
    return jsonify({"ok": True, "templates": T.all_templates()})


@bp.get("/templates/<tid>")
@guard
def template(tid):
    m = T.get(tid)
    if not m:
        raise ApiError("Template not found", 404, "not_found")
    return jsonify({"ok": True, "template": m, "defaults": D.default_document(m["type"])})


@bp.post("/render")
@guard
def render_preview():
    d = body().get("data")
    if not isinstance(d, dict):
        raise ApiError("Missing 'data' object.", 422, "validation")
    return jsonify({"ok": True, "html": R.render_page(d)})


@bp.get("/documents/<int:did>/render")
@guard
def render_doc(did):
    return Response(R.render_page({**D.doc_data(D.get_document(did))}), mimetype="text/html")


def _pdf_for(did):
    if not R.pdf_available():
        raise ApiError("PDF generation is not available on this server (WeasyPrint missing). Use the browser's Print → Save as PDF.",
                       501, "pdf_unavailable")
    row = D.get_document(did)
    return row, R.render_pdf(D.doc_data(row))


def _fname(row):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", f"{row.type}_{row.number or row.id}") + ".pdf"


@bp.get("/documents/<int:did>/pdf")
@guard
def pdf(did):
    row, data = _pdf_for(did)
    return Response(data, mimetype="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{_fname(row)}"'})


@bp.get("/capabilities")
@guard
def capabilities():
    return jsonify({"ok": True, "pdf": R.pdf_available()})


@bp.post("/documents/<int:did>/email")
@guard
def email_pdf(did):
    b = body()
    to = str(b.get("to") or "").strip()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", to):
        raise ApiError("Enter a valid recipient address.", 422, "validation")
    row, data = _pdf_for(did)
    msg = str(b.get("message") or "").strip()
    subject = str(b.get("subject") or f"{row.type.title()} {row.number}").strip()
    plain = (msg + "\n\n" if msg else "") + f"Please find {row.type.lower()} {row.number} attached."
    from markupsafe import escape
    html = f"<div style='font-family:Arial,sans-serif'><p>{str(escape(plain)).replace(chr(10), '<br>')}</p></div>"
    try:
        mailer.send(to, "", subject, html, plain, attachments=[(_fname(row), data, "application/pdf")])
    except Exception as e:
        util.error("document.email_failed", uid=g.user.id, id=did, error=str(e))
        raise ApiError("The email could not be sent. Check the mail settings.", 502, "mail_failed")
    util.info("document.emailed", uid=g.user.id, id=did, to=to)
    return jsonify({"ok": True})


# ── customers ────────────────────────────────────────────────
@bp.get("/customers")
@guard
def customers():
    return jsonify({"ok": True, "customers": D.list_customers(request.args.get("q", "").strip())})


@bp.get("/customers/export")
@admin
def customers_export():
    rows = [{k: c[k] for k in D.CUSTOMER_FIELDS} for c in D.list_customers()]
    return jsonify({"format": "doceditor-customers", "version": 1, "count": len(rows), "customers": rows})


@bp.post("/customers/import")
@admin
def customers_import():
    rows = body().get("customers")
    if not isinstance(rows, list):
        raise ApiError("Send {customers:[...]}.", 422, "validation")
    if len(rows) > MAX_ROWS:
        raise ApiError(f"At most {MAX_ROWS} per request.", 413, "too_many")
    return jsonify({"ok": True, **D.import_customers(rows)})


@bp.get("/customers/<int:cid>")
@guard
def customer(cid):
    c = D.db.session.get(Customer, cid)
    if not c:
        raise ApiError("Customer not found", 404, "not_found")
    return jsonify({"ok": True, "customer": D.cust_dict(c)})


@bp.post("/customers")
@guard
def customer_create():
    return jsonify({"ok": True, "customer": D.cust_dict(D.create_customer(body()))}), 201


@bp.put("/customers/<int:cid>")
@guard
def customer_update(cid):
    return jsonify({"ok": True, "customer": D.cust_dict(D.update_customer(cid, body()))})


@bp.delete("/customers/<int:cid>")
@admin
def customer_delete(cid):
    D.delete_row(Customer, cid)
    return jsonify({"ok": True})


# ── items ────────────────────────────────────────────────────
@bp.get("/items")
@guard
def items():
    return jsonify({"ok": True, "items": D.list_items(request.args.get("q", "").strip())})


@bp.get("/items/export")
@admin
def items_export():
    rows = [{k: i[k] for k in ("reference", "title", "unit", "price", "description")} for i in D.list_items()]
    return jsonify({"format": "doceditor-items", "version": 1, "count": len(rows), "items": rows})


@bp.post("/items/import")
@admin
def items_import():
    rows = body().get("items")
    if not isinstance(rows, list):
        raise ApiError("Send {items:[...]}.", 422, "validation")
    if len(rows) > MAX_ROWS:
        raise ApiError(f"At most {MAX_ROWS} per request.", 413, "too_many")
    return jsonify({"ok": True, **D.import_items(rows)})


@bp.get("/items/<int:iid>")
@guard
def item(iid):
    i = D.db.session.get(Item, iid)
    if not i:
        raise ApiError("Item not found", 404, "not_found")
    return jsonify({"ok": True, "item": D.item_dict(i)})


@bp.post("/items")
@guard
def item_create():
    return jsonify({"ok": True, "item": D.item_dict(D.create_item(body()))}), 201


@bp.put("/items/<int:iid>")
@guard
def item_update(iid):
    return jsonify({"ok": True, "item": D.item_dict(D.update_item(iid, body()))})


@bp.delete("/items/<int:iid>")
@admin
def item_delete(iid):
    D.delete_row(Item, iid)
    return jsonify({"ok": True})

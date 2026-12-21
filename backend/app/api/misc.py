import glob
import json
import os

import nacl.exceptions
import nacl.secret
import nacl.utils
import base64
from flask import Blueprint, Response, current_app, g, jsonify, request

from .. import auth as A, crypto, util
from ..extensions import db
from ..models import Customer, Document, Item, Note, User
from ..services import data as D
from ..util import ApiError, body

bp = Blueprint("misc", __name__)
guard = A.login_required
admin = A.admin_required


@bp.get("/health")
def health():
    return jsonify({"ok": True})


# ── notes ────────────────────────────────────────────────────
MAX_IMAGES, MAX_IMG = 10, 5 * 1024 * 1024


def _note(n, u):
    try:
        imgs = json.loads(n.images or "[]")
    except ValueError:
        imgs = []
    return {"id": n.id, "url": n.url, "title": n.title, "body": n.body, "images": imgs if isinstance(imgs, list) else [],
            "created_at": D.iso(n.created_at), "user_name": u.name if u else "", "user_email": u.email if u else ""}


@bp.get("/notes")
@admin
def notes():
    rows = db.session.query(Note, User).outerjoin(User, User.id == Note.user_id).order_by(Note.created_at.desc()).limit(500).all()
    return jsonify({"ok": True, "notes": [_note(n, u) for n, u in rows]})


@bp.post("/notes")
@guard
def note_create():
    b = body()
    text, url, title = str(b.get("body") or "").strip(), str(b.get("url") or "").strip()[:500], str(b.get("title") or "").strip()[:255]
    imgs = b.get("images") if isinstance(b.get("images"), list) else []
    imgs = [i for i in imgs[:MAX_IMAGES] if isinstance(i, str) and i.startswith("data:image/") and len(i) <= MAX_IMG]
    if not text and not imgs:
        raise ApiError("Note is empty.", 422, "validation")
    n = Note(user_id=g.user.id, url=url, title=title, body=text, images=json.dumps(imgs))
    db.session.add(n)
    db.session.commit()
    util.info("note.created", uid=g.user.id, note_id=n.id, images=len(imgs))
    return jsonify({"ok": True, "id": n.id}), 201


@bp.delete("/notes/<int:nid>")
@admin
def note_delete(nid):
    D.delete_row(Note, nid)
    return jsonify({"ok": True})


# ── logs (daily files, same viewer as the PHP app) ───────────
def _log_files():
    return sorted(glob.glob(os.path.join(current_app.config["LOG_DIR"], "app-*.log")), reverse=True)


@bp.get("/logs")
@admin
def logs():
    files = _log_files()
    wanted = os.path.basename(request.args.get("file", ""))
    active = next((f for f in files if os.path.basename(f) == wanted), files[0] if files else None)
    level, q = request.args.get("level", "").upper(), request.args.get("q", "")
    lines = []
    if active:
        with open(active, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()[-2000:]
    if level:
        lines = [l for l in lines if f"[{level}]" in l]
    if q:
        lines = [l for l in lines if q.lower() in l.lower()]
    lines.reverse()
    return jsonify({"ok": True, "files": [os.path.basename(f) for f in files],
                    "active": os.path.basename(active) if active else None, "total": len(lines), "lines": lines[:300]})


@bp.get("/logs/download")
@admin
def log_download():
    wanted = os.path.basename(request.args.get("file", ""))
    f = next((f for f in _log_files() if os.path.basename(f) == wanted), None)
    if not f:
        raise ApiError("Log file not found.", 404, "not_found")
    with open(f, "rb") as fh:
        return Response(fh.read(), mimetype="text/plain",
                        headers={"Content-Disposition": f'attachment; filename="{wanted}"'})


# ── settings: stats, full export (plain / encrypted), import ─
FORMAT, FORMAT_ENC, VERSION = "doceditor-export", "doceditor-encrypted", 2


def _payload(include_private=False):
    docs = [{"id": d["id"], "status": d["status"], "created_at": d["created_at"], "updated_at": d["updated_at"], "data": d["data"]}
            for d in (D.doc_full(r) for r in Document.query.order_by(Document.created_at, Document.id))]
    custs = [{k: c[k] for k in D.CUSTOMER_FIELDS} for c in D.list_customers()]
    items = [{k: i[k] for k in ("reference", "title", "unit", "price", "description")} for i in D.list_items()]
    out = {"format": FORMAT, "version": VERSION, "exported_at": util.now().isoformat(),
           "counts": {"documents": len(docs), "customers": len(custs), "items": len(items)},
           "documents": docs, "customers": custs, "items": items}
    if include_private:
        # only ever inside the ENCRYPTED export: notes (with screenshots) and accounts (bcrypt hashes, never 2FA secrets)
        rows = db.session.query(Note, User).outerjoin(User, User.id == Note.user_id).order_by(Note.id).all()
        out["notes"] = [{"title": n.title, "url": n.url, "body": n.body, "images": json.loads(n.images or "[]"),
                         "created_at": D.iso(n.created_at), "user_email": u.email if u else ""} for n, u in rows]
        out["users"] = [{"name": u.name, "email": u.email, "role": u.role, "password_hash": u.password_hash,
                         "disabled": u.disabled_at is not None, "created_at": D.iso(u.created_at)} for u in User.query.order_by(User.id)]
        out["counts"].update(notes=len(out["notes"]), users=len(out["users"]))
    return out


@bp.get("/settings/stats")
@admin
def stats():
    return jsonify({"ok": True, "stats": {"documents": Document.query.count(), "customers": Customer.query.count(),
                                          "items": Item.query.count(), "notes": Note.query.count()}})


@bp.post("/settings/export")
@admin
def export_plain():
    p = _payload()
    util.info("settings.export.plain", uid=g.user.id, counts=json.dumps(p["counts"]))
    return jsonify(p)


@bp.post("/settings/export/encrypted")
@admin
def export_encrypted():
    pw = str(body().get("passphrase") or "").strip()
    if len(pw) < 4:
        raise ApiError("Encryption passphrase must be at least 4 characters.", 422, "validation")
    nonce = nacl.utils.random(24)
    full = body().get("include_private") is not False          # default: a complete backup (accounts + notes)
    cipher = nacl.secret.SecretBox(crypto.passphrase_key(pw)).encrypt(
        json.dumps(_payload(include_private=full), ensure_ascii=False).encode(), nonce).ciphertext
    util.info("settings.export.encrypted", uid=g.user.id, complete=full)
    return jsonify({"format": FORMAT_ENC, "version": VERSION, "exported_at": util.now().isoformat(),
                    "nonce": base64.b64encode(nonce).decode(), "data": base64.b64encode(cipher).decode()})


def _import_users(rows):
    """Restore accounts that do not exist yet (by email). Existing accounts are never touched; 2FA is not restored."""
    import re as _re
    r = {"imported": 0, "skipped": 0, "failed": 0, "errors": []}
    for i, row in enumerate(rows):
        try:
            email = str(row.get("email") or "").strip().lower()
            ph = str(row.get("password_hash") or "")
            if not _re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email) or not _re.match(r"^\$2[aby]\$\d\d\$.{53}$", ph):
                raise ValueError("invalid email or password hash")
            if User.query.filter_by(email=email).first():
                r["skipped"] += 1
                continue
            db.session.add(User(name=str(row.get("name") or "")[:255], email=email, password_hash=ph,
                                role="admin" if row.get("role") == "admin" else "user",
                                disabled_at=util.now() if row.get("disabled") else None))
            db.session.commit()
            r["imported"] += 1
        except Exception as e:
            db.session.rollback()
            r["failed"] += 1
            r["errors"].append(f"user #{i + 1}: {e}")
    return r


def _import_notes(rows):
    r = {"imported": 0, "skipped": 0, "failed": 0, "errors": []}
    for i, row in enumerate(rows):
        try:
            text_, title = str(row.get("body") or ""), str(row.get("title") or "")[:255]
            owner = User.query.filter_by(email=str(row.get("user_email") or "").lower()).first() or g.user
            if Note.query.filter_by(user_id=owner.id, body=text_, title=title).first():
                r["skipped"] += 1
                continue
            imgs = [x for x in (row.get("images") or []) if isinstance(x, str) and x.startswith("data:image/")]
            db.session.add(Note(user_id=owner.id, url=str(row.get("url") or "")[:500], title=title, body=text_, images=json.dumps(imgs)))
            db.session.commit()
            r["imported"] += 1
        except Exception as e:
            db.session.rollback()
            r["failed"] += 1
            r["errors"].append(f"note #{i + 1}: {e}")
    return r


def _import_payload(p):
    z = lambda: {"imported": 0, "skipped": 0, "failed": 0, "errors": []}
    extra = {}
    if isinstance(p.get("users"), list) and p["users"]:
        extra["users"] = _import_users(p["users"])
    if isinstance(p.get("notes"), list) and p["notes"]:
        extra["notes"] = _import_notes(p["notes"])
    return {**extra,"documents": D.import_documents(p["documents"]) if isinstance(p.get("documents"), list) and p["documents"] else z(),
            "customers": D.import_customers(p["customers"]) if isinstance(p.get("customers"), list) and p["customers"] else z(),
            "items": D.import_items(p["items"]) if isinstance(p.get("items"), list) and p["items"] else z()}



@bp.post("/settings/import")
@admin
def settings_import():
    b = body()
    p, pw = b.get("payload"), str(b.get("passphrase") or "").strip()
    if not isinstance(p, dict):
        raise ApiError("No payload provided — send the parsed JSON object.", 422, "validation")
    fmt = p.get("format", "")
    if fmt == FORMAT_ENC:
        if not pw:
            raise ApiError("This export is encrypted — a passphrase is required.", 422, "passphrase_required")
        try:
            nonce, cipher = base64.b64decode(p["nonce"], validate=True), base64.b64decode(p["data"], validate=True)
            inner = json.loads(nacl.secret.SecretBox(crypto.passphrase_key(pw)).decrypt(cipher, nonce))
        except (nacl.exceptions.CryptoError, KeyError, ValueError):
            raise ApiError("Decryption failed — wrong passphrase or damaged file.", 422, "decrypt_failed")
        if not isinstance(inner, dict):
            raise ApiError("Decrypted data is not valid JSON.", 422, "decrypt_failed")
        p = inner
    elif fmt != FORMAT:
        raise ApiError(f'Unknown export format "{fmt}". Expected {FORMAT} or {FORMAT_ENC}.', 422, "bad_format")
    results = _import_payload(p)
    summary = " · ".join(f"{k.title()}: {r['imported']} imported, {r['skipped']} skipped" + (f", {r['failed']} failed" if r["failed"] else "")
                         for k, r in results.items())
    util.info("settings.import", uid=g.user.id, **{k: r["imported"] for k, r in results.items()})
    return jsonify({"ok": True, "results": results, "summary": summary})

"""Administrator area: user management, system status, numbering counters, test email, housekeeping."""
import glob
import os
import re
import shutil
import sys
import time
from datetime import timedelta

from flask import Blueprint, current_app, g, jsonify
from sqlalchemy import text

from .. import auth as A, mailer, util
from ..extensions import db
from ..models import AppLog, AuthDevice, Document, DocumentNumber, LoginAttempt, PasswordReset, PasswordResetRequest, TotpFailure, User
from ..services import accounts as acc, admin_users as U, rendering
from ..util import ApiError, body, client_ip, now

bp = Blueprint("admin", __name__)
admin = A.admin_required


# ── users ────────────────────────────────────────────────────
@bp.get("/admin/users")
@admin
def users():
    return jsonify({"ok": True, "users": U.list_users(g.user.id)})


@bp.post("/admin/users")
@admin
def user_create():
    b = body()
    u, extra = U.create(b.get("name"), b.get("email"), b.get("role") or "user", b.get("mode") or "invite", b.get("password"))
    util.info("admin.user_created", uid=g.user.id, target=u.id, role=u.role, mode=b.get("mode") or "invite")
    return jsonify({"ok": True, "user": U.user_row(u, g.user.id), **extra}), 201


@bp.put("/admin/users/<int:uid>")
@admin
def user_update(uid):
    u = U.get(uid)
    changes = U.update(u, body(), g.user.id)
    util.info("admin.user_updated", uid=g.user.id, target=uid, changed=",".join(changes))
    return jsonify({"ok": True, "user": U.user_row(u, g.user.id)})


@bp.post("/admin/users/<int:uid>/disable")
@admin
def user_disable(uid):
    u = U.get(uid)
    U.set_disabled(u, True, g.user.id)
    util.warning("admin.user_disabled", uid=g.user.id, target=uid)
    return jsonify({"ok": True, "user": U.user_row(u, g.user.id)})


@bp.post("/admin/users/<int:uid>/enable")
@admin
def user_enable(uid):
    u = U.get(uid)
    U.set_disabled(u, False, g.user.id)
    util.info("admin.user_enabled", uid=g.user.id, target=uid)
    return jsonify({"ok": True, "user": U.user_row(u, g.user.id)})


@bp.post("/admin/users/<int:uid>/reset-password")
@admin
def user_reset_password(uid):
    b = body()
    u = U.get(uid)
    out = U.reset_password(u, b.get("mode") or "email", b.get("password"))
    util.warning("admin.password_reset", uid=g.user.id, target=uid, mode=b.get("mode") or "email")
    return jsonify({"ok": True, "user": U.user_row(u, g.user.id), **out})


@bp.post("/admin/users/<int:uid>/reset-2fa")
@admin
def user_reset_2fa(uid):
    u = U.get(uid)
    U.reset_2fa(u)
    util.warning("admin.2fa_reset", uid=g.user.id, target=uid)
    return jsonify({"ok": True, "user": U.user_row(u, g.user.id)})


@bp.post("/admin/users/<int:uid>/unlock")
@admin
def user_unlock(uid):
    U.unlock(U.get(uid))
    util.info("admin.user_unlocked", uid=g.user.id, target=uid)
    return jsonify({"ok": True})


@bp.post("/admin/users/<int:uid>/sign-out")
@admin
def user_sign_out(uid):
    u = U.get(uid)
    n = U.sign_out_everywhere(u)
    util.info("admin.user_signed_out", uid=g.user.id, target=uid, sessions=n)
    return jsonify({"ok": True, "ended": n, "user": U.user_row(u, g.user.id)})


@bp.get("/admin/users/<int:uid>/devices")
@admin
def user_devices(uid):
    return jsonify({"ok": True, "devices": U.devices(U.get(uid))})


@bp.delete("/admin/users/<int:uid>/devices/<int:did>")
@admin
def user_device_revoke(uid, did):
    U.get(uid)
    AuthDevice.query.filter_by(id=did, user_id=uid).delete()
    db.session.commit()
    return jsonify({"ok": True})


@bp.delete("/admin/users/<int:uid>")
@admin
def user_delete(uid):
    u = U.get(uid)
    email = u.email
    U.delete(u, g.user.id, body().get("reassign_to"))
    util.warning("admin.user_deleted", uid=g.user.id, target=uid, email=email)
    return jsonify({"ok": True})


# ── system status ────────────────────────────────────────────
def _writable(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".probe")
        open(probe, "w").close()
        os.remove(probe)
        return True
    except OSError:
        return False


def _check(key, label, ok, detail="", level=None):
    return {"key": key, "label": label, "ok": bool(ok), "level": level or ("ok" if ok else "error"), "detail": detail}


@bp.get("/admin/system")
@admin
def system():
    c = current_app.config
    try:
        db.session.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    app_url = acc.app_base_url()
    smtp = c["MAIL_DRIVER"] == "smtp"
    from ..config import env
    smtp_ready = smtp and bool(env("MAIL_FROM_ADDRESS")) and bool(env("MAIL_HOST"))
    log_dir = c["LOG_DIR"]
    logs = glob.glob(os.path.join(log_dir, "app-*.log"))
    checks = [
        _check("db", "Database connection", db_ok),
        _check("app_url", "APP_URL (used in emailed links)", bool(app_url), app_url or "Not set: links fall back to the address you are using.", "ok" if app_url else "warn"),
        _check("mail", "Email sending", smtp_ready,
               "SMTP configured." if smtp_ready else ("Driver is 'log': nothing is really sent; links are shown to you instead." if c["MAIL_DRIVER"] == "log"
                                                    else "SMTP selected but MAIL_HOST / MAIL_FROM_ADDRESS are missing."),
               "ok" if smtp_ready else "warn"),
        _check("pdf", "Server PDF (WeasyPrint)", rendering.pdf_available(), "", "ok" if rendering.pdf_available() else "warn"),
        _check("logs", "Log folder writable", _writable(log_dir), log_dir),
        _check("storage", "Storage folder writable", _writable(os.path.join(c["ROOT"], "storage"))),
        _check("env", "Production mode", c["APP_ENV"] == "production", f"APP_ENV={c['APP_ENV']}", "ok" if c["APP_ENV"] == "production" else "warn"),
    ]
    total, active = User.query.count(), User.query.filter(User.disabled_at.is_(None)).count()
    return jsonify({"ok": True, "checks": checks, "info": {
        "app": c["APP_NAME"], "python": sys.version.split()[0], "mail_driver": c["MAIL_DRIVER"],
        "users": total, "users_active": active, "admins": User.query.filter_by(role="admin").filter(User.disabled_at.is_(None)).count(),
        "sessions": AuthDevice.query.filter(AuthDevice.expires_at >= now()).count(),
        "documents": Document.query.count(), "log_files": len(logs), "log_bytes": sum(os.path.getsize(f) for f in logs),
        "log_rows": AppLog.query.count()}})


@bp.post("/admin/test-email")
@admin
def test_email():
    to = str(body().get("to") or g.user.email).strip()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", to):
        raise ApiError("Enter a valid recipient address.", 422, "validation")
    app = current_app.config["APP_NAME"]
    try:
        mailer.send(to, "", f"{app} test email", f"<p>This is a test email from {app}. Email sending works.</p>", f"This is a test email from {app}.")
    except Exception as e:
        util.error("admin.test_email_failed", uid=g.user.id, error=str(e))
        raise ApiError(f"Sending failed: {e}", 502, "mail_failed")
    real = current_app.config["MAIL_DRIVER"] != "log"
    util.info("admin.test_email", uid=g.user.id, to=to, real=real)
    return jsonify({"ok": True, "sent": real, "message": f"Test email sent to {to}." if real else
                    "Driver is 'log': nothing was sent, the message was only written to the log."})


# ── numbering counters ───────────────────────────────────────
def _max_used(prefix, key):
    best = 0
    for (n,) in db.session.query(Document.number).filter(Document.number.like(f"{prefix}-{key}-%")):
        m = re.fullmatch(rf"{re.escape(prefix)}-{key}-(\d+)", n or "")
        if m:
            best = max(best, int(m.group(1)))
    return best


@bp.get("/admin/numbering")
@admin
def numbering():
    rows = DocumentNumber.query.order_by(DocumentNumber.date_key.desc(), DocumentNumber.prefix).limit(300).all()
    return jsonify({"ok": True, "counters": [
        {"id": r.id, "prefix": r.prefix, "date_key": r.date_key, "counter": r.counter, "highest_used": _max_used(r.prefix, r.date_key),
         "next": f"{r.prefix}-{r.date_key}-{r.counter + 1}"} for r in rows]})


@bp.put("/admin/numbering/<int:rid>")
@admin
def numbering_set(rid):
    r = db.session.get(DocumentNumber, rid)
    if not r:
        raise ApiError("Counter not found.", 404, "not_found")
    try:
        v = int(body().get("counter"))
    except (TypeError, ValueError):
        raise ApiError("Counter must be a whole number.", 422, "validation")
    used = _max_used(r.prefix, r.date_key)
    if v < used:
        raise ApiError(f"The number {r.prefix}-{r.date_key}-{used} already exists: the counter cannot go below {used}.", 422, "validation")
    if v > 10_000_000:
        raise ApiError("Counter is too large.", 422, "validation")
    r.counter = v
    db.session.commit()
    util.info("admin.counter_set", uid=g.user.id, prefix=r.prefix, date=r.date_key, counter=v)
    return jsonify({"ok": True})


# ── housekeeping ─────────────────────────────────────────────
@bp.post("/admin/cleanup")
@admin
def cleanup():
    """Delete what is only clutter: expired sessions, used / expired reset links, old attempt counters, old log lines."""
    try:
        days = max(7, min(3650, int(body().get("log_days") or 90)))
    except (TypeError, ValueError):
        days = 90
    t = now()
    out = {"sessions": AuthDevice.query.filter(AuthDevice.expires_at < t).delete(synchronize_session=False),
           "reset_links": PasswordReset.query.filter(db.or_(PasswordReset.used_at.isnot(None), PasswordReset.expires_at < t)).delete(synchronize_session=False),
           "reset_requests": PasswordResetRequest.query.filter(PasswordResetRequest.requested_at < t - timedelta(days=1)).delete(synchronize_session=False),
           "attempts": LoginAttempt.query.filter(LoginAttempt.attempted_at < t - timedelta(days=1)).delete(synchronize_session=False),
           "totp_failures": TotpFailure.query.filter(TotpFailure.failed_at < t - timedelta(days=1)).delete(synchronize_session=False),
           "log_rows": AppLog.query.filter(AppLog.logged_at < t - timedelta(days=days)).delete(synchronize_session=False)}
    files = 0
    for f in glob.glob(os.path.join(current_app.config["LOG_DIR"], "app-*.log")):
        if os.path.getmtime(f) < time.time() - days * 86400:
            os.remove(f)
            files += 1
    out["log_files"] = files
    db.session.commit()
    util.info("admin.cleanup", uid=g.user.id, **out)
    return jsonify({"ok": True, "removed": out, "log_days": days})

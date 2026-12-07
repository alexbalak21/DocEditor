from flask import Blueprint, g, jsonify, request

from .. import auth, util
from ..extensions import db
from ..models import AuthDevice, User
from ..services import accounts as acc
from ..services import rendering
from ..util import ApiError, body, client_ip, now

bp = Blueprint("auth", __name__, url_prefix="/api/v1")


def user_json(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "totp_enabled": acc.totp_enabled(u),
            "recovery_left": acc.recovery_remaining(u.id) if acc.totp_enabled(u) else 0,
            "pdf": rendering.pdf_available()}


def _finish_login(user, remember):
    dev, cookie, max_age = auth.issue_device(user, remember)
    user.last_login_at = now()
    db.session.commit()
    resp = jsonify({"user": user_json(user)})
    auth.attach_session(resp, user, dev.id, refresh_cookie=cookie, refresh_max_age=max_age)
    resp.set_cookie(auth.PENDING, "", max_age=0, path="/api/v1/auth")
    util.info("login.success", uid=user.id, device=dev.id, remember=remember)
    return resp


@bp.post("/auth/login")
def login():
    b = body()
    email, pw, ip = str(b.get("email", "")).strip().lower(), str(b.get("password", "")), client_ip()
    if acc.login_throttled(email, ip):
        util.warning("login.throttled", email=email)
        raise ApiError("Too many attempts. Try again in a few minutes.", 429, "throttled")
    user = User.query.filter_by(email=email).first() if email else None
    if not acc.check_password(user, pw):
        acc.record_login_failure(email, ip)
        util.warning("login.failed", email=email)
        raise ApiError("Invalid email or password.", 401, "invalid_credentials")
    acc.clear_login_failures(email, ip)
    remember = bool(b.get("remember"))
    if acc.totp_enabled(user):
        resp = jsonify({"needs_2fa": True})
        return auth.pending_cookie(resp, user, remember)
    return _finish_login(user, remember)


@bp.post("/auth/2fa/verify")
def verify_2fa():
    user, remember = auth.read_pending()
    method = acc.check_second_factor(user, str(body().get("code", "")), client_ip())
    util.info("login.2fa_ok", uid=user.id, method=method)
    return _finish_login(user, remember)


@bp.post("/auth/refresh")
def refresh():
    auth._check_csrf()
    try:
        user, dev, new_cookie, max_age = auth.refresh_session()
    except ApiError as e:
        resp = jsonify({"error": e.message, "code": e.code})
        resp.status_code = e.status
        return auth.clear_all(resp)
    resp = jsonify({"user": user_json(user)})
    return auth.attach_session(resp, user, dev.id, refresh_cookie=new_cookie, refresh_max_age=max_age)


@bp.post("/auth/logout")
def logout():
    parsed = auth._read_refresh()
    if parsed:
        AuthDevice.query.filter_by(selector=parsed[0]).delete()
        db.session.commit()
    return auth.clear_all(jsonify({"ok": True}))


@bp.get("/auth/session")
@auth.login_required
def session():
    return jsonify({"user": user_json(g.user), "device_id": g.device_id})


# ── forgot / reset ───────────────────────────────────────────
@bp.post("/auth/forgot")
def forgot():
    email, ip = str(body().get("email", "")).strip().lower(), client_ip()
    msg = {"ok": True, "message": "If that address has an account, a reset link is on its way."}
    if acc.reset_throttled(email, ip):
        return jsonify(msg)               # same answer: nothing leaks
    acc.record_reset_request(email, ip)
    acc.issue_reset_and_send(email, ip)
    return jsonify(msg)


@bp.get("/auth/reset/check")
def reset_check():
    return jsonify({"valid": acc.reset_token_valid(request.args.get("token", ""))})


@bp.post("/auth/reset")
def reset():
    b = body()
    acc.reset_password(str(b.get("token", "")), str(b.get("password", "")), str(b.get("confirm", "")), client_ip())
    return jsonify({"ok": True})


# ── devices ──────────────────────────────────────────────────
@bp.get("/auth/devices")
@auth.login_required
def devices():
    rows = AuthDevice.query.filter_by(user_id=g.user.id).order_by(AuthDevice.last_used_at.desc()).all()
    return jsonify({"devices": [{
        "id": d.id, "label": f"{d.browser} on {d.os}", "ip": d.ip_last, "ip_first": d.ip_created,
        "signed_in": d.created_at.strftime("%Y-%m-%d %H:%M:%S"), "last_used": d.last_used_at.strftime("%Y-%m-%d %H:%M:%S"),
        "current": d.id == g.device_id} for d in rows]})


@bp.delete("/auth/devices/<int:did>")
@auth.login_required
def revoke(did):
    auth.revoke_device(g.user.id, did)
    resp = jsonify({"ok": True, "self": did == g.device_id})
    return auth.clear_all(resp) if did == g.device_id else resp


@bp.post("/auth/devices/revoke-others")
@auth.login_required
def revoke_others():
    user = g.user
    user.auth_version += 1
    db.session.commit()
    auth.keep_only(user.id, g.device_id, user.auth_version)
    resp = jsonify({"ok": True})
    return auth.attach_session(resp, user, g.device_id)


# ── profile ──────────────────────────────────────────────────
@bp.put("/profile")
@auth.login_required
def profile():
    b = body()
    name, email = str(b.get("name", "")).strip(), str(b.get("email", "")).strip().lower()
    if not name or len(name) > 255:
        raise ApiError("Name is required.", 422, "validation")
    import re
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email) or len(email) > 190:
        raise ApiError("Enter a valid email address.", 422, "validation")
    other = User.query.filter(User.email == email, User.id != g.user.id).first()
    if other:
        raise ApiError("That email is already used.", 422, "validation")
    g.user.name, g.user.email = name, email
    db.session.commit()
    return jsonify({"user": user_json(g.user)})


@bp.put("/profile/password")
@auth.login_required
def change_password():
    b = body()
    user = g.user
    if not acc.check_password(user, str(b.get("current", ""))):
        raise ApiError("Current password is wrong.", 422, "wrong_password")
    acc.validate_new_password(str(b.get("password", "")), str(b.get("confirm", "")), user)
    version = acc.set_password(user, str(b["password"]))
    auth.keep_only(user.id, g.device_id, version)
    util.info("password.changed", uid=user.id)
    return auth.attach_session(jsonify({"ok": True}), user, g.device_id)


# ── 2FA management ───────────────────────────────────────────
def _need_password(user, b):
    if not acc.check_password(user, str(b.get("password", ""))):
        raise ApiError("Password is wrong.", 422, "wrong_password")


@bp.post("/profile/2fa/setup")
@auth.login_required
def twofa_setup():
    if acc.totp_enabled(g.user):
        raise ApiError("Two-step verification is already on.", 409, "already_enabled")
    secret, uri = acc.begin_totp_setup(g.user)
    return jsonify({"secret": secret, "uri": uri})


@bp.post("/profile/2fa/enable")
@auth.login_required
def twofa_enable():
    codes = acc.enable_totp(g.user, str(body().get("code", "")), client_ip())
    g.user.auth_version += 1                       # other sessions must sign in with the code
    db.session.commit()
    auth.keep_only(g.user.id, g.device_id, g.user.auth_version)
    util.info("2fa.enabled", uid=g.user.id)
    return auth.attach_session(jsonify({"recovery_codes": codes}), g.user, g.device_id)


@bp.post("/profile/2fa/disable")
@auth.login_required
def twofa_disable():
    b = body()
    _need_password(g.user, b)
    if acc.totp_enabled(g.user):
        acc.check_second_factor(g.user, str(b.get("code", "")), client_ip())
    acc.disable_totp(g.user)
    util.warning("2fa.disabled", uid=g.user.id)
    return jsonify({"ok": True})


@bp.post("/profile/2fa/recovery-codes")
@auth.login_required
def twofa_codes():
    b = body()
    if not acc.totp_enabled(g.user):
        raise ApiError("Turn on two-step verification first.", 409, "not_enabled")
    _need_password(g.user, b)
    acc.check_second_factor(g.user, str(b.get("code", "")), client_ip())
    return jsonify({"recovery_codes": acc.new_recovery_codes(g.user.id)})

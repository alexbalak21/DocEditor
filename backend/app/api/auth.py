from flask import current_app, Blueprint, g, jsonify, request

from .. import auth as A, crypto, totp, util
from ..extensions import db
from ..models import AuthDevice, User
from ..services import accounts as acc
from ..util import ApiError, body, client_ip, now

bp = Blueprint("auth", __name__)
S = lambda v: "" if v is None else str(v)


def _session_response(user, extra=None, status=200):
    resp = jsonify({"ok": True, "user": acc.user_public(user), **(extra or {})})
    resp.status_code = status
    return resp


def _complete_login(user: User, remember: bool):
    user.last_login_at = now()
    db.session.commit()
    dev, cookie, max_age = A.issue_device(user, remember)
    resp = _session_response(user)
    A.attach_session(resp, user, dev.id, refresh_cookie=cookie, refresh_max_age=max_age)
    util.info("login.success", uid=user.id, remember=remember)
    return resp


@bp.post("/auth/login")
def login():
    b, ip = body(), client_ip()
    email, pw, remember = S(b.get("email")).strip().lower(), S(b.get("password")), bool(b.get("remember"))
    if acc.login_throttled(email, ip):
        util.warning("login.throttled", email=email)
        raise ApiError("Too many attempts. Please wait a few minutes.", 429, "throttled")
    user = User.query.filter_by(email=email).first() if email else None
    if not user:
        acc.burn_time()
    if not user or not acc.check_password(pw, user.password_hash):
        acc.record_login_failure(email, ip)
        util.warning("login.failed", email=email)
        raise ApiError("Invalid email or password.", 401, "invalid_credentials")
    acc.clear_login_failures(email, ip)
    A.ensure_active(user)          # after the password check: a wrong password never reveals that an account is suspended
    if user.totp_enabled_at:
        resp = jsonify({"ok": True, "needs_2fa": True})
        return A.pending_cookie(resp, user, remember)
    return _complete_login(user, remember)


@bp.post("/auth/2fa/verify")
def verify_2fa():
    user, remember = A.read_pending()
    A.ensure_active(user)
    method = acc.check_second_factor(user, S(body().get("code")), client_ip())
    resp = _complete_login(user, remember)
    A._clear(resp, A.PENDING, "/api/v1/auth")
    if method == "recovery":
        resp.set_data(jsonify({"ok": True, "user": acc.user_public(user), "recovery_left": acc.recovery_remaining(user.id)}).get_data())
    return resp


@bp.post("/auth/refresh")
def refresh():
    user, dev, new_cookie, max_age = A.refresh_session()
    resp = _session_response(user)
    return A.attach_session(resp, user, dev.id, refresh_cookie=new_cookie, refresh_max_age=max_age)


@bp.post("/auth/logout")
def logout():
    parsed = A._read_refresh()
    if parsed:
        AuthDevice.query.filter_by(selector=parsed[0]).delete()
        db.session.commit()
    return A.clear_all(jsonify({"ok": True}))


@bp.get("/auth/session")
@A.login_required
def session_info():
    extra = {"device_id": g.device_id}
    return _session_response(g.user, extra)


@bp.post("/auth/forgot")
def forgot():
    email, ip = S(body().get("email")).strip().lower(), client_ip()
    if acc.reset_throttled(email, ip):
        util.warning("password_reset.throttled", ip=ip)
    else:
        acc.record_reset_request(email, ip)
        acc.issue_reset(email, ip)
    return jsonify({"ok": True, "message": "If that address belongs to an account, a reset link is on its way."})


@bp.get("/auth/reset/check")
def reset_check():
    return jsonify({"ok": True, "valid": acc.reset_token_valid(S(request.args.get("token")))})


@bp.post("/auth/reset")
def reset():
    b = body()
    acc.do_reset(S(b.get("token")), S(b.get("password")), S(b.get("confirm_password")), client_ip())
    return A.clear_all(jsonify({"ok": True}))


# ── profile ──────────────────────────────────────────────────
@bp.get("/profile")
@A.login_required
def profile():
    devs = AuthDevice.query.filter_by(user_id=g.user.id).order_by(AuthDevice.last_used_at.desc()).all()
    return jsonify({"ok": True, "user": acc.user_public(g.user),
                    "recovery_left": acc.recovery_remaining(g.user.id) if g.user.totp_enabled_at else 0,
                    "devices": [{"id": d.id, "label": f"{d.browser} on {d.os}", "ip": d.ip_last, "ip_first": d.ip_created,
                                 "signed_in": d.created_at.isoformat(sep=" "), "last_used": d.last_used_at.isoformat(sep=" "),
                                 "current": d.id == g.device_id} for d in devs]})


@bp.put("/profile")
@A.login_required
def update_profile():
    b = body()
    name, email = S(b.get("name")).strip(), S(b.get("email")).strip().lower()
    import re
    if not name or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email) or len(email) > 190:
        raise ApiError("Enter a name and a valid email.", 422, "validation")
    if User.query.filter(User.email == email, User.id != g.user.id).first():
        raise ApiError("That email is already used.", 422, "validation")
    g.user.name, g.user.email = name[:255], email
    db.session.commit()
    return jsonify({"ok": True, "user": acc.user_public(g.user)})


def _need_password(b):
    if not acc.check_password(S(b.get("current_password")), g.user.password_hash):
        raise ApiError("Current password is wrong.", 403, "wrong_password")


def _bump_keep_current(resp_user):
    """auth_version++ ends every other session; the current device is re-stamped and re-issued."""
    resp_user.auth_version += 1
    db.session.commit()
    A.keep_only(resp_user.id, g.device_id, resp_user.auth_version)


@bp.put("/profile/password")
@A.login_required
def change_password():
    b = body()
    _need_password(b)
    new = S(b.get("new_password"))
    acc.validate_new_password(new, S(b.get("confirm_password")))
    if acc.check_password(new, g.user.password_hash):
        raise ApiError("Choose a password different from the current one.", 422, "validation")
    g.user.password_hash = acc.hash_password(new)
    _bump_keep_current(g.user)
    util.info("password.changed", uid=g.user.id)
    acc.notify(g.user, "Your password was changed", f"Your password was changed (IP {client_ip()}). Other sessions were signed out.")
    resp = _session_response(g.user)
    return A.attach_session(resp, g.user, g.device_id)


@bp.post("/profile/devices/revoke-others")
@A.login_required
def revoke_others():
    _bump_keep_current(g.user)
    return A.attach_session(_session_response(g.user), g.user, g.device_id)


@bp.delete("/profile/devices/<int:did>")
@A.login_required
def revoke(did):
    if did == g.device_id:
        raise ApiError("Use sign out for this device.", 422, "validation")
    A.revoke_device(g.user.id, did)
    return jsonify({"ok": True})


# ── two-factor ───────────────────────────────────────────────
@bp.post("/profile/2fa/setup")
@A.login_required
def twofa_setup():
    if g.user.totp_enabled_at:
        raise ApiError("Two-step verification is already on.", 409, "already_enabled")
    secret = totp.new_secret()
    g.user.totp_secret = crypto.encrypt(secret)   # stored encrypted, inactive until confirmed
    db.session.commit()
    return jsonify({"ok": True, "secret": secret, "uri": totp.otpauth_uri(secret, g.user.email, acc.issuer())})


@bp.post("/profile/2fa/enable")
@A.login_required
def twofa_enable():
    b = body()
    if g.user.totp_enabled_at or not g.user.totp_secret:
        raise ApiError("Start the setup first.", 409, "no_setup")
    if acc.totp_locked(g.user.id, client_ip()):
        raise ApiError("Too many wrong codes. Try again later.", 429, "locked")
    if not acc._accept_totp(g.user, S(b.get("code"))):
        acc._fail(g.user.id, client_ip())
        raise ApiError("That code is not valid.", 422, "invalid_code")
    g.user.totp_enabled_at = now()
    codes = acc.new_recovery_codes(g.user.id)
    _bump_keep_current(g.user)       # every other session must sign in with the new second step
    util.info("2fa.enabled", uid=g.user.id)
    resp = jsonify({"ok": True, "recovery_codes": codes, "user": acc.user_public(g.user)})
    return A.attach_session(resp, g.user, g.device_id)


@bp.post("/profile/2fa/disable")
@A.login_required
def twofa_disable():
    b = body()
    _need_password(b)
    acc.check_second_factor(g.user, S(b.get("code")), client_ip())
    g.user.totp_secret = g.user.totp_enabled_at = g.user.totp_last_step = None
    from ..models import TotpRecoveryCode
    TotpRecoveryCode.query.filter_by(user_id=g.user.id).delete()
    db.session.commit()
    util.warning("2fa.disabled", uid=g.user.id)
    acc.notify(g.user, "Two-step verification was turned off", f"Two-step verification was turned off (IP {client_ip()}).")
    return jsonify({"ok": True, "user": acc.user_public(g.user)})


@bp.post("/profile/2fa/recovery-codes")
@A.login_required
def twofa_codes():
    b = body()
    _need_password(b)
    if not g.user.totp_enabled_at:
        raise ApiError("Two-step verification is off.", 409, "not_enabled")
    acc.check_second_factor(g.user, S(b.get("code")), client_ip())
    return jsonify({"ok": True, "recovery_codes": acc.new_recovery_codes(g.user.id)})

"""Passwords, login throttling, TOTP 2FA, recovery codes, password reset."""
import hashlib
import re
import secrets
from datetime import timedelta

import bcrypt
from flask import current_app

from .. import crypto, mailer, totp, util
from ..config import env_int
from ..extensions import db
from ..models import (AuthDevice, LoginAttempt, PasswordReset, PasswordResetRequest, TotpFailure,
                      TotpRecoveryCode, User)
from ..util import ApiError, client_ip, now

PW_MIN, PW_MAX = 10, 72
RECOVERY_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_DUMMY = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt(12))


# ── passwords (PHP $2y$ hashes verify unchanged) ─────────────
def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(12)).decode()


def check_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.replace("$2y$", "$2b$", 1).encode())
    except ValueError:
        return False


def burn_time():
    bcrypt.checkpw(b"x", _DUMMY)


def validate_new_password(pw: str, confirm=None):
    if len(pw) < PW_MIN:
        raise ApiError(f"Password must be at least {PW_MIN} characters.", 422, "validation")
    if len(pw.encode()) > PW_MAX:
        raise ApiError(f"Password must be at most {PW_MAX} bytes.", 422, "validation")
    if confirm is not None and pw != confirm:
        raise ApiError("Passwords do not match.", 422, "validation")


def user_public(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role or "user", "totp_enabled": bool(u.totp_enabled_at)}


# ── links sent by an administrator (invitation / reset) ─────
ADMIN_LINK_MINUTES = 48 * 60


def make_reset_link(user: User, minutes: int = ADMIN_LINK_MINUTES) -> str:
    """Single-use set-password link. Any older open link of that user is cancelled."""
    from flask import request
    PasswordReset.query.filter_by(user_id=user.id, used_at=None).update({"used_at": now()})
    token = secrets.token_hex(32)
    db.session.add(PasswordReset(user_id=user.id, token_hash=hashlib.sha256(token.encode()).hexdigest(), ip=client_ip(),
                                 expires_at=now() + timedelta(minutes=minutes)))
    db.session.commit()
    base = app_base_url() or request.url_root.rstrip("/")
    return f"{base}/reset-password?token={token}"


def send_link_mail(user: User, link: str, kind: str, minutes: int = ADMIN_LINK_MINUTES) -> bool:
    """Returns True only if a real email left the server (the 'log' driver only writes the log, so it is False)."""
    app = current_app.config["APP_NAME"]
    hours = max(1, minutes // 60)
    if kind == "invite":
        subject, lead = f"You have been invited to {app}", f"An administrator created an account for you on {app}."
    else:
        subject, lead = f"Reset your {app} password", f"An administrator asked for your {app} password to be reset."
    text = f"Hello {user.name},\n\n{lead}\nChoose your password with this link (works once, valid {hours} hours):\n{link}"
    html = (f"<div style='font-family:Arial,sans-serif'><p>Hello {util_escape(user.name)},</p><p>{util_escape(lead)}</p>"
            f"<p><a href='{link}'>Choose my password</a> (works once, valid {hours} hours)</p></div>")
    try:
        mailer.send(user.email, user.name, subject, html, text)
    except Exception as e:
        util.error("admin.mail_failed", uid=user.id, error=str(e))
        return False
    return current_app.config["MAIL_DRIVER"] != "log"


# ── login throttling: 5 / email+IP and 20 / IP per 15 min ────
WINDOW = timedelta(minutes=15)


def login_throttled(email: str, ip: str) -> bool:
    since = now() - WINDOW
    q = LoginAttempt.query.filter(LoginAttempt.attempted_at >= since)
    return (q.filter_by(ip=ip, email=email).count() >= 5) or (q.filter_by(ip=ip).count() >= 20)


def record_login_failure(email, ip):
    db.session.add(LoginAttempt(ip=ip, email=email, attempted_at=now()))
    LoginAttempt.query.filter(LoginAttempt.attempted_at < now() - timedelta(days=1)).delete()
    db.session.commit()


def clear_login_failures(email, ip):
    LoginAttempt.query.filter_by(ip=ip, email=email).delete()
    db.session.commit()


# ── TOTP ─────────────────────────────────────────────────────
def issuer() -> str:
    return current_app.config["APP_NAME"]


def totp_locked(uid, ip) -> bool:
    since = now() - WINDOW
    q = TotpFailure.query.filter(TotpFailure.failed_at >= since)
    return q.filter_by(user_id=uid).count() >= 10 or q.filter_by(ip=ip).count() >= 20


def _fail(uid, ip):
    db.session.add(TotpFailure(user_id=uid, ip=ip, failed_at=now()))
    db.session.commit()


def norm_recovery(s: str) -> str:
    return re.sub(r"[\s-]+", "", s or "").upper()


def _looks_recovery(n: str) -> bool:
    return len(n) == 10 and all(c in RECOVERY_CHARS for c in n)


def _accept_totp(user: User, code: str) -> bool:
    if not user.totp_secret:
        return False
    step = totp.verify(crypto.decrypt(user.totp_secret), code)
    if step is None:
        return False
    # replay protection: a step can only be used once (atomic)
    res = db.session.execute(db.update(User).where(
        User.id == user.id, db.or_(User.totp_last_step.is_(None), User.totp_last_step < step)
    ).values(totp_last_step=step))
    db.session.commit()
    return res.rowcount == 1


def check_second_factor(user: User, code: str, ip: str) -> str:
    """Return 'totp' or 'recovery'; raise ApiError otherwise."""
    if totp_locked(user.id, ip):
        raise ApiError("Too many wrong codes. Try again in a few minutes.", 429, "locked")
    code = (code or "").strip()
    n = norm_recovery(code)
    if _looks_recovery(n):
        res = TotpRecoveryCode.query.filter_by(user_id=user.id, code_hash=crypto.hmac_hex(n), used_at=None) \
            .update({"used_at": now()})
        db.session.commit()
        if res == 1:
            left = recovery_remaining(user.id)
            util.warning("2fa.recovery_used", uid=user.id, left=left)
            _notify(user, "A recovery code was used to sign in",
                    f"A recovery code was just used to sign in to your account (IP {ip}). {left} code(s) remain.\n"
                    "If this was not you, change your password now.")
            return "recovery"
    elif _accept_totp(user, code):
        TotpFailure.query.filter_by(user_id=user.id).delete()
        db.session.commit()
        return "totp"
    _fail(user.id, ip)
    util.warning("2fa.failed", uid=user.id, ip=ip)
    raise ApiError("That code is not valid.", 401, "invalid_code")


def recovery_remaining(uid) -> int:
    return TotpRecoveryCode.query.filter_by(user_id=uid, used_at=None).count()


def new_recovery_codes(uid) -> list:
    TotpRecoveryCode.query.filter_by(user_id=uid).delete()
    out = []
    while len(out) < 10:
        raw = "".join(secrets.choice(RECOVERY_CHARS) for _ in range(10))
        if raw in out:
            continue
        out.append(raw)
        db.session.add(TotpRecoveryCode(user_id=uid, code_hash=crypto.hmac_hex(raw)))
    db.session.commit()
    return [f"{c[:5]}-{c[5:]}" for c in out]


# ── mail helpers ─────────────────────────────────────────────
def _notify(user: User, subject: str, text: str):
    try:
        html = "<div style='font-family:Arial,sans-serif'>" + "".join(f"<p>{util_escape(l)}</p>" for l in text.split("\n")) + "</div>"
        mailer.send(user.email, user.name, subject, html, text)
    except Exception as e:
        util.error("mail.notify_failed", uid=user.id, error=str(e))


def util_escape(s):
    from markupsafe import escape
    return str(escape(s))


def notify(user, subject, text):
    _notify(user, subject, text)


# ── password reset (email link, 15 min, single use) ──────────
def reset_minutes() -> int:
    return max(1, env_int("RESET_TOKEN_MINUTES", 15))


def reset_throttled(email: str, ip: str) -> bool:
    since = now() - timedelta(hours=1)
    h = hashlib.sha256(email.lower().encode()).hexdigest()
    q = PasswordResetRequest.query.filter(PasswordResetRequest.requested_at >= since)
    return q.filter_by(ip=ip).count() >= 10 or q.filter_by(email_hash=h).count() >= 3


def record_reset_request(email, ip):
    db.session.add(PasswordResetRequest(ip=ip, email_hash=hashlib.sha256(email.lower().encode()).hexdigest(),
                                        requested_at=now()))
    PasswordResetRequest.query.filter(PasswordResetRequest.requested_at < now() - timedelta(days=1)).delete()
    db.session.commit()


def app_base_url():
    url = (current_app.config["APP_URL"] or "").strip().rstrip("/")
    if url and re.match(r"^https?://[A-Za-z0-9.\-]+(:\d+)?(/[^\s?#]*)?$", url) and "://example.com" not in url:
        return url
    return None


def issue_reset(email: str, ip: str):
    """Never raises, never reveals whether the account exists."""
    try:
        user = User.query.filter_by(email=email).first() if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email) and len(email) <= 190 else None
        if not user:
            util.info("password_reset.requested_unknown", ip=ip)
            return
        base = app_base_url()
        if not base:
            util.error("password_reset.no_app_url", hint="Set APP_URL in .env")
            return
        PasswordReset.query.filter_by(user_id=user.id, used_at=None).update({"used_at": now()})
        token = secrets.token_hex(32)
        db.session.add(PasswordReset(user_id=user.id, token_hash=hashlib.sha256(token.encode()).hexdigest(), ip=ip,
                                     expires_at=now() + timedelta(minutes=reset_minutes())))
        db.session.commit()
        link = f"{base}/reset-password?token={token}"
        app = current_app.config["APP_NAME"]
        text = (f"Hello {user.name},\n\nUse this link to choose a new password. It works once and expires in "
                f"{reset_minutes()} minutes:\n{link}\n\nRequested from IP {ip}. If this was not you, ignore this email.")
        html = (f"<div style='font-family:Arial,sans-serif'><p>Hello {util_escape(user.name)},</p><p>Use this link to choose a new "
                f"password. It works once and expires in {reset_minutes()} minutes.</p><p><a href='{link}'>Reset my password</a></p>"
                f"<p style='color:#777'>Requested from IP {util_escape(ip)}. If this was not you, ignore this email.</p></div>")
        mailer.send(user.email, user.name, f"Reset your {app} password", html, text)
        util.info("password_reset.link_sent", uid=user.id, ip=ip)
    except Exception as e:
        db.session.rollback()
        util.error("password_reset.send_failed", ip=ip, error=str(e))


def _find_reset(token: str):
    if not re.match(r"^[a-f0-9]{64}$", token or ""):
        return None
    r = PasswordReset.query.filter_by(token_hash=hashlib.sha256(token.encode()).hexdigest()).first()
    return r if r and r.used_at is None and r.expires_at > now() else None


def reset_token_valid(token: str) -> bool:
    return _find_reset(token) is not None


def do_reset(token: str, password: str, confirm: str, ip: str):
    r = _find_reset(token)
    if not r:
        raise ApiError("This link is invalid or has expired.", 400, "invalid_token")
    validate_new_password(password, confirm)
    user = db.session.get(User, r.user_id)
    if not user:
        raise ApiError("This link is invalid or has expired.", 400, "invalid_token")
    if check_password(password, user.password_hash):
        raise ApiError("Choose a password different from the current one.", 422, "validation")
    won = PasswordReset.query.filter_by(id=r.id, used_at=None).update({"used_at": now()})
    if won != 1:
        raise ApiError("This link is invalid or has expired.", 400, "invalid_token")
    user.password_hash = hash_password(password)
    user.auth_version += 1
    AuthDevice.query.filter_by(user_id=user.id).delete()
    db.session.commit()
    util.info("password_reset.completed", uid=user.id, ip=ip)
    _notify(user, f"Your {current_app.config['APP_NAME']} password was changed",
            f"Your password was just changed (IP {ip}). If this was not you, reset it again right away.")

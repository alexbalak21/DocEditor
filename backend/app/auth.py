"""JWT-in-HttpOnly-cookie auth with per-device rotating refresh tokens.

Cookies
  de_access   access JWT (HS256, ACCESS_TTL, path /api)            HttpOnly, SameSite=Lax
  de_refresh  selector.validator (path /api/v1/auth)               HttpOnly, SameSite=Lax
  de_csrf     random value, readable by JS, echoed in X-CSRF-Token (double-submit)
  de_2fa      short-lived "password OK, code pending" JWT (path /api/v1/auth)

Devices (= "hardware binding") live in auth_devices exactly like the PHP "remembered devices":
the DB keeps sha256(validator) only; the validator is rotated, the previous one stays valid for
a grace window, and a rotated-out validator replayed after the window means the cookie was copied
=> that device is revoked. Browser family + OS must match on every use.
"""
import functools
import hashlib
import hmac
import secrets
from datetime import timedelta

import jwt
from flask import current_app, g, request
from sqlalchemy import update

from . import util
from .extensions import db
from .models import AuthDevice, User
from .util import ApiError, client_ip, now, parse_ua, user_agent

ACCESS, REFRESH, CSRF, PENDING = "de_access", "de_refresh", "de_csrf", "de_2fa"
MAX_DEVICES = 20
SAFE = {"GET", "HEAD", "OPTIONS"}


def _secure() -> bool:
    mode = current_app.config["COOKIE_SECURE"].lower()
    if mode in ("true", "1"):
        return True
    if mode in ("false", "0"):
        return False
    if request.is_secure:
        return True
    return current_app.config["TRUSTED_PROXY"] and request.headers.get("X-Forwarded-Proto") == "https"


def _set(resp, name, value, path, max_age=None, httponly=True):
    resp.set_cookie(name, value, max_age=max_age, path=path, secure=_secure(), httponly=httponly, samesite="Lax")


def _clear(resp, name, path):
    resp.set_cookie(name, "", max_age=0, expires=0, path=path, secure=_secure(), httponly=name != CSRF, samesite="Lax")


def clear_all(resp):
    _clear(resp, ACCESS, "/api")
    _clear(resp, REFRESH, "/api/v1/auth")
    _clear(resp, CSRF, "/")
    _clear(resp, PENDING, "/api/v1/auth")
    return resp


# ── JWT ──────────────────────────────────────────────────────
def _jwt(payload: dict, ttl: int) -> str:
    t = now()
    return jwt.encode({**payload, "iat": int(t.timestamp()), "exp": int(t.timestamp()) + ttl},
                      current_app.config["SECRET_KEY"], algorithm="HS256")


def _decode(token: str, typ: str):
    try:
        data = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise ApiError("Token expired", 401, "token_expired")
    except jwt.InvalidTokenError:
        raise ApiError("Invalid token", 401, "unauthorized")
    if data.get("typ") != typ:
        raise ApiError("Invalid token", 401, "unauthorized")
    return data


def attach_session(resp, user: User, device_id: int, *, refresh_cookie=None, refresh_max_age=None):
    """Set access + csrf (and optionally refresh) cookies on `resp`."""
    ttl = current_app.config["ACCESS_TTL"]
    _set(resp, ACCESS, _jwt({"typ": "access", "sub": str(user.id), "did": device_id, "av": user.auth_version}, ttl),
         "/api", None)
    if request.cookies.get(CSRF) is None or refresh_cookie:
        _set(resp, CSRF, secrets.token_urlsafe(24), "/", refresh_max_age, httponly=False)
    if refresh_cookie:
        _set(resp, REFRESH, refresh_cookie, "/api/v1/auth", refresh_max_age)
    return resp


def pending_cookie(resp, user: User, remember: bool):
    _set(resp, PENDING, _jwt({"typ": "2fa", "sub": str(user.id), "av": user.auth_version, "rm": bool(remember)}, 300),
         "/api/v1/auth", None)
    return resp


def read_pending():
    tok = request.cookies.get(PENDING)
    if not tok:
        raise ApiError("Sign-in expired. Start again.", 401, "pending_expired")
    try:
        data = _decode(tok, "2fa")
    except ApiError:
        raise ApiError("Sign-in expired. Start again.", 401, "pending_expired")
    user = db.session.get(User, int(data["sub"]))
    if not user or user.auth_version != data["av"]:
        raise ApiError("Sign-in expired. Start again.", 401, "pending_expired")
    return user, bool(data.get("rm"))


# ── devices ──────────────────────────────────────────────────
def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _lifetimes(remember: bool):
    c = current_app.config
    life = timedelta(days=c["REMEMBER_DAYS"]) if remember else timedelta(hours=c["SESSION_HOURS"])
    hard = timedelta(days=c["REMEMBER_MAX_DAYS"]) if c["REMEMBER_MAX_DAYS"] else None
    return life, hard


def issue_device(user: User, remember: bool):
    """Create a device row. Returns (device, refresh_cookie_value, cookie_max_age|None)."""
    t = now()
    AuthDevice.query.filter(AuthDevice.expires_at < t).delete()
    olds = (AuthDevice.query.filter_by(user_id=user.id).order_by(AuthDevice.last_used_at.asc()).all())
    for d in olds[: max(0, len(olds) - (MAX_DEVICES - 1))]:
        db.session.delete(d)
    ua = user_agent()
    fp = parse_ua(ua)
    selector, validator = secrets.token_hex(12), secrets.token_hex(32)
    life, hard = _lifetimes(remember)
    dev = AuthDevice(user_id=user.id, selector=selector, token_hash=_sha(validator), auth_version=user.auth_version,
                     browser=fp["browser"], os=fp["os"], user_agent=ua, ip_created=client_ip(), ip_last=client_ip(),
                     created_at=t, last_used_at=t, expires_at=t + life,
                     hard_expires_at=(t + hard) if hard else None)
    db.session.add(dev)
    db.session.commit()
    return dev, f"{selector}.{validator}", int(life.total_seconds()) if remember else None


def _read_refresh():
    raw = request.cookies.get(REFRESH, "")
    if len(raw) == 24 + 1 + 64 and raw[24] == ".":
        sel, val = raw[:24], raw[25:]
        if all(c in "0123456789abcdef" for c in sel + val):
            return sel, val
    return None


def _reject(dev, why):
    util.warning("auth.device_rejected", uid=dev.user_id if dev else None, device=dev.id if dev else None, why=why)
    if dev:
        db.session.delete(dev)
        db.session.commit()
    raise ApiError("Please sign in again.", 401, "unauthorized")


def refresh_session():
    """Validate + rotate the refresh cookie. Returns (user, device, new_cookie_value|None, max_age)."""
    parsed = _read_refresh()
    if not parsed:
        raise ApiError("Not signed in.", 401, "unauthorized")
    selector, validator = parsed
    dev = AuthDevice.query.filter_by(selector=selector).first()
    if not dev:
        raise ApiError("Not signed in.", 401, "unauthorized")
    t = now()
    if dev.expires_at < t or (dev.hard_expires_at and dev.hard_expires_at < t):
        _reject(dev, "expired")
    h = _sha(validator)
    is_cur = hmac.compare_digest(dev.token_hash, h)
    is_prev = (not is_cur and dev.prev_hash and dev.prev_valid_until and dev.prev_valid_until >= t
               and hmac.compare_digest(dev.prev_hash, h))
    if not is_cur and not is_prev:
        _reject(dev, "REUSED rotated token (possible cookie theft)")
    user = db.session.get(User, dev.user_id)
    if not user or user.auth_version != dev.auth_version:
        _reject(dev, "password changed or user gone")
    if user.disabled_at is not None:
        _reject(dev, "account disabled")
    fp = parse_ua(user_agent())
    if fp["browser"] != dev.browser or fp["os"] != dev.os:
        _reject(dev, f"fingerprint mismatch ({dev.browser}/{dev.os} -> {fp['browser']}/{fp['os']})")
    ip = client_ip()
    if current_app.config["BIND_IP"] and not _same_net(ip, dev.ip_last):
        _reject(dev, f"network changed ({dev.ip_last} -> {ip})")

    new_cookie, max_age = None, None
    remembered = (dev.expires_at - dev.created_at) > timedelta(days=1)
    life = timedelta(days=current_app.config["REMEMBER_DAYS"]) if remembered else timedelta(hours=current_app.config["SESSION_HOURS"])
    if is_cur:
        new_val = secrets.token_hex(32)
        res = db.session.execute(
            update(AuthDevice).where(AuthDevice.id == dev.id, AuthDevice.token_hash == h).values(
                prev_hash=h, prev_valid_until=t + timedelta(seconds=current_app.config["GRACE_SECONDS"]),
                token_hash=_sha(new_val), rotated_at=t, last_used_at=t, ip_last=ip, expires_at=t + life))
        db.session.commit()
        if res.rowcount == 1:  # lost race => another request rotated; keep its cookie
            new_cookie, max_age = f"{selector}.{new_val}", int(life.total_seconds()) if remembered else None
    else:
        dev.last_used_at, dev.ip_last = t, ip
        db.session.commit()
    return user, dev, new_cookie, max_age


def _same_net(a, b):
    import ipaddress
    try:
        ia, ib = ipaddress.ip_address(a), ipaddress.ip_address(b)
    except ValueError:
        return False
    if ia.version != ib.version:
        return False
    plen = 24 if ia.version == 4 else 48
    return ipaddress.ip_network(f"{a}/{plen}", strict=False) == ipaddress.ip_network(f"{b}/{plen}", strict=False)


def revoke_device(user_id: int, device_id: int):
    AuthDevice.query.filter_by(id=device_id, user_id=user_id).delete()
    db.session.commit()


def keep_only(user_id: int, device_id: int, version: int):
    AuthDevice.query.filter(AuthDevice.user_id == user_id, AuthDevice.id != device_id).delete()
    d = db.session.get(AuthDevice, device_id) if device_id else None
    if d:
        d.auth_version = version
    db.session.commit()


# ── request guard ────────────────────────────────────────────
def _check_csrf():
    if request.method in SAFE:
        return
    c, h = request.cookies.get(CSRF), request.headers.get("X-CSRF-Token")
    if not c or not h or not hmac.compare_digest(c, h):
        raise ApiError("CSRF token missing or invalid.", 403, "csrf")


def csrf_protect(fn):
    @functools.wraps(fn)
    def w(*a, **k):
        _check_csrf()
        return fn(*a, **k)
    return w


def ensure_active(user):
    """A suspended account is refused everywhere (sign-in, second step, token refresh, every request)."""
    if user is not None and user.disabled_at is not None:
        raise ApiError("This account has been disabled. Contact an administrator.", 403, "account_disabled")


def login_required(fn):
    @functools.wraps(fn)
    def w(*a, **k):
        tok = request.cookies.get(ACCESS)
        if not tok:
            raise ApiError("Not signed in.", 401, "token_expired" if request.cookies.get(REFRESH) else "unauthorized")
        data = _decode(tok, "access")
        _check_csrf()
        user = db.session.get(User, int(data["sub"]))
        dev = db.session.get(AuthDevice, int(data["did"])) if data.get("did") else None
        t = now()
        if (not user or user.auth_version != data["av"] or not dev or dev.user_id != user.id
                or dev.auth_version != user.auth_version or dev.expires_at < t):
            raise ApiError("Session ended. Please sign in again.", 401, "unauthorized")
        ensure_active(user)
        g.user, g.device_id = user, dev.id
        return fn(*a, **k)
    return w


def admin_required(fn):
    """Signed in AND role == admin (checked against the database on every request, so a demotion is immediate)."""
    @functools.wraps(fn)
    def inner(*a, **k):
        if g.user.role != "admin":
            raise ApiError("Administrator access required.", 403, "forbidden")
        return fn(*a, **k)
    return login_required(inner)

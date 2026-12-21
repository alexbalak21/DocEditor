"""Administrator-side user management. Every function assumes the caller already passed @admin."""
import re
import secrets

from sqlalchemy import func

from ..extensions import db
from ..models import AuthDevice, Document, LoginAttempt, PasswordReset, TotpFailure, TotpRecoveryCode, User
from ..util import ApiError, now
from . import accounts as acc

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ROLES = ("admin", "user")


def _t(v, n):
    return ("" if v is None else str(v)).strip()[:n]


def user_row(u: User, actor_id=None, sessions=None, documents=None) -> dict:
    if sessions is None:
        sessions = AuthDevice.query.filter_by(user_id=u.id).count()
    if documents is None:
        documents = Document.query.filter_by(created_by=u.id).count()
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role or "user", "totp_enabled": bool(u.totp_enabled_at),
            "disabled": u.disabled_at is not None, "pending": u.last_login_at is None,
            "last_login_at": u.last_login_at.strftime("%Y-%m-%d %H:%M:%S") if u.last_login_at else None,
            "created_at": u.created_at.strftime("%Y-%m-%d %H:%M:%S") if u.created_at else None,
            "sessions": sessions, "documents": documents, "is_self": u.id == actor_id}


def list_users(actor_id):
    dev = dict(db.session.query(AuthDevice.user_id, func.count()).group_by(AuthDevice.user_id).all())
    docs = dict(db.session.query(Document.created_by, func.count()).filter(Document.created_by.isnot(None))
                .group_by(Document.created_by).all())
    return [user_row(u, actor_id, dev.get(u.id, 0), docs.get(u.id, 0)) for u in User.query.order_by(User.name, User.id)]


def get(uid) -> User:
    u = db.session.get(User, uid)
    if not u:
        raise ApiError("User not found.", 404, "not_found")
    return u


def _other_active_admins(uid) -> int:
    return User.query.filter(User.role == "admin", User.disabled_at.is_(None), User.id != uid).count()


def _signout(u: User):
    """End every session of the account right now."""
    u.auth_version = (u.auth_version or 1) + 1
    AuthDevice.query.filter_by(user_id=u.id).delete()


def _validate(name, email, role, exclude_id=None):
    name, email = _t(name, 255), _t(email, 190).lower()
    if not name:
        raise ApiError("Name is required.", 422, "validation")
    if not EMAIL_RE.match(email):
        raise ApiError("Enter a valid email address.", 422, "validation")
    if role not in ROLES:
        raise ApiError("Role must be admin or user.", 422, "validation")
    q = User.query.filter(User.email == email)
    if exclude_id:
        q = q.filter(User.id != exclude_id)
    if q.first():
        raise ApiError("This email is already used by another account.", 409, "email_taken")
    return name, email


def generate_password() -> str:
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(14))


def create(name, email, role, mode, password):
    """mode 'invite': random password + set-password link (emailed; returned too when no email could be sent).
    mode 'password': the administrator chooses the initial password (or leaves it empty to generate one)."""
    name, email = _validate(name, email, role)
    out = {}
    if mode == "password":
        pw = _t(password, 200) or generate_password()
        acc.validate_new_password(pw)
        out["temporary_password"] = pw
    elif mode == "invite":
        pw = secrets.token_urlsafe(24) + "aA1"
    else:
        raise ApiError("mode must be invite or password.", 422, "validation")
    u = User(name=name, email=email, role=role, password_hash=acc.hash_password(pw))
    db.session.add(u)
    db.session.commit()
    if mode == "invite":
        link = acc.make_reset_link(u)
        out["emailed"] = acc.send_link_mail(u, link, "invite")
        if not out["emailed"]:
            out["link"] = link
    return u, out


def update(u: User, b: dict, actor_id):
    name = b.get("name", u.name)
    email = b.get("email", u.email)
    role = b.get("role", u.role)
    name, email = _validate(name, email, role, exclude_id=u.id)
    changes = []
    if role != u.role:
        if u.role == "admin" and not _other_active_admins(u.id):
            raise ApiError("There must always be at least one active administrator.", 409, "last_admin")
        u.role = role
        changes.append("role")
    if email != u.email:
        u.email = email
        changes.append("email")
    if name != u.name:
        u.name = name
        changes.append("name")
    if "role" in changes or "email" in changes:
        _signout(u)                 # they sign in again with the new role / address
    db.session.commit()
    return changes


def set_disabled(u: User, disabled: bool, actor_id):
    if disabled:
        if u.id == actor_id:
            raise ApiError("You cannot disable your own account.", 409, "self")
        if u.role == "admin" and not _other_active_admins(u.id):
            raise ApiError("There must always be at least one active administrator.", 409, "last_admin")
        u.disabled_at = now()
        _signout(u)
    else:
        u.disabled_at = None
    db.session.commit()


def reset_password(u: User, mode, password=None):
    """email: link by email | link: link to copy | password: set one now (generated if empty). All sessions end."""
    out = {}
    if mode in ("email", "link"):
        link = acc.make_reset_link(u)
        out["emailed"] = acc.send_link_mail(u, link, "reset") if mode == "email" else False
        if mode == "link" or not out["emailed"]:
            out["link"] = link
    elif mode == "password":
        pw = _t(password, 200) or generate_password()
        acc.validate_new_password(pw)
        u.password_hash = acc.hash_password(pw)
        PasswordReset.query.filter_by(user_id=u.id, used_at=None).update({"used_at": now()})
        out["temporary_password"] = pw
        acc.notify(u, f"Your password was changed by an administrator",
                   "An administrator set a new password for your account. Sign in with it and change it in My Profile.")
    else:
        raise ApiError("mode must be email, link or password.", 422, "validation")
    _signout(u)
    db.session.commit()
    return out


def reset_2fa(u: User):
    if not u.totp_enabled_at and not u.totp_secret:
        raise ApiError("Two-step verification is not enabled for this account.", 409, "not_enabled")
    u.totp_secret = u.totp_enabled_at = u.totp_last_step = None
    TotpRecoveryCode.query.filter_by(user_id=u.id).delete()
    TotpFailure.query.filter_by(user_id=u.id).delete()
    _signout(u)
    db.session.commit()
    acc.notify(u, "Two-step verification was turned off by an administrator",
               "An administrator turned off two-step verification on your account because you lost access to it. "
               "Sign in and turn it on again in My Profile.")


def unlock(u: User):
    """Clear the sign-in and 2FA lockouts of this account."""
    LoginAttempt.query.filter_by(email=u.email).delete()
    TotpFailure.query.filter_by(user_id=u.id).delete()
    db.session.commit()


def sign_out_everywhere(u: User):
    n = AuthDevice.query.filter_by(user_id=u.id).count()
    _signout(u)
    db.session.commit()
    return n


def delete(u: User, actor_id, reassign_to=None):
    if u.id == actor_id:
        raise ApiError("You cannot delete your own account.", 409, "self")
    if u.role == "admin" and not _other_active_admins(u.id):
        raise ApiError("There must always be at least one active administrator.", 409, "last_admin")
    target = None
    if reassign_to:
        target = db.session.get(User, int(reassign_to))
        if not target or target.id == u.id or target.disabled_at is not None:
            raise ApiError("Choose an active account to take over the documents.", 422, "validation")
    Document.query.filter_by(created_by=u.id).update({"created_by": target.id if target else None})
    AuthDevice.query.filter_by(user_id=u.id).delete()
    PasswordReset.query.filter_by(user_id=u.id).delete()
    TotpRecoveryCode.query.filter_by(user_id=u.id).delete()
    TotpFailure.query.filter_by(user_id=u.id).delete()
    LoginAttempt.query.filter_by(email=u.email).delete()
    db.session.delete(u)
    db.session.commit()


def devices(u: User):
    return [{"id": d.id, "browser": d.browser, "os": d.os, "ip": d.ip_last or d.ip_created,
             "created_at": d.created_at.strftime("%Y-%m-%d %H:%M:%S") if d.created_at else None,
             "last_used_at": d.last_used_at.strftime("%Y-%m-%d %H:%M:%S") if d.last_used_at else None,
             "expires_at": d.expires_at.strftime("%Y-%m-%d %H:%M:%S") if d.expires_at else None}
            for d in AuthDevice.query.filter_by(user_id=u.id).order_by(AuthDevice.last_used_at.desc())]

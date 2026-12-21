"""Administrator features: users (create / invite / edit / disable / delete), password + 2FA reset, sessions,
system status, test email, numbering, cleanup, complete backup."""
import re

import pytest

from app.extensions import db
from app.models import AppLog, AuthDevice, Document, DocumentNumber, TotpRecoveryCode, User
from conftest import Client
from test_core import _mail_link, doc


def uid(admin, email):
    return next(u["id"] for u in admin.get("/admin/users").json["users"] if u["email"] == email)


def tok_from(link):
    return re.search(r"token=([a-f0-9]{64})", link).group(1)


# ── access control ───────────────────────────────────────────
def test_every_admin_route_is_admin_only(app, authed, staff):
    anon = Client(app)
    rules = [r for r in app.url_map.iter_rules() if r.rule.startswith("/api/v1/admin/")]
    assert len(rules) >= 15
    for r in rules:
        path = re.sub(r"<[^>]+>", "1", r.rule[len("/api/v1"):])
        for m in r.methods - {"HEAD", "OPTIONS"}:
            kw = {"json": {}} if m in ("POST", "PUT", "DELETE") else {}
            assert getattr(anon, m.lower())(path, **kw).status_code == 401, (m, path)
            assert getattr(staff, m.lower())(path, **kw).status_code == 403, (m, path)


def test_user_list_has_status_fields(authed):
    rows = authed.get("/admin/users").json["users"]
    me = next(u for u in rows if u["email"] == "me@test.io")
    assert me["role"] == "admin" and me["is_self"] and me["disabled"] is False and me["sessions"] >= 1
    assert {u["email"] for u in rows} == {"me@test.io", "staff@test.io"}


# ── create ───────────────────────────────────────────────────
def test_invite_creates_account_and_email_link_works(app, authed):
    r = authed.post("/admin/users", {"name": "Nina", "email": "Nina@Test.io", "role": "user", "mode": "invite"})
    assert r.status_code == 201 and r.json["user"]["email"] == "nina@test.io" and r.json["user"]["pending"] is True
    assert r.json["emailed"] is False and "link" in r.json            # log driver: nothing sent, so the admin gets the link
    tok = tok_from(r.json["link"])
    assert _mail_link(app) == tok                                       # the same link was also "emailed" (written to the log)
    n = Client(app)
    assert n.login(email="nina@test.io", pw="whatever-123").status_code == 401   # random password: cannot be guessed
    assert n.post("/auth/reset", {"token": tok, "password": "nina-password-1", "confirm_password": "nina-password-1"}).status_code == 200
    assert n.login(email="nina@test.io", pw="nina-password-1").status_code == 200
    assert n.get("/admin/users").status_code == 403                    # invited as a plain user
    assert n.post("/auth/reset", {"token": tok, "password": "nina-password-2", "confirm_password": "nina-password-2"}).status_code == 400  # single use


def test_invite_link_valid_48_hours(app, authed):
    authed.post("/admin/users", {"name": "N", "email": "n@test.io", "mode": "invite"})
    with app.app_context():
        from app.models import PasswordReset
        from app.util import now
        pr = PasswordReset.query.order_by(PasswordReset.id.desc()).first()
        assert 47 * 3600 < (pr.expires_at - now()).total_seconds() <= 48 * 3600 + 5


def test_create_with_chosen_or_generated_password(app, authed):
    r = authed.post("/admin/users", {"name": "P", "email": "p@test.io", "mode": "password", "password": "chosen-password-1", "role": "admin"})
    assert r.status_code == 201 and r.json["temporary_password"] == "chosen-password-1" and r.json["user"]["role"] == "admin"
    assert Client(app).login(email="p@test.io", pw="chosen-password-1").status_code == 200
    g = authed.post("/admin/users", {"name": "G", "email": "g@test.io", "mode": "password"}).json
    assert len(g["temporary_password"]) >= 12 and Client(app).login(email="g@test.io", pw=g["temporary_password"]).status_code == 200
    assert authed.post("/admin/users", {"name": "W", "email": "w@test.io", "mode": "password", "password": "short"}).status_code == 422


@pytest.mark.parametrize("payload,status", [
    ({"name": "", "email": "x@y.io"}, 422), ({"name": "X", "email": "nope"}, 422),
    ({"name": "X", "email": "x@y.io", "role": "boss"}, 422), ({"name": "X", "email": "ME@test.io"}, 409),
    ({"name": "X", "email": "x@y.io", "mode": "magic"}, 422)])
def test_create_validation(authed, payload, status):
    assert authed.post("/admin/users", payload).status_code == status


# ── edit / roles ─────────────────────────────────────────────
def test_edit_user_role_and_email_sign_them_out(app, authed, staff):
    sid = uid(authed, "staff@test.io")
    assert staff.get("/documents").status_code == 200
    r = authed.put(f"/admin/users/{sid}", {"role": "admin"})
    assert r.status_code == 200 and r.json["user"]["role"] == "admin"
    assert staff.get("/documents").status_code == 401                  # new role applies on the next sign-in
    s2 = Client(app); s2.login(email="staff@test.io")
    assert s2.get("/admin/users").status_code == 200
    assert authed.put(f"/admin/users/{sid}", {"email": "me@test.io"}).status_code == 409
    assert authed.put(f"/admin/users/{sid}", {"name": "Renamed"}).json["user"]["name"] == "Renamed"
    assert authed.put(f"/admin/users/{sid}", {"email": "new@test.io"}).status_code == 200
    assert Client(app).login(email="new@test.io").status_code == 200


def test_last_active_admin_is_protected(app, authed):
    me, sid = uid(authed, "me@test.io"), uid(authed, "staff@test.io")
    assert authed.put(f"/admin/users/{me}", {"role": "user"}).status_code == 409
    assert authed.post(f"/admin/users/{me}/disable").status_code == 409          # also: not yourself
    assert authed.delete(f"/admin/users/{me}").status_code == 409
    authed.put(f"/admin/users/{sid}", {"role": "admin"})
    authed.post(f"/admin/users/{sid}/disable")                                    # a disabled admin does not count as an admin
    assert authed.put(f"/admin/users/{me}", {"role": "user"}).status_code == 409


# ── disable / enable ─────────────────────────────────────────
def test_disable_blocks_everything_at_once_and_enable_restores(app, authed, staff):
    sid = uid(authed, "staff@test.io")
    assert authed.post(f"/admin/users/{sid}/disable").json["user"]["disabled"] is True
    assert staff.get("/documents").status_code == 401                     # existing session gone
    r = Client(app).login(email="staff@test.io")
    assert r.status_code == 403 and r.json["code"] == "account_disabled"
    assert Client(app).login(email="staff@test.io", pw="wrong-password-x").status_code == 401   # wrong password reveals nothing
    assert authed.post(f"/admin/users/{sid}/enable").json["user"]["disabled"] is False
    assert Client(app).login(email="staff@test.io").status_code == 200


def test_disabled_user_cannot_refresh_a_remembered_session(app, authed):
    c = Client(app)
    assert c.login(remember=True, email="staff@test.io").status_code == 200
    with app.app_context():
        u = User.query.filter_by(email="staff@test.io").first()
        from app.util import now
        u.disabled_at = now()
        db.session.commit()
    c.c.delete_cookie("de_access")
    assert c.post("/auth/refresh").status_code == 401


# ── reset password ───────────────────────────────────────────
def test_reset_password_by_email_link_ends_sessions(app, authed, staff):
    sid = uid(authed, "staff@test.io")
    r = authed.post(f"/admin/users/{sid}/reset-password", {"mode": "email"})
    assert r.status_code == 200 and "link" in r.json                   # log driver: link also returned to the admin
    assert staff.get("/documents").status_code == 401
    tok = tok_from(r.json["link"])
    assert Client(app).post("/auth/reset", {"token": tok, "password": "brand-new-pass-1", "confirm_password": "brand-new-pass-1"}).status_code == 200
    assert Client(app).login(email="staff@test.io", pw="brand-new-pass-1").status_code == 200
    assert Client(app).login(email="staff@test.io").status_code == 401   # old password dead


def test_reset_password_link_mode_and_old_link_cancelled(app, authed):
    sid = uid(authed, "staff@test.io")
    first = tok_from(authed.post(f"/admin/users/{sid}/reset-password", {"mode": "link"}).json["link"])
    second = tok_from(authed.post(f"/admin/users/{sid}/reset-password", {"mode": "link"}).json["link"])
    c = Client(app)
    assert c.get(f"/auth/reset/check?token={first}").json["valid"] is False
    assert c.get(f"/auth/reset/check?token={second}").json["valid"] is True


def test_reset_password_set_now(app, authed, staff):
    sid = uid(authed, "staff@test.io")
    r = authed.post(f"/admin/users/{sid}/reset-password", {"mode": "password", "password": "typed-by-admin-1"})
    assert r.json["temporary_password"] == "typed-by-admin-1"
    assert staff.get("/documents").status_code == 401
    assert Client(app).login(email="staff@test.io", pw="typed-by-admin-1").status_code == 200
    g = authed.post(f"/admin/users/{sid}/reset-password", {"mode": "password"}).json["temporary_password"]
    assert Client(app).login(email="staff@test.io", pw=g).status_code == 200
    assert authed.post(f"/admin/users/{sid}/reset-password", {"mode": "password", "password": "short"}).status_code == 422
    assert authed.post(f"/admin/users/{sid}/reset-password", {"mode": "nope"}).status_code == 422
    assert authed.post("/admin/users/99999/reset-password", {"mode": "link"}).status_code == 404


def test_password_never_leaks_into_logs(app, authed):
    sid = uid(authed, "staff@test.io")
    authed.post(f"/admin/users/{sid}/reset-password", {"mode": "password", "password": "super-secret-pw-1"})
    with app.app_context():
        assert not any("super-secret-pw-1" in str(r.context) for r in AppLog.query.all())


# ── 2FA / unlock / sessions ──────────────────────────────────
def _enable_2fa(c):
    from app import totp
    s = c.post("/profile/2fa/setup").json["secret"]
    assert c.post("/profile/2fa/enable", {"code": totp.code_at(s)}).status_code == 200


def test_reset_2fa(app, authed):
    s = Client(app); s.login(email="staff@test.io"); _enable_2fa(s)
    sid = uid(authed, "staff@test.io")
    assert next(u for u in authed.get("/admin/users").json["users"] if u["id"] == sid)["totp_enabled"] is True
    assert authed.post(f"/admin/users/{sid}/reset-2fa").status_code == 200
    with app.app_context():
        u = User.query.get(sid)
        assert u.totp_enabled_at is None and TotpRecoveryCode.query.filter_by(user_id=sid).count() == 0
    assert Client(app).login(email="staff@test.io").json.get("needs_2fa") is None
    assert authed.post(f"/admin/users/{sid}/reset-2fa").status_code == 409          # nothing to reset any more


def test_unlock_clears_throttle(app, authed):
    for _ in range(5):
        Client(app).login(email="staff@test.io", pw="wrong-password-1")
    assert Client(app).login(email="staff@test.io").status_code == 429
    assert authed.post(f"/admin/users/{uid(authed, 'staff@test.io')}/unlock").status_code == 200
    assert Client(app).login(email="staff@test.io").status_code == 200


def test_sessions_list_and_sign_out(app, authed, staff):
    sid = uid(authed, "staff@test.io")
    devs = authed.get(f"/admin/users/{sid}/devices").json["devices"]
    assert len(devs) == 1 and devs[0]["browser"]
    assert authed.delete(f"/admin/users/{sid}/devices/{devs[0]['id']}").status_code == 200
    assert staff.get("/documents").status_code == 401
    s2 = Client(app); s2.login(email="staff@test.io")
    assert authed.post(f"/admin/users/{sid}/sign-out").json["ended"] == 1
    assert s2.get("/documents").status_code == 401


# ── delete ───────────────────────────────────────────────────
def test_delete_user_keeps_or_reassigns_documents(app, authed, staff):
    sid = uid(authed, "staff@test.io")
    did = staff.post("/documents", {"data": doc(number="S-1")}).json["id"]
    me = uid(authed, "me@test.io")
    assert authed.delete(f"/admin/users/{sid}", json={"reassign_to": sid}).status_code == 422     # not to themself
    assert authed.delete(f"/admin/users/{sid}", json={"reassign_to": me}).status_code == 200
    with app.app_context():
        assert Document.query.get(did).created_by == me and User.query.get(sid) is None
    assert staff.get("/documents").status_code == 401
    assert Client(app).login(email="staff@test.io").status_code == 401
    assert authed.delete("/admin/users/99999").status_code == 404


def test_delete_without_reassign_clears_owner(app, authed, staff):
    sid = uid(authed, "staff@test.io")
    did = staff.post("/documents", {"data": doc(number="S-2")}).json["id"]
    assert authed.delete(f"/admin/users/{sid}").status_code == 200
    with app.app_context():
        assert Document.query.get(did).created_by is None
    assert authed.get(f"/documents/{did}").status_code == 200


# ── system, email, numbering, cleanup ────────────────────────
def test_system_status(authed):
    r = authed.get("/admin/system").json
    keys = {c["key"] for c in r["checks"]}
    assert {"db", "app_url", "mail", "pdf", "logs", "storage", "env"} <= keys
    assert next(c for c in r["checks"] if c["key"] == "db")["ok"] is True
    assert r["info"]["users"] == 2 and r["info"]["admins"] == 1


def test_test_email(authed):
    r = authed.post("/admin/test-email", {"to": "x@y.io"})
    assert r.status_code == 200 and r.json["sent"] is False             # log driver
    assert authed.post("/admin/test-email", {"to": "bad"}).status_code == 422


def test_numbering_counters(app, authed):
    authed.post("/numbers/next", {"type": "INVOICE"})
    authed.post("/numbers/next", {"type": "INVOICE"})
    rows = authed.get("/admin/numbering").json["counters"]
    row = next(r for r in rows if r["prefix"] == "INV")
    assert row["counter"] == 2 and row["next"].endswith("-3")
    assert authed.put(f"/admin/numbering/{row['id']}", {"counter": 40}).status_code == 200
    assert authed.get("/numbers/peek?type=INVOICE").json["counter"] == 41
    authed.post("/documents", {"data": doc(number=row["next"].replace("-3", "-45"))})
    again = next(r for r in authed.get("/admin/numbering").json["counters"] if r["prefix"] == "INV")
    assert again["highest_used"] == 45
    assert authed.put(f"/admin/numbering/{row['id']}", {"counter": 10}).status_code == 422     # would duplicate INV-…-45
    assert authed.put(f"/admin/numbering/{row['id']}", {"counter": "x"}).status_code == 422
    assert authed.put("/admin/numbering/9999", {"counter": 1}).status_code == 404


def test_cleanup_removes_only_clutter(app, authed):
    from datetime import timedelta
    from app.models import PasswordReset
    from app.util import now
    with app.app_context():
        old = now() - timedelta(days=2)
        db.session.add(AuthDevice(user_id=1, selector="x" * 24, token_hash="h" * 64, expires_at=old, auth_version=1))
        db.session.add(PasswordReset(user_id=1, token_hash="a" * 64, expires_at=old))
        db.session.add(AppLog(level="INFO", event="ancient", logged_at=now() - timedelta(days=400)))
        db.session.commit()
    r = authed.post("/admin/cleanup", {"log_days": 90}).json["removed"]
    assert r["sessions"] == 1 and r["reset_links"] == 1 and r["log_rows"] >= 1
    assert authed.get("/documents").status_code == 200                  # live session untouched


# ── complete backup ──────────────────────────────────────────
def test_encrypted_backup_roundtrip_with_users_and_notes(app, authed, staff):
    staff.post("/notes", {"title": "t", "body": "from staff"})
    authed.post("/documents", {"data": doc(number="B-1")})
    pw = "backup-pass"
    blob = authed.post("/settings/export/encrypted", {"passphrase": pw}).json
    plain = authed.post("/settings/export").json
    assert "users" not in plain and "notes" not in plain                   # the readable export never carries accounts
    assert "password_hash" not in str(blob)
    with app.app_context():
        for m in (Document,):
            m.query.delete()
        from app.models import Note
        Note.query.delete()
        User.query.filter_by(email="staff@test.io").delete()
        db.session.commit()
    res = authed.post("/settings/import", {"payload": blob, "passphrase": pw}).json["results"]
    assert res["users"]["imported"] == 1 and res["users"]["skipped"] == 1       # me@ already exists, staff@ restored
    assert res["notes"]["imported"] == 1 and res["documents"]["imported"] == 1
    assert Client(app).login(email="staff@test.io").status_code == 200        # restored password hash works
    again = authed.post("/settings/import", {"payload": blob, "passphrase": pw}).json["results"]
    assert again["users"]["imported"] == 0 and again["notes"]["imported"] == 0 and again["documents"]["imported"] == 0


def test_backup_without_private_data(authed):
    blob = authed.post("/settings/export/encrypted", {"passphrase": "abcd", "include_private": False}).json
    res = authed.post("/settings/import", {"payload": blob, "passphrase": "abcd"}).json["results"]
    assert "users" not in res and "notes" not in res


def test_import_rejects_bad_user_rows(authed):
    p = {"format": "doceditor-export", "version": 2, "users": [{"email": "bad", "password_hash": "x"},
         {"email": "ok@x.io", "password_hash": "not-a-bcrypt-hash"}]}
    r = authed.post("/settings/import", {"payload": p}).json["results"]["users"]
    assert r["failed"] == 2 and r["imported"] == 0


def test_cli_reset_password(app):
    out = app.test_cli_runner().invoke(args=["reset-password", "staff@test.io", "--password", "cli-new-password-1"])
    assert out.exit_code == 0 and Client(app).login(email="staff@test.io", pw="cli-new-password-1").status_code == 200

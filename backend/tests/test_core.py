import base64
import concurrent.futures
import json
import re
import time

import pytest

from app import crypto, totp
from app.extensions import db
from app.models import AuthDevice, Document, User
from app.services import data as D, rendering as R


def doc(**kw):
    import conftest
    with conftest.APP.app_context():
        d = D.default_document("INVOICE")
    d.update(number="INV-1", customer={"name": "Pureture", "address": "1 rue", "city": "Paris", "contact": "", "phone": "", "vat": ""},
             items=[{"name": "A", "unit_price": 300, "qty": 2}, {"name": "B", "unit_price": 150, "qty": 1, "is_free": True}], vat_rate=20)
    d.update(kw)
    return d


# ── crypto ──────────────────────────────────────────────────
def test_crypto_roundtrip_and_plaintext_passthrough(app):
    with app.app_context():
        c = crypto.encrypt("héllo")
        assert c != "héllo" and crypto.decrypt(c) == "héllo"
        assert crypto.decrypt("plain text") == "plain text"
        assert crypto.encrypt("") == ""


def test_decrypts_php_ciphertext(app):
    """Ciphertext produced by PHP's sodium_crypto_secretbox with the same key."""
    import subprocess, shutil
    if not shutil.which("php"):
        pytest.skip("php missing")
    with app.app_context():
        key = app.config["APP_KEY"]
    out = subprocess.check_output(["php", "-r", f'$k=base64_decode("{key}");$n=random_bytes(24);echo base64_encode($n.sodium_crypto_secretbox("Zażółć PHP→Py",$n,$k));']).decode()
    with app.app_context():
        assert crypto.decrypt(out) == "Zażółć PHP→Py"
        py = crypto.encrypt("Py→PHP")
    back = subprocess.check_output(["php", "-r", f'$k=base64_decode("{key}");$r=base64_decode("{py}");echo sodium_crypto_secretbox_open(substr($r,24),substr($r,0,24),$k);']).decode()
    assert back == "Py→PHP"


def test_php_bcrypt_hash_logs_in(app, cl):
    import subprocess, shutil
    if not shutil.which("php"):
        pytest.skip("php missing")
    h = subprocess.check_output(["php", "-r", 'echo password_hash("from-php-pass1", PASSWORD_DEFAULT);']).decode()
    assert h.startswith("$2y$")
    with app.app_context():
        User.query.first().password_hash = h
        db.session.commit()
    assert cl.login(pw="from-php-pass1").status_code == 200


# ── auth ────────────────────────────────────────────────────
def test_login_bad_password_and_throttle(cl):
    for _ in range(5):
        assert cl.login(pw="nope-nope-nope").status_code == 401
    r = cl.login()                                   # right password but throttled
    assert r.status_code == 429


def test_requires_auth_and_csrf(cl):
    assert cl.get("/documents").status_code == 401
    cl.login()
    assert cl.get("/documents").status_code == 200
    assert cl.post("/documents", {"type": "QUOTE"}, csrf=False).status_code == 403
    assert cl.post("/documents", {"type": "QUOTE"}).status_code == 201


def test_cookies_are_httponly(cl):
    r = cl.login(remember=True)
    sc = r.headers.getlist("Set-Cookie")
    assert any(c.startswith("de_access=") and "HttpOnly" in c for c in sc)
    assert any(c.startswith("de_refresh=") and "HttpOnly" in c and "Max-Age" in c for c in sc)
    assert any(c.startswith("de_csrf=") and "HttpOnly" not in c for c in sc)


def test_refresh_rotation_and_theft_detection(app, cl):
    cl.login(remember=True)
    old = cl.c.get_cookie("de_refresh", path="/api/v1/auth").value
    r = cl.post("/auth/refresh", csrf=False)
    assert r.status_code == 200
    new = cl.c.get_cookie("de_refresh", path="/api/v1/auth").value
    assert new != old
    # grace window: the old value still works once
    cl.c.set_cookie("de_refresh", old, path="/api/v1/auth")
    assert cl.post("/auth/refresh", csrf=False).status_code == 200
    # after the grace window a replayed old token = theft: device is revoked
    with app.app_context():
        dev = AuthDevice.query.first()
        dev.prev_valid_until = dev.prev_valid_until.replace(year=2000) if dev.prev_valid_until else None
        dev.prev_hash = __import__("hashlib").sha256(old.split(".")[1].encode()).hexdigest()
        db.session.commit()
    cl.c.set_cookie("de_refresh", old, path="/api/v1/auth")
    assert cl.post("/auth/refresh", csrf=False).status_code == 401
    with app.app_context():
        assert AuthDevice.query.count() == 0


def test_access_expiry_signals_refresh(app, cl):
    cl.login()
    app.config["ACCESS_TTL"] = -10
    cl.post("/auth/refresh", csrf=False)             # reissue with already-expired access
    r = cl.get("/documents")
    assert r.status_code == 401 and r.json["code"] == "token_expired"


def test_revoked_device_is_logged_out_immediately(app, cl):
    cl.login()
    with app.app_context():
        AuthDevice.query.delete()
        db.session.commit()
    assert cl.get("/documents").status_code == 401


def test_fingerprint_mismatch_rejected(cl):
    cl.login(remember=True)
    r = cl.c.post("/api/v1/auth/refresh", headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Firefox/121.0"})
    assert r.status_code == 401


def test_devices_list_revoke_and_password_change(app):
    from conftest import Client
    a, b = Client(app), Client(app)
    a.login(); b.login()
    devs = a.get("/profile").json["devices"]
    assert len(devs) == 2 and sum(d["current"] for d in devs) == 1
    other = next(d for d in devs if not d["current"])
    assert a.delete(f"/profile/devices/{other['id']}").status_code == 200
    assert b.get("/documents").status_code == 401
    b.login()
    assert a.post("/profile/devices/revoke-others").status_code == 200
    assert b.get("/documents").status_code == 401 and a.get("/documents").status_code == 200
    r = a.put("/profile/password", {"current_password": "correct-horse-1", "new_password": "another-long-pass", "confirm_password": "another-long-pass"})
    assert r.status_code == 200 and a.get("/documents").status_code == 200


# ── forgot / reset ──────────────────────────────────────────
def _mail_link(app):
    with app.app_context():
        from app.models import AppLog
        row = AppLog.query.filter_by(event="mail.log_driver").order_by(AppLog.id.desc()).first()
        return re.search(r"token=([a-f0-9]{64})", row.context["body"]).group(1) if row else None


def test_forgot_reset_flow(app, cl):
    r = cl.post("/auth/forgot", {"email": "nobody@x.io"})
    assert r.status_code == 200 and _mail_link(app) is None
    r2 = cl.post("/auth/forgot", {"email": "me@test.io"})
    assert r2.json["message"] == r.json["message"]
    tok = _mail_link(app)
    assert tok and cl.get(f"/auth/reset/check?token={tok}").json["valid"]
    assert cl.post("/auth/reset", {"token": tok, "password": "short", "confirm_password": "short"}).status_code == 422
    ok = cl.post("/auth/reset", {"token": tok, "password": "brand-new-password", "confirm_password": "brand-new-password"})
    assert ok.status_code == 200
    assert cl.post("/auth/reset", {"token": tok, "password": "brand-new-password2", "confirm_password": "brand-new-password2"}).status_code == 400
    assert cl.login(pw="brand-new-password").status_code == 200


def test_reset_link_expires(app, cl):
    cl.post("/auth/forgot", {"email": "me@test.io"})
    tok = _mail_link(app)
    from app.models import PasswordReset
    from datetime import timedelta
    with app.app_context():
        r = PasswordReset.query.first(); r.expires_at = r.expires_at - timedelta(minutes=16); db.session.commit()
    assert cl.get(f"/auth/reset/check?token={tok}").json["valid"] is False


def test_forgot_throttle(app, cl):
    for _ in range(5):
        cl.post("/auth/forgot", {"email": "me@test.io"})
    from app.models import PasswordReset
    with app.app_context():
        assert PasswordReset.query.count() == 3      # only 3 per email per hour reach the mailer


# ── TOTP ────────────────────────────────────────────────────
def test_totp_rfc6238_vectors():
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp._hotp(secret, 59 // 30) == "287082"
    assert totp.code_at(secret, 1111111109) == "081804"


def _enable_2fa(cl):
    s = cl.post("/profile/2fa/setup").json["secret"]
    r = cl.post("/profile/2fa/enable", {"code": totp.code_at(s)})
    assert r.status_code == 200, r.json
    return s, r.json["recovery_codes"]


def _reset_step(app):
    with app.app_context():
        u = User.query.first(); u.totp_last_step = 0; db.session.commit()


def test_2fa_login_totp_replay_and_recovery(app, cl):
    cl.login()
    secret, codes = _enable_2fa(cl)
    assert len(codes) == 10
    cl.post("/auth/logout")
    r = cl.login()
    assert r.json["needs_2fa"] is True and cl.get("/documents").status_code == 401
    assert cl.post("/auth/2fa/verify", {"code": "000000"}).status_code == 401
    code = totp.code_at(secret)
    # the code used during enable is the same time-step => replay protection must refuse it
    assert cl.post("/auth/2fa/verify", {"code": code}).status_code == 401
    _reset_step(app)
    assert cl.post("/auth/2fa/verify", {"code": code}).status_code == 200
    assert cl.get("/documents").status_code == 200
    cl.post("/auth/logout"); cl.login()
    assert cl.post("/auth/2fa/verify", {"code": codes[0]}).status_code == 200
    cl.post("/auth/logout"); cl.login()
    assert cl.post("/auth/2fa/verify", {"code": codes[0]}).status_code == 401   # single use


def test_2fa_lockout(app, cl):
    cl.login(); _enable_2fa(cl); cl.post("/auth/logout")
    cl.login()
    for _ in range(10):
        cl.post("/auth/2fa/verify", {"code": "111111"})
    assert cl.post("/auth/2fa/verify", {"code": "111111"}).status_code == 429


def test_2fa_disable_needs_password_and_code(app, cl):
    cl.login(); secret, _ = _enable_2fa(cl)
    assert cl.post("/profile/2fa/disable", {"current_password": "bad", "code": "x"}).status_code == 403
    _reset_step(app)
    r = cl.post("/profile/2fa/disable", {"current_password": "correct-horse-1", "code": totp.code_at(secret)})
    assert r.status_code == 200 and r.json["user"]["totp_enabled"] is False


# ── numbering ───────────────────────────────────────────────
def test_numbering_sequence_and_prefix(authed):
    a = authed.post("/numbers/next", {"type": "INVOICE"}).json
    b = authed.post("/numbers/next", {"type": "INVOICE"}).json
    q = authed.post("/numbers/next", {"type": "QUOTE"}).json
    assert re.fullmatch(r"INV-\d{8}-1", a["number"]) and b["counter"] == 2 and q["number"].startswith("QUO-")
    assert authed.get("/numbers/peek?type=INVOICE").json["counter"] == 3
    assert authed.post("/numbers/next", {"type": "DELIVERY NOTE"}).json["prefix"] == "DLV"
    assert authed.post("/numbers/next", {"type": "Weird Thing"}).json["prefix"] == "INV"   # unknown type -> invoice pack, as in PHP


def test_numbering_concurrent_unique(app):
    with app.app_context():
        def one(_):
            with app.app_context():
                return D.next_number("INVOICE")["counter"]
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            res = list(ex.map(one, range(40)))
    assert sorted(res) == list(range(1, 41))


# ── documents ───────────────────────────────────────────────
def test_document_crud_encrypted_at_rest_and_customer_upsert(app, authed):
    r = authed.post("/documents", {"data": doc()})
    did = r.json["id"]
    with app.app_context():
        row = db.session.get(Document, did)
        assert "Pureture" not in row.data and "Pureture" not in row.customer
        assert row.number == "INV-1" and row.status == "draft" and row.template_id == "invoice"
    assert authed.get("/customers").json["customers"][0]["name"] == "Pureture"
    d = doc(customer={"name": "pureture", "address": "NEW", "city": "", "contact": "", "phone": "", "vat": ""})
    assert authed.put(f"/documents/{did}", {"data": d, "status": "final"}).status_code == 200
    cs = authed.get("/customers").json["customers"]
    assert len(cs) == 1 and cs[0]["address"] == "NEW"
    got = authed.get(f"/documents/{did}").json["document"]
    assert got["status"] == "final" and got["data"]["customer"]["address"] == "NEW"
    assert authed.delete(f"/documents/{did}").status_code == 200
    assert authed.get(f"/documents/{did}").status_code == 404


def test_invalid_date_falls_back_to_today(authed):
    did = authed.post("/documents", {"data": doc(date="2026-13-45")}).json["id"]
    from datetime import date
    assert authed.get(f"/documents/{did}").json["document"]["date"] == date.today().isoformat()


def test_list_filters(authed):
    authed.post("/documents", {"data": doc(number="INV-A", date="2026-01-10")})
    authed.post("/documents", {"data": doc(type="QUOTE", number="QUO-B", date="2026-03-10", customer={"name": "Zeta Corp"})})
    L = lambda q: [d["number"] for d in authed.get("/documents?" + q).json["documents"]]
    assert L("") == ["QUO-B", "INV-A"]
    assert L("type=QUOTE") == ["QUO-B"] and L("q=zeta") == ["QUO-B"] and L("q=inv-a") == ["INV-A"]
    assert L("date_from=2026-02-01") == ["QUO-B"] and L("date_to=2026-02-01") == ["INV-A"]
    assert L("status=paid") == []


def test_duplicate(authed):
    did = authed.post("/documents", {"data": doc()}).json["id"]
    nid = authed.post(f"/documents/{did}/duplicate").json["id"]
    assert authed.get(f"/documents/{nid}").json["document"]["number"] == "INV-1-COPY"


def test_convert_quote_and_409(authed):
    qid = authed.post("/documents", {"data": doc(type="QUOTE", number="QUO-9", amount_paid=50, show_amount_paid=True, due_date="2026-05-05")}).json["id"]
    r = authed.post(f"/documents/{qid}/convert", {})
    assert r.status_code == 201 and r.json["number"].startswith("INV-")
    inv = authed.get(f"/documents/{r.json['id']}").json["document"]
    assert inv["type"] == "INVOICE" and inv["data"]["quote_ref"] == "QUO-9" and inv["data"]["amount_paid"] == 0 and inv["data"]["due_date"] == ""
    dup = authed.post(f"/documents/{qid}/convert", {})
    assert dup.status_code == 409 and dup.json["code"] == "already_converted" and dup.json["invoices"] == [r.json["number"]]
    assert authed.post(f"/documents/{qid}/convert", {"force": True}).status_code == 201
    iid = authed.post("/documents", {"data": doc()}).json["id"]
    assert authed.post(f"/documents/{iid}/convert", {}).status_code == 422


def test_import_rules(authed):
    old = {"type": "INVOICE", "number": "OLD-1", "date": "2025-02-02", "service_date": "2025-01-01",
           "customer": {"name": "Acme"}, "items": []}
    entry = {"data": old, "status": "paid", "created_at": "2025-02-03 10:00:00"}
    r1 = authed.post("/documents/import", {"documents": [entry, "junk", {"foo": 1}]}).json
    assert (r1["imported"], r1["skipped"], r1["failed"]) == (1, 0, 2)
    assert authed.post("/documents/import", {"documents": [entry]}).json["skipped"] == 1
    d = authed.get("/documents").json["documents"][0]
    assert d["status"] == "paid" and d["created_at"].startswith("2025-02-03")
    full = authed.get(f"/documents/{d['id']}").json["document"]["data"]
    assert full["service_date_start"] == "2025-01-01" and "service_date" not in full
    assert authed.get("/customers").json["customers"][0]["name"] == "Acme"
    assert authed.post("/documents/import", {"documents": [entry] * 201}).status_code == 413


def test_customers_items_crud_import(authed):
    c = authed.post("/customers", {"name": " Bob ", "city": "Lyon"}).json["customer"]
    assert c["name"] == "Bob" and authed.post("/customers", {"name": ""}).status_code == 422
    assert authed.put(f"/customers/{c['id']}", {"name": "Bob2"}).json["customer"]["name"] == "Bob2"
    r = authed.post("/customers/import", {"customers": [{"name": "bob2"}, {"name": "Eve"}, {"x": 1}]}).json
    assert (r["imported"], r["skipped"], r["failed"]) == (1, 1, 1)
    i = authed.post("/items", {"reference": "R1", "title": "T", "price": "12.5"}).json["item"]
    assert i["price"] == 12.5 and authed.post("/items", {"title": "x"}).status_code == 422
    r = authed.post("/items/import", {"items": [{"reference": "r1", "title": "dup"}, {"reference": "R2", "title": "N", "price": "abc"}]}).json
    assert (r["imported"], r["skipped"]) == (1, 1)
    assert [x["price"] for x in authed.get("/items?q=R2").json["items"]] == [0.0]
    assert authed.delete(f"/items/{i['id']}").status_code == 200
    assert authed.get("/customers/export").json["count"] == 2


# ── templates + rendering ───────────────────────────────────
def test_templates_listing(authed):
    ids = [t["id"] for t in authed.get("/templates").json["templates"]]
    assert ids == ["invoice", "quote", "delivery-note", "proforma", "credit-note"]
    t = authed.get("/templates/delivery-note").json
    assert t["template"]["features"]["show_prices"] is False and t["defaults"]["type"] == "DELIVERY NOTE"
    assert authed.get("/templates/..%2f..%2fetc").status_code == 404


def test_totals_and_render(authed):
    html = authed.post("/render", {"data": doc()}).json["html"]
    assert "€ 600.00" in html and "€ 120.00" in html and "€ 720.00" in html and "offert" in html and "VAT (20%)" in html
    assert "<style>" in html and "Bill To" in html


def test_render_paid_balance_and_money_format(authed):
    html = authed.post("/render", {"data": doc(vat_rate=0, items=[{"name": "x", "unit_price": 1234567.891, "qty": 1}], show_amount_paid=True, amount_paid=100)}).json["html"]
    assert "€ 1 234 567.89" in html and "Amount Paid" in html and "€ 1 234 467.89" in html


def test_delivery_note_hides_prices_shows_signature(authed):
    import conftest
    with conftest.APP.app_context():
        d = D.default_document("DELIVERY NOTE")
    d.update(number="DLV-1", carrier="DHL", items=[{"name": "Box", "qty": 3, "unit_price": 9}])
    html = authed.post("/render", {"data": d}).json["html"]
    assert "Deliver To" in html and "DHL" in html and "Received by" in html and "Unit Price" not in html and "Subtotal" not in html


def test_render_escapes_hostile_values(authed):
    evil = '<script>alert(1)</script>'
    html = authed.post("/render", {"data": doc(notes=evil, customer={"name": evil}, items=[{"name": evil, "qty": 1}])}).json["html"]
    assert "<script>alert(1)" not in html and "&lt;script&gt;" in html


def test_render_sandbox_not_user_controlled(authed):
    html = authed.post("/render", {"data": doc(notes="{{ 7*7 }}")}).json["html"]
    assert "{{ 7*7 }}" in html and "49" not in html.split("Notes")[1][:80]


# ── notes, logs, settings ───────────────────────────────────
def test_notes_and_logs(authed):
    assert authed.post("/notes", {"body": ""}).status_code == 422
    nid = authed.post("/notes", {"body": "hi", "images": ["data:image/png;base64,AAA", "evil"]}).json["id"]
    n = authed.get("/notes").json["notes"][0]
    assert n["images"] == ["data:image/png;base64,AAA"] and n["user_email"] == "me@test.io"
    authed.delete(f"/notes/{nid}")
    lg = authed.get("/logs?level=INFO").json
    assert lg["files"] and any("login.success" in l for l in lg["lines"])
    assert authed.get("/logs/download?file=../../etc/passwd").status_code == 404


def test_settings_export_import_roundtrip(app, authed):
    authed.post("/documents", {"data": doc()})
    authed.post("/items", {"reference": "R1", "title": "T"})
    plain = authed.post("/settings/export").json
    assert plain["counts"] == {"documents": 1, "customers": 1, "items": 1}
    enc = authed.post("/settings/export/encrypted", {"passphrase": "s3cret"}).json
    assert enc["format"] == "doceditor-encrypted" and "Pureture" not in json.dumps(enc)
    with app.app_context():
        Document.query.delete(); db.session.commit()
    bad = authed.post("/settings/import", {"payload": enc, "passphrase": "wrong"})
    assert bad.status_code == 422 and bad.json["code"] == "decrypt_failed"
    ok = authed.post("/settings/import", {"payload": enc, "passphrase": "s3cret"}).json
    assert ok["results"]["documents"]["imported"] == 1 and ok["results"]["customers"]["skipped"] == 1
    assert authed.get("/settings/stats").json["stats"]["documents"] == 1


def test_encrypted_export_is_php_compatible(app, authed):
    import shutil, subprocess
    if not shutil.which("php"):
        pytest.skip("php missing")
    authed.post("/items", {"reference": "R1", "title": "T"})
    enc = authed.post("/settings/export/encrypted", {"passphrase": "s3cret"}).json
    code = ('$k=sodium_crypto_generichash("s3cret","doceditor-export-v1",32);'
            f'echo sodium_crypto_secretbox_open(base64_decode("{enc["data"]}"),base64_decode("{enc["nonce"]}"),$k);')
    out = json.loads(subprocess.check_output(["php", "-r", code]))
    assert out["items"][0]["reference"] == "R1"


def test_email_pdf_unavailable_or_sent(authed):
    did = authed.post("/documents", {"data": doc()}).json["id"]
    r = authed.post(f"/documents/{did}/email", {"to": "bad"})
    assert r.status_code == 422
    r = authed.post(f"/documents/{did}/email", {"to": "x@y.io"})
    assert r.status_code in (200, 501)


def test_default_document(authed):
    d = authed.get("/documents/default?type=credit-note").json["data"]
    assert d["type"] == "CREDIT-NOTE"
    q = authed.get("/documents/default?type=QUOTE").json["data"]
    assert q["balance_label"] == "TOTAL" and q["template_id"] == "quote"


def test_session_survives_2fa_enable(app, cl):
    cl.login()
    _enable_2fa(cl)
    assert cl.get("/documents").status_code == 200
    assert cl.get("/profile").status_code == 200


def test_render_page_includes_base_stylesheet(app):
    from app.services import rendering as R
    with app.app_context():
        html = R.render_page({"type": "INVOICE", "items": []})
    assert ".page" in html and "doc-header" in html and "--primary" in html

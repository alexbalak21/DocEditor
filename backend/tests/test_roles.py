"""Admin / user roles: what each account may do."""
import pytest

import conftest
from app.models import User
from app.extensions import db

ADMIN_ONLY = [
    ("get", "/settings/stats"), ("post", "/settings/export"), ("get", "/logs"), ("get", "/logs/download"),
    ("get", "/documents/export"), ("get", "/customers/export"), ("get", "/items/export"),
    ("post", "/documents/import"), ("post", "/customers/import"), ("post", "/items/import"),
    ("post", "/settings/import"), ("post", "/settings/export/encrypted"),
]


def test_session_exposes_role(authed, staff):
    assert authed.get("/auth/session").json["user"]["role"] == "admin"
    assert staff.get("/auth/session").json["user"]["role"] == "user"


@pytest.mark.parametrize("method,url", ADMIN_ONLY)
def test_admin_only_endpoints_refuse_users(staff, method, url):
    r = getattr(staff, method)(url, json={}) if method == "post" else staff.get(url)
    assert r.status_code == 403 and r.json["code"] == "forbidden", (url, r.status_code, r.json)


def test_admin_can_use_admin_endpoints(authed):
    assert authed.get("/settings/stats").status_code == 200
    assert authed.get("/documents/export").status_code == 200
    assert authed.get("/logs").status_code == 200


def test_user_can_do_the_daily_work(staff):
    d = staff.post("/documents", {"type": "INVOICE"})
    assert d.status_code == 201
    did = d.json["id"]
    assert staff.put(f"/documents/{did}", {"data": {**staff.get(f"/documents/{did}").json["document"]["data"], "notes": "x"}}).status_code == 200
    assert staff.post(f"/documents/{did}/duplicate").status_code == 201
    assert staff.post("/render", {"data": staff.get(f"/documents/{did}").json["document"]["data"]}).status_code == 200
    assert staff.post("/customers", {"name": "Acme"}).status_code == 201
    assert staff.post("/items", {"reference": "T-1", "title": "Thing", "price": 5}).status_code == 201
    assert staff.get("/customers").status_code == 200 and staff.get("/items").status_code == 200
    assert staff.get("/notes").status_code == 403 and staff.post("/notes", {"body": "hi"}).status_code == 201   # may write, not read others' notes


def test_user_cannot_delete_customers_or_items(authed, staff):
    cid = authed.post("/customers", {"name": "Keep Me"}).json["customer"]["id"]
    iid = authed.post("/items", {"reference": "K-1", "title": "Keep Item", "price": 1}).json["item"]["id"]
    assert staff.delete(f"/customers/{cid}").status_code == 403
    assert staff.delete(f"/items/{iid}").status_code == 403
    assert authed.delete(f"/customers/{cid}").status_code == 200
    assert authed.delete(f"/items/{iid}").status_code == 200


def test_user_deletes_only_own_drafts(authed, staff):
    own = staff.post("/documents", {"type": "INVOICE"}).json["id"]
    others = authed.post("/documents", {"type": "INVOICE"}).json["id"]
    assert staff.delete(f"/documents/{others}").status_code == 403           # someone else's
    assert staff.put(f"/documents/{own}", {"data": staff.get(f"/documents/{own}").json["document"]["data"], "status": "final"}).status_code == 200
    assert staff.delete(f"/documents/{own}").status_code == 403              # own, but no longer a draft
    assert authed.delete(f"/documents/{own}").status_code == 200             # admin can delete anything
    own2 = staff.post("/documents", {"type": "QUOTE"}).json["id"]
    assert staff.delete(f"/documents/{own2}").status_code == 200             # own draft
    assert staff.get(f"/documents/{others}").json["document"]["created_by"] is not None


def test_demotion_takes_effect_on_the_next_request(authed):
    assert authed.get("/settings/stats").status_code == 200
    with conftest.APP.app_context():
        u = User.query.filter_by(email="me@test.io").first()
        u.role = "user"
        db.session.commit()
    r = authed.get("/settings/stats")
    assert r.status_code == 403


def test_role_cannot_be_changed_through_the_profile(staff):
    staff.put("/profile", {"name": "Staff", "email": "staff@test.io", "role": "admin"})
    assert staff.get("/auth/session").json["user"]["role"] == "user"
    assert staff.get("/settings/stats").status_code == 403


def test_cli_roles(app):
    runner = app.test_cli_runner()
    r = runner.invoke(args=["set-role", "me@test.io", "user"])
    assert "last administrator" in r.output
    assert runner.invoke(args=["set-role", "staff@test.io", "admin"]).exit_code == 0
    assert runner.invoke(args=["set-role", "me@test.io", "user"]).exit_code == 0
    r = runner.invoke(args=["create-user", "--name", "Third", "--email", "third@test.io", "--password", "correct-horse-22"])
    assert "role: user" in r.output          # only the very first account defaults to admin

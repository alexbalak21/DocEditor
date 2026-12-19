import base64
import os

import pytest

os.environ.setdefault("DB_URL", "mysql+pymysql://de:depw@localhost/doceditor_test?charset=utf8mb4")

from app import create_app, crypto  # noqa: E402
from app.extensions import db  # noqa: E402
from app.util import statements  # noqa: E402
from app.models import User  # noqa: E402
from app.services import accounts  # noqa: E402

KEY = base64.b64encode(b"k" * 32).decode()
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/120.0 Safari/537.36"}


@pytest.fixture()
def app(tmp_path):
    a = create_app({"TESTING": True, "APP_KEY": KEY, "SECRET_KEY": "test-secret-key-0123456789abcdef0123",
                    "SQLALCHEMY_DATABASE_URI": os.environ["DB_URL"], "LOG_DIR": str(tmp_path),
                    "MAIL_DRIVER": "log", "APP_URL": "http://localhost:5173", "COOKIE_SECURE": "false"})
    with a.app_context():
        raw = db.engine.raw_connection()
        cur = raw.cursor()
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        cur.execute("SHOW TABLES")
        for (t,) in cur.fetchall():
            cur.execute(f"DROP TABLE `{t}`")
        cur.execute("SET FOREIGN_KEY_CHECKS=1")
        raw.commit()
        import re
        sql = open(os.path.join(a.config["ROOT"], "schema.sql")).read()
        for st in statements(sql):
            cur.execute(st)
        raw.commit()
        raw.close()
        db.session.add(User(name="Test", email="me@test.io", role="admin", password_hash=accounts.hash_password("correct-horse-1")))
        db.session.add(User(name="Staff", email="staff@test.io", role="user", password_hash=accounts.hash_password("correct-horse-1")))
        db.session.commit()
        db.session.remove()
    globals()["APP"] = a
    yield a


class Client:
    def __init__(self, app):
        self.c = app.test_client()

    def req(self, method, url, json=None, csrf=True, **kw):
        h = dict(UA, **kw.pop("headers", {}))
        tok = self.c.get_cookie("de_csrf")  # path "/"
        if csrf and tok:
            h["X-CSRF-Token"] = tok.value
        return getattr(self.c, method)("/api/v1" + url, json=json, headers=h, **kw)

    def get(self, u, **k): return self.req("get", u, **k)
    def post(self, u, json=None, **k): return self.req("post", u, json=json, **k)
    def put(self, u, json=None, **k): return self.req("put", u, json=json, **k)
    def delete(self, u, **k): return self.req("delete", u, **k)

    def login(self, remember=False, pw="correct-horse-1", email="me@test.io"):
        return self.post("/auth/login", {"email": email, "password": pw, "remember": remember})


@pytest.fixture()
def cl(app):
    return Client(app)


@pytest.fixture()
def staff(app):
    """A client signed in as the plain (non-admin) account."""
    c = Client(app)
    assert c.login(email="staff@test.io").status_code == 200
    return c


@pytest.fixture()
def authed(cl):
    r = cl.login()
    assert r.status_code == 200, r.json
    return cl

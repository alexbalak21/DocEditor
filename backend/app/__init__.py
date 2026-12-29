import os
from urllib.parse import urlparse

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from .config import Config
from .extensions import db
from .util import ApiError


def _mount_under_prefix(app):
    """Serve under the path of APP_URL (e.g. /doc-editor), whether or not the host already strips it."""
    prefix = urlparse(app.config.get("APP_URL") or "").path.rstrip("/")
    if not prefix:
        return
    inner = app.wsgi_app

    def middleware(environ, start_response):
        path = environ.get("PATH_INFO", "")
        if not environ.get("SCRIPT_NAME", "").rstrip("/"):
            environ["SCRIPT_NAME"] = prefix
        if path == prefix or path.startswith(prefix + "/"):
            environ["PATH_INFO"] = path[len(prefix):] or "/"
        return inner(environ, start_response)

    app.wsgi_app = middleware


def create_app(overrides=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    app.config.update(overrides or {})
    if not app.config["SECRET_KEY"]:
        if app.config["APP_ENV"] == "production" and not app.config.get("TESTING") and not app.config.get("DEMO_MODE"):
            raise RuntimeError("SECRET_KEY is not set (see .env.example).")
        app.config["SECRET_KEY"] = "dev-only-insecure-key-0123456789abcdef"
    if app.config.get("DEMO_MODE"):
        if not app.config.get("APP_KEY"):        # the data is fictional, so a fixed public key is fine
            import base64
            app.config["APP_KEY"] = base64.b64encode(b"docedit-public-demo-key-32-bytes"[:32]).decode()
        app.config["COOKIE_SECURE"] = "false"
        if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
            os.makedirs(os.path.join(app.config["ROOT"], "storage"), exist_ok=True)
            app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"connect_args": {"timeout": 20}}
    db.init_app(app)
    _mount_under_prefix(app)

    from .api import auth, documents, misc
    for m in (auth, documents, misc):
        app.register_blueprint(m.bp, url_prefix="/api/v1")

    @app.errorhandler(ApiError)
    def _api_error(e):
        return jsonify({"ok": False, "error": e.message, "code": e.code, "details": e.extra or None, **e.extra}), e.status

    @app.errorhandler(HTTPException)
    def _http_error(e):
        return jsonify({"ok": False, "error": e.description, "code": e.name.lower().replace(" ", "_")}), e.code

    @app.errorhandler(Exception)
    def _crash(e):
        from . import util
        db.session.rollback()
        util.error("exception", error=f"{type(e).__name__}: {e}")
        if app.config.get("TESTING"):
            import traceback; traceback.print_exc()
        return jsonify({"ok": False, "error": "Server error.", "code": "server_error"}), 500

    @app.after_request
    def _headers(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        r.headers.setdefault("Referrer-Policy", "same-origin")
        if r.mimetype == "application/json" or r.mimetype == "text/html" and "/api/" in (r.headers.get("X-Path") or ""):
            r.headers["Cache-Control"] = "no-store"
        return r

    from . import spa
    spa.register(app)

    if app.config.get("DEMO_MODE"):
        from . import demo
        demo.init_app(app)

    from . import cli
    cli.register(app)
    return app

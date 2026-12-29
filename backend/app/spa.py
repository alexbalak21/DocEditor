"""Serves the built Vue app (backend/static) and handles page redirects."""
import os

from flask import abort, make_response, redirect, request, send_from_directory
from markupsafe import escape


def register(app):
    dist = app.config.get("SPA_DIST") or os.path.join(app.config["ROOT"], "static")
    if not os.path.isfile(os.path.join(dist, "index.html")):
        app.logger.warning("No frontend build in %s (run: npm run build in frontend/).", dist)
        return

    def root() -> str:
        return request.script_root.rstrip("/") + "/"

    def index():
        with open(os.path.join(dist, "index.html"), encoding="utf-8") as f:
            html = f.read()
        # must come before the first relative URL in <head>
        html = html.replace("<head>", f'<head>\n    <base href="{escape(root())}">', 1)
        resp = make_response(html)
        resp.headers["Cache-Control"] = "no-cache"      # a new build is picked up immediately
        return resp

    @app.get("/")
    def home():
        return redirect(root() + "documents")

    @app.get("/index.html")
    def index_html():
        return redirect(root(), code=301)

    @app.get("/<path:path>")
    def spa(path):
        if path == "api" or path.startswith("api/"):
            abort(404)                                   # JSON 404 from the error handler
        if os.path.isfile(os.path.join(dist, path)):
            resp = send_from_directory(dist, path)
            if path.startswith("assets/"):               # hashed file names never change
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return resp
        if path.startswith("assets/") or "." in path.rsplit("/", 1)[-1]:
            abort(404)                                   # a missing file is not a page
        if path.endswith("/"):
            query = request.query_string.decode()
            return redirect(root() + path.strip("/") + ("?" + query if query else ""), code=301)
        return index()                                   # client-side route (Vue Router)

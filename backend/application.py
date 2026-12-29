"""Entry point of the application.

alwaysdata (Python WSGI):  Application path = doc-editor/application.py:app
Run locally:               python application.py
"""
import os
import sys

# make the "app" package importable whatever the server's working directory is
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app  # noqa: E402

app = create_app()
application = app  # name expected by some other hosts

if __name__ == "__main__":
    host = os.environ.get("IP", "127.0.0.1")
    port = int(os.environ.get("PORT", 5000))
    app.run(host=host, port=port)
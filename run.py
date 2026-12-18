import os
import sys

# Add 'backend' to sys.path so `from app import create_app` resolves cleanly
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")

if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import create_app

# Expose `app` at module level for WSGI servers (Gunicorn, uWSGI, Passenger)
app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))

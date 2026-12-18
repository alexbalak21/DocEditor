import os
import sys
from dotenv import load_dotenv

# 1. Resolve paths
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")

# 2. Add 'backend' to sys.path so `from app import create_app` works
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# 3. Load environment variables from backend/.env before importing Config
env_path = os.path.join(BACKEND_DIR, ".env")
if os.path.exists(env_path):
    load_dotenv(env_path)

from app import create_app

app = create_app()

if __name__ == "__main__":
    # Runs the development server on http://127.0.0.1:5000
    app.run(host="127.0.0.1", port=5000, debug=True)

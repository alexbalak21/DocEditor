# cPanel "Setup Python App" / Passenger entry point
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from app import create_app  # noqa: E402

application = create_app()

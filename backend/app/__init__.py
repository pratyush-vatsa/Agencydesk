"""
Load a .env file (if present) before anything else in the app reads
os.environ - config modules (database.py, auth.py, email_service.py) all
read env vars at import time, so this has to run first, which it does
since Python executes a package's __init__.py before any of its submodules.
"""
from dotenv import load_dotenv
load_dotenv()

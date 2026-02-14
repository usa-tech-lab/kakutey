import os
import sys
from pathlib import Path

def get_resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))

    return os.path.abspath(os.path.join(base_path, relative_path))

# Get the base data directory from environment variable or default to current directory
# In production, Electron will set KAKUTEY_DATA_DIR to the user's app data folder.
DATA_DIR = os.getenv("KAKUTEY_DATA_DIR", ".")
if DATA_DIR != ".":
    os.makedirs(DATA_DIR, exist_ok=True)

# Define paths relative to DATA_DIR
# Use absolute paths to avoid issues when running from different locations
DATABASE_PATH = os.path.abspath(os.path.join(DATA_DIR, "kakutey.db"))
DATABASE_URL = f"sqlite+aiosqlite:///{Path(DATABASE_PATH).as_posix()}"
UPLOAD_DIR = os.path.abspath(os.path.join(DATA_DIR, "uploads"))

# Ensure upload directory exists
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Helper to get standard DB path for non-async drivers if needed
def get_sqlite_db_path():
    return DATABASE_PATH

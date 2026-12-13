import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("JARVIS_DB_PATH") or ROOT / "database" / "seia_stack.db")

NAME = "JARVIS"
CREATOR = "Shivam Kumar"
VERSION = "0.2.4"

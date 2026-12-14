import atexit
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = ROOT / "database" / "seia_stack.db"

# Public knowledge is isolated from Stack Memory and from the legacy ~/SEIA DB.
JARVIS_DATA_DIR = Path(
    os.environ.get("JARVIS_DATA_DIR")
    or (Path.home() / ".local" / "share" / "jarvis")
).expanduser()
_KNOWLEDGE_DB_OVERRIDE = (
    os.environ.get("JARVIS_KNOWLEDGE_DB_PATH")
    or os.environ.get("JARVIS_WIKIPEDIA_DB_PATH")
)
DEFAULT_KNOWLEDGE_DB_PATH = Path(
    _KNOWLEDGE_DB_OVERRIDE
    or (JARVIS_DATA_DIR / "knowledge" / "knowledge.db")
).expanduser()

# Unit/integration tests must never reuse or modify the user's real database.
# An explicit JARVIS_DB_PATH always wins; otherwise tests get an isolated DB.
if os.environ.get("JARVIS_DB_PATH"):
    DB_PATH = Path(os.environ["JARVIS_DB_PATH"]).expanduser()
elif "unittest" in sys.modules or "pytest" in sys.modules:
    _TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="jarvis-test-db-"))
    atexit.register(shutil.rmtree, _TEST_DB_DIR, ignore_errors=True)
    DB_PATH = _TEST_DB_DIR / "seia_stack.db"
else:
    DB_PATH = DEFAULT_DB_PATH

NAME = "JARVIS"
CREATOR = "Shivam Kumar"
VERSION = "7.0.3"

# Search documents have a separate index and cannot overwrite personal facts.
DEFAULT_SEARCH_INDEX_DB_PATH = Path(str(DB_PATH) + ".search_index.db")
SEARCH_INDEX_DB_PATH = Path(
    os.environ.get("JARVIS_SEARCH_INDEX_DB_PATH", str(DEFAULT_SEARCH_INDEX_DB_PATH))
).expanduser()

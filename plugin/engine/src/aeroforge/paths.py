"""Per-user locations shared by the commands."""

from pathlib import Path

HISTORY_FILE = "history.jsonl"
HOME_DIR = Path.home() / ".aero-forge"
DEFAULT_HISTORY = HOME_DIR / HISTORY_FILE

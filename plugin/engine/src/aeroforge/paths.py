"""Per-user locations shared by the commands."""

from pathlib import Path

HISTORY_FILE = "history.jsonl"
TEAM_FILE = "team.yaml"
HOME_DIR = Path.home() / ".aero-forge"
DEFAULT_HISTORY = HOME_DIR / HISTORY_FILE


def design_id(folder: Path) -> str:
    """The name of a design in the history: its folder's, with the team's in front for a type of a
    team, because every team may have a "carrier"."""
    full = folder.resolve()
    return f"{full.parent.name}/{full.name}" if (full.parent / TEAM_FILE).is_file() else full.name

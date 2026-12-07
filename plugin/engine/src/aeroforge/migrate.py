"""First-run migration: stale history and marks files move to a dated copy, never deleted."""

import json
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from aeroforge.descriptor import DESC_SIZE, DESC_VERSION
from aeroforge.genetable import genome_length

MARKS_GLOB = "marks*.json"


@dataclass(frozen=True)
class Moved:
    """One file moved aside: its old name, the dated copy and why."""

    source: str
    copy: str
    why: str


def _dated_copy(path: Path, day: date) -> Path:
    """A free sibling name `<stem>.<YYYY-MM-DD>[.n]<suffix>`."""
    candidate = path.with_name(f"{path.stem}.{day.isoformat()}{path.suffix}")
    n = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}.{day.isoformat()}.{n}{path.suffix}")
        n += 1
    return candidate


def _is_current(row: dict) -> bool:
    """True when a history row carries this engine's descriptor version and length."""
    return row.get("desc_version") == DESC_VERSION and len(row.get("desc", ())) == DESC_SIZE


def migrate_history(history: Path, day: date) -> list[Moved]:
    """Move a history file with old-size rows to a dated copy and start a new one.

    The dated copy keeps every row. The new file starts with the rows that are current, so a
    file mixing old and new rows loses nothing from novelty. A file of current rows is left alone.
    """
    if not history.is_file():
        return []
    lines = [line for line in history.read_text(encoding="utf-8").splitlines() if line]
    keep = [line for line in lines if _is_current(json.loads(line))]
    if len(keep) == len(lines):
        return []
    copy = _dated_copy(history, day)
    shutil.move(history, copy)
    history.write_text("".join(line + "\n" for line in keep), encoding="utf-8", newline="\n")
    why = f"{len(lines) - len(keep)} of {len(lines)} rows have another descriptor version or length"
    return [Moved(history.name, copy.name, why)]


def migrate_marks(folder: Path, day: date) -> list[Moved]:
    """Rename every marks file in folder whose genomes have another length than the table's."""
    moved = []
    for marks in sorted(folder.glob(MARKS_GLOB)):
        items = json.loads(marks.read_text(encoding="utf-8")).get("items", [])
        if any(len(item.get("genome", ())) != genome_length() for item in items):
            copy = _dated_copy(marks, day)
            shutil.move(marks, copy)
            moved.append(Moved(marks.name, copy.name, "genomes of another length"))
    return moved

"""First-run migration: stale history and marks files move to a dated copy, never deleted."""

import json
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from aeroforge import __version__
from aeroforge.descriptor import DESC_SIZE, DESC_VERSION
from aeroforge.genetable import genome_length
from aeroforge.paths import HISTORY_FILE

MARKER_FILE = "engine_version"
MARKS_GLOB = "marks*.json"


@dataclass(frozen=True)
class Moved:
    """One file moved aside: its old name, the dated copy and why."""

    source: str
    copy: str
    why: str


def _dated_copy(path: Path, day: date) -> Path:
    """A free sibling name `<stem>.<YYYY-MM-DD>[.n]<suffix>`."""
    stem, suffix = path.stem, path.suffix
    candidate = path.with_name(f"{stem}.{day.isoformat()}{suffix}")
    n = 1
    while candidate.exists():
        candidate = path.with_name(f"{stem}.{day.isoformat()}.{n}{suffix}")
        n += 1
    return candidate


def history_is_stale(path: Path) -> bool:
    """True when any row carries another descriptor version or length than this engine's."""
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        row = json.loads(line)
        if row.get("desc_version") != DESC_VERSION or len(row.get("desc", ())) != DESC_SIZE:
            return True
    return False


def marks_are_stale(path: Path) -> bool:
    """True when a marks file holds genomes of another length (it no longer decodes)."""
    items = json.loads(path.read_text(encoding="utf-8")).get("items", [])
    return any(len(item.get("genome", ())) != genome_length() for item in items)


def migrate_home(home: Path, day: date) -> list[Moved]:
    """Move stale files under `home` aside on the first run of this engine version.

    A history.jsonl with old-size rows is renamed to a dated copy and an empty one is started;
    a stale marks file is renamed (gallery marks are re-made, not restarted). The marker file
    records the version, so later runs return at once.
    """
    marker = home / MARKER_FILE
    if marker.is_file() and marker.read_text(encoding="utf-8").strip() == __version__:
        return []
    moved: list[Moved] = []
    history = home / HISTORY_FILE
    if history.is_file() and history_is_stale(history):
        copy = _dated_copy(history, day)
        shutil.move(history, copy)
        history.write_text("", encoding="utf-8")
        moved.append(Moved(history.name, copy.name, "descriptor of another version or length"))
    for marks in sorted(home.glob(MARKS_GLOB)):
        if marks_are_stale(marks):
            copy = _dated_copy(marks, day)
            shutil.move(marks, copy)
            moved.append(Moved(marks.name, copy.name, "genomes of another length"))
    home.mkdir(parents=True, exist_ok=True)
    marker.write_text(__version__ + "\n", encoding="utf-8")
    return moved

"""What a team's design run has finished (`team_state.json`) and who is running it (a lock).

The lock belongs to the operating system: it goes when its process ends, however it ends, so a
crash never leaves a team locked."""

import json
import os
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

STATE_FILE, LOCK_FILE, LOG_FILE = "team_state.json", "team_run.lock", "team_run.log"
REPLACE_TRIES = 50  # Windows refuses to replace a file while another program reads it


def _lock(handle: IO[bytes]) -> bool:
    """Take the whole-file lock without waiting; False when another process holds it."""
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


class RunLock:
    """The right to work on one team folder."""

    def __init__(self, folder: Path) -> None:
        self.path = folder / LOCK_FILE
        self.handle: IO[bytes] | None = None

    def take(self, patience_s: float = 0.0) -> bool:
        """True when this process now holds the lock (until release or its end). patience_s: try
        that long, because `is_running` of another command holds it for a moment."""
        handle, end = self.path.open("ab"), time.monotonic() + patience_s
        while not _lock(handle):
            if time.monotonic() >= end:
                handle.close()
                return False
            time.sleep(0.1)
        self.handle = handle
        return True

    def release(self) -> None:
        """Give the lock back."""
        if self.handle is not None:
            self.handle.close()
            self.handle = None


def is_running(folder: Path) -> bool:
    """True while some process works on the team."""
    lock = RunLock(folder)
    if not lock.path.is_file():
        return False
    free = lock.take(0.3)
    lock.release()
    return not free


def read_state(folder: Path) -> dict[str, Any]:
    """team_state.json, or an empty state."""
    try:
        return json.loads((folder / STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"run": {}, "types": {}}


class State:
    """The state of a running team, written after every change (threads share it)."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.data, self.guard = folder, read_state(folder), threading.Lock()

    def change(self, edit: Callable[[dict[str, Any]], None]) -> None:
        """Apply `edit` to the data and write the file in one step."""
        with self.guard:
            edit(self.data)
            text = json.dumps(self.data, indent=1)
            new = self.folder / f"{STATE_FILE}.new"
            new.write_text(text, encoding="utf-8", newline="\n")
            for k in range(REPLACE_TRIES):
                try:
                    os.replace(new, self.folder / STATE_FILE)
                    return
                except PermissionError:
                    if k == REPLACE_TRIES - 1:
                        raise
                    time.sleep(0.05)

    def type(self, name: str) -> dict[str, Any]:
        """The entry of one type."""
        return self.data["types"].setdefault(name, {"stages": {}})

    def update(self, name: str, **values: object) -> None:
        """Set values in the entry of one type."""
        self.change(lambda _d: self.type(name).update(values))

    def finish(self, name: str, stage: str, wall_s: float) -> None:
        """Mark a stage of a type as finished."""
        self.change(lambda _d: self.type(name)["stages"].update({stage: round(wall_s, 1)}))

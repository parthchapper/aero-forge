"""The files of a finalist that gets bought parts (plan 4 T6): refined.json, design.yaml,
check.json, its verified.json row and parts.json, then its tunnel, preview and pictures again."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

import numpy as np

from aeroforge.checks import CheckReport
from aeroforge.models import Brief, Design, Requirements
from aeroforge.parts_fit import names, unbought
from aeroforge.parts_refit import buy
from aeroforge.wishes import MISSES, WINGS, misses

log = logging.getLogger(__name__)
PARTS_FILE = "parts.json"  # beside the finalist's design.yaml
CALCULATED = "calculated"  # of a refined.json row: the drone before it was sized for a real pack


def _key(genome: np.ndarray, brief: Brief, req: Requirements) -> str:
    """What a choice of parts belongs to: the design before it, its brief and the mini it holds."""
    need = req.stock.needs_wh if req.stock is not None else req.battery_wh
    bare = req.model_copy(update={"stock": None, "battery_wh": need})
    mini = "" if req.carries is None else req.carries.model_dump_json()
    text = [np.asarray(genome).tobytes().hex(), brief.model_dump_json(), bare.model_dump_json()]
    return hashlib.sha256("|".join([*text, mini]).encode()).hexdigest()[:16]


def fit_finalist(folder: Path, fid: str, used: tuple[str, ...] | None = None) -> tuple[str, ...]:
    """A pool task: give a refined finalist bought parts, in refined.json, design.yaml, check.json
    and its verified.json row; the names of the parts. Done once for the same design and the same
    parts of the team (used=None: any earlier choice stands)."""
    from aeroforge.physics_cli import CHECK_FILE, DESIGN_FILE, write_design
    from aeroforge.refined import REFINED_FILE, finalist_inputs, read_refined
    from aeroforge.search_cli import FINALISTS_FILE, load_folder, write_json

    brief, base = load_folder(folder)
    found = json.loads((folder / FINALISTS_FILE).read_text(encoding="utf-8"))["finalists"]
    entry = next(f for f in found if f["id"] == fid)
    refined = read_refined(folder)
    genome, req, status = finalist_inputs(refined, entry, base)
    if status is None:
        log.warning("%s was not refined: its parts stay as calculated", fid)
        return ()
    home, key = folder / "finalists" / fid, _key(genome, brief, req)
    note = home / PARTS_FILE
    if note.is_file() and req.stock is not None:
        old = json.loads(note.read_text(encoding="utf-8"))
        if old["key"] == key and (used is None or old["used"] == sorted(used)):
            return names(req.stock)
    first = refined[fid].get(CALCULATED)
    if first is not None:  # a drone sized for a battery starts again from the one refine made
        genome, req, _ = finalist_inputs({fid: refined[fid] | first}, entry, base)
    got = buy(genome, brief, req, used or ())
    new, d, report = got.req, got.design, got.report
    payload = json.loads((folder / REFINED_FILE).read_text(encoding="utf-8"))
    row = next(r for r in payload["finalists"] if r["id"] == fid)
    old = row.pop(CALCULATED, row)
    if got.row is not None:
        row[CALCULATED] = {k: old[k] for k in ("genome", "requirements")}
    row |= {"genome": [float(v) for v in got.genome], "requirements": new.model_dump(mode="json")}
    write_json(folder / REFINED_FILE, payload)
    write_design(home / DESIGN_FILE, d)
    write_json(home / CHECK_FILE, report.model_dump())
    _update_verified(folder, fid, report, d if new.modules == "on" else None)
    key = _key(got.genome, brief, new)
    told = {"note": got.note} if got.note else {}
    write_json(
        note, {"key": key, "used": sorted(used or ()), "not_stock": unbought(d, new), **told}
    )
    show_again(folder, fid)
    return names(new.stock) if new.stock is not None else ()


def buy_parts(folder: Path) -> None:
    """The delivered finalist of a single drone gets bought parts before it is built in full. One
    that has them (team-finish chose them for the whole team) stays as it is."""
    from aeroforge.deliver_cli import GENOME_FILE, adopt, finalist_order
    from aeroforge.search_cli import FINALISTS_FILE

    if not (folder / FINALISTS_FILE).is_file():
        return
    own = folder / GENOME_FILE
    fid = json.loads(own.read_text(encoding="utf-8")).get("finalist") if own.is_file() else None
    fid = fid or finalist_order(folder)[0]
    fit_finalist(folder, fid)
    adopt(folder, fid)


def _update_verified(
    folder: Path, fid: str, report: CheckReport, apart: Design | None = None
) -> None:
    """The finalist's row in verified.json, as its new check.json has it. apart: its new design when
    it is made in modules, whose wings may now come off, or no longer."""
    from aeroforge.acceptance import pick_note, required_shortfalls
    from aeroforge.search_cli import VERIFIED_FILE, write_json

    path = folder / VERIFIED_FILE
    payload = json.loads(path.read_text(encoding="utf-8"))
    row = next(r for r in payload["finalists"] if r["id"] == fid)
    row["failed"] = [c.id for c in report.checks if not c.passed]
    row["feasible"] = report.feasible
    row["short"] = required_shortfalls(report)
    if apart is not None:
        old = {k: v for k, v in row.pop(MISSES, {}).items() if k != WINGS}
        lacks = old | misses(apart, None, modules=True)
        row |= {MISSES: lacks} if lacks else {}
    if payload.get("pick_note"):
        payload["pick_note"] = pick_note(payload["finalists"]) or (
            f"{fid} passes every required check with its bought parts; with the calculated ones"
            " no finalist did."
        )
    write_json(path, payload)


def show_again(folder: Path, fid: str) -> None:
    """The tunnel, preview and pictures of a finalist whose body changed with its battery."""
    from aeroforge.deliver_cli import preview_cmd, render_cmd
    from aeroforge.timings import record
    from aeroforge.tunnel_cli import run_tunnel

    start = time.perf_counter()
    try:
        run_tunnel(folder, fid)
    except Exception as exc:  # as in the single run: the report goes on without a tunnel
        log.warning("no tunnel for %s: %s", fid, exc)
    if preview_cmd(folder, fid)[1] == 0:
        render_cmd(folder, fid)
    record(folder, "parts", time.perf_counter() - start, finalist=fid)

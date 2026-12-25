"""The mini a carrier holds (plan 4 T5): measured on its finished design, kept as mini.json in the
carrier's folder, and added to the carrier's requirements wherever they are read. A changed mini
changes that one file, so the carrier's search and its finalists stay as they are."""

import hashlib
from pathlib import Path

import numpy as np

from aeroforge.brief import load_brief
from aeroforge.constants import number
from aeroforge.models import Brief, Carries, Requirements
from aeroforge.team import Team
from aeroforge.team_brief import flight_min
from aeroforge.trim import AeroResult

MINI_FILE = "mini.json"


def read_mini(folder: Path) -> Carries | None:
    """The mini of a carrier's folder; None for any other drone."""
    path = folder / MINI_FILE
    if not path.is_file():
        return None
    return Carries.model_validate_json(path.read_text(encoding="utf-8"))


def with_mini(folder: Path, req: Requirements) -> Requirements:
    """req with the mini that the folder's drone carries."""
    c = read_mini(folder)
    return req if c is None else req.model_copy(update={"carries": c})


def write_mini(folder: Path, c: Carries) -> bool:
    """Keep the mini of a carrier; False when it is the one already there."""
    if read_mini(folder) == c:
        return False
    text = c.model_dump_json(indent=1)
    (folder / MINI_FILE).write_text(text, encoding="utf-8", newline="\n")
    return True


def polar(aero: AeroResult) -> tuple[float, float]:
    """(cd0, k) of cd = cd0 + k cl^2 through the level points of a design."""
    level = [t for t in aero.trims if abs(t.load_factor - 1.0) < 1e-9 and t.cg == "aft"]
    a = np.array([[1.0, t.cl**2] for t in level])
    cd0, k = np.linalg.lstsq(a, np.array([t.cd for t in level]), rcond=None)[0]
    return float(cd0), float(k)


def measure(folder: Path, fid: str) -> dict[str, object]:
    """A pool task: what a carrier needs to know about finalist fid of a mini's folder, without
    the choices of the team."""
    from aeroforge.cg_rule import evaluate_placed
    from aeroforge.mass import BASIS_OWN, cg_range, installed_power_w, total_mass_kg
    from aeroforge.missing_mass import flown_items
    from aeroforge.physics_cli import BRIEF_FILE, REQUIREMENTS_FILE, check_genome, requirements
    from aeroforge.tier2 import tier2

    b = load_brief(folder / BRIEF_FILE)
    genome, _, req = check_genome(folder, fid, requirements(folder / REQUIREMENTS_FILE), b)
    design, report = evaluate_placed(genome, b, req, BASIS_OWN)
    items = flown_items(design, req, b.payload_mass_kg, BASIS_OWN)
    cgs, kg = cg_range(items), total_mass_kg(items)
    aero = tier2(design, req, cgs, kg)
    cd0, k = polar(aero)
    energy = next(c.detail for c in report.checks if c.id == "energy")
    return {
        "finalist": fid,
        "design": design,
        "mass_kg": kg,
        "cg_m": tuple(float(v) for v in (cgs[0] + cgs[1]) / 2),
        "stall_ms": aero.stall_speed_ms,
        "cruise_ms": next(p.speed_ms for p in req.points if p.id == "P3"),
        "cd0": cd0,
        "k": k,
        "installed_w": installed_power_w(req),
        "battery_wh": req.battery_wh,
        "cruise_w": float(energy["electric_power_w"]),
        "need_min": flight_min(b),
    }


def carried(team: Team, carrier: str, mini: str, measured: dict[str, object]) -> Carries:
    """The measured mini with what the team file says about it."""
    load = team.carried(carrier)
    job = team.types[mini].job_min
    away = number("team_mini_job_min") if job is None else job
    return Carries(
        name=mini,
        count=load[1] if load else 1,
        side=team.side(carrier) or "right",  # type: ignore[arg-type]
        air_docking=team.air_docking(carrier),
        away_min=away + number("team_docking_min"),
        **measured,  # type: ignore[arg-type]
    )


def minis_wh(b: Brief, c: Carries) -> float:
    """What the minis add to the carrier's pack: their motors for the whole flight (a stuck joint),
    or until they leave and again once they are back, with a full recharge. The saving from flying
    joined is left as a reserve."""
    whole = flight_min(b)
    stuck = c.cruise_w * whole / 60.0
    away = min(c.away_min, whole)
    refill = c.cruise_w * away / 60.0 / number("dock_charge_efficiency") if c.air_docking else 0.0
    usual = c.cruise_w * (whole - away) / 60.0 + refill
    return c.count * max(stuck, usual) / number("battery_usable_frac")


def stamp(team: Team, carrier: str, finalist: Path) -> str:
    """What a carrier's docking checks belong to: the mini's finished design and its place."""
    load = team.carried(carrier)
    mini = team.types[load[0]] if load else None
    place = (load, team.side(carrier), team.air_docking(carrier), mini and mini.job_min)
    digest = hashlib.sha256(repr(place).encode())
    for name in ("design.yaml", "check.json"):
        digest.update((finalist / name).read_bytes())
    return digest.hexdigest()[:16]

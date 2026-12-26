"""The brief of one type of a team (plan 4 T2, T4): its own brief.yaml, the choices team.yaml makes
for it, and the range or endurance the job asks for."""

import hashlib
from pathlib import Path

import yaml
from pydantic import ValidationError

from aeroforge.constants import number
from aeroforge.genetable import gene_table
from aeroforge.models import Brief
from aeroforge.team import BRIEF_CHOICES, BRIEF_FILE, PATTERNS, Team, TeamError
from aeroforge.team_job import JobError, mission_need

YOURS = "brief.yours.yaml"
HEAD = "# written by team-run "


def type_brief(team: Team, folder: Path, name: str) -> tuple[Brief, list[str]]:
    """(brief, notes) that a type is designed to: its own brief.yaml, the choices team.yaml makes
    for it, its propellers, for a mini the carrier's launch and cruise speed (they take off and
    cruise as one aircraft), and the range or endurance of the job when the brief gives none.
    Writes nothing."""
    raw, notes = _raw_brief(folder, name), []
    t = team.types[name]
    changes = {k: getattr(t, k) for k in BRIEF_CHOICES if getattr(t, k) is not None}
    for carrier in team.carriers_of(name)[:1]:
        lead = _raw_brief(folder, carrier)
        changes |= {k: lead[k] for k in ("launch", "cruise_speed_ms") if k in lead}
    for key, value in changes.items():
        value = list(value) if isinstance(value, tuple) else value
        if raw.get(key) not in (None, value):
            notes.append(f"{key} is {value} (its brief.yaml says {raw[key]})")
        raw[key] = value
    controls = dict(raw.get("controls") or {}) | dict(t.controls or {})
    own = team.own_propellers(name)
    if own is not None:
        if controls.get("prop_pattern") not in (None, PATTERNS[own]):
            notes.append(f"prop_pattern is {PATTERNS[own]} (the team's propeller count)")
        controls["prop_pattern"] = PATTERNS[own]
    if team.carried(name) or team.carriers_of(name):
        notes += _level_tips(controls) + _thick_tips(controls)
        raw["dock_kg"] = round(float(joints_kg(team, name) or 0.0), 4)
    if len(team.types) > 1:  # plan 4 T6: a team swaps and buys its parts together
        for key in ("modules", "real_parts"):
            raw[key] = raw.get(key) or "on"
    if controls:
        raw["controls"] = controls
    notes += _fill_mission(team, name, raw)
    try:
        return Brief.model_validate(raw), notes
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"]) or "brief"
        raise TeamError(
            f"{name}: {where}: {first['msg']}",
            f"correct {name}/{BRIEF_FILE} or its team.yaml entry",
        ) from exc


# the wingtips a joint needs (plan 4 T5): free, square and within 10 degrees of level. The three
# angles add up along the wing, so together they stay inside the limit
LEVEL_TIPS: dict[str, object] = {
    "tip_joins_allowed": False,
    "fam_tip_style": "square",
    "fam_dihedral_deg": (-3.0, 5.0),
    "s0_cant_deg": (-2.0, 2.0),
    "s0_outer_cant_delta_deg": (-3.0, 3.0),
}


def _level_tips(controls: dict[str, object]) -> list[str]:
    """Put the wingtip rules of a carrier and a mini into controls, inside what the user asked for
    where the two agree; the notes name every wish that had to give way."""
    notes = []
    for key, rule in LEVEL_TIPS.items():
        asked = controls.get(key)
        if not isinstance(rule, tuple):
            controls[key] = rule
            if asked not in (None, rule):
                notes.append(f"{key} is {rule}, for the wingtip joint (you asked for {asked})")
            continue
        lo, hi = rule
        if isinstance(asked, int | float) and lo <= asked <= hi:
            continue
        if isinstance(asked, list) and len(asked) == 2 and max(asked[0], lo) <= min(asked[1], hi):
            controls[key] = [max(asked[0], lo), min(asked[1], hi)]
            continue
        controls[key] = [lo, hi]
        if asked is not None:
            notes.append(f"{key} is {lo:g} to {hi:g}, for the wingtip joint (you asked {asked})")
    return notes


def _thick_tips(controls: dict[str, object]) -> list[str]:
    """Wings thick enough for the joint in the tip (t9), unless the user chose a thickness."""
    least = number("dock_tc_min")
    asked = controls.get("fam_tc")
    if asked is None:
        controls["fam_tc"] = [least, next(g.hi for g in gene_table() if g.name == "fam_tc")]
        return []
    if min(asked if isinstance(asked, list | tuple) else [asked]) >= least:
        return []
    return [f"fam_tc is {asked}, as you asked; under {least:g} the wingtip joint may not fit"]


def joints_kg(team: Team, name: str) -> float | None:
    """Both wingtip joints of a carrier (with a charge board for each mini that comes back) or of a
    mini; None for a drone that never docks. Both tips have one, so a drone is level alone and a
    mini fits either side."""
    load = team.carried(name)
    if load is not None:
        if not team.air_docking(name):
            return 2 * number("dock_plain_joint_carrier_kg")
        return 2 * number("dock_joint_carrier_kg") + load[1] * number("dock_charge_board_kg")
    carriers = team.carriers_of(name)
    if not carriers:
        return None
    catches = any(team.air_docking(c) for c in carriers)
    return 2 * number("dock_joint_mini_kg" if catches else "dock_plain_joint_mini_kg")


def _fill_mission(team: Team, name: str, raw: dict) -> list[str]:
    """Give raw the job's range or endurance; a number the user gave wins, and the notes say when
    it is less than the job asks for."""
    cruise = raw.get("cruise_speed_ms")
    if not isinstance(cruise, int | float) or cruise <= 0:
        return []  # the brief's own check says what is wrong
    given = [k for k in ("range_km", "endurance_min") if raw.get(k) is not None]
    try:
        need = mission_need(team, name, float(cruise))
    except JobError as exc:
        if given:
            return [f"the job cannot be done like this: {exc}"]
        raise TeamError(f"{name}: {exc}", exc.fix) from exc
    if not given:
        raw[need.field] = need.value
        return [f"{need.field} is {need.value:g}, from the job: {need.why}"]
    have = _flight_min(given[0], raw[given[0]], float(cruise))
    asks = _flight_min(need.field, need.value, float(cruise))
    if have is None or asks is None or have >= asks * 0.99:
        return []
    return [f"your {given[0]} gives {have:.0f} min of flight; the job asks {asks:.0f}: {need.why}"]


def _flight_min(key: str, value: object, cruise_ms: float) -> float | None:
    """Minutes in the air for a range or an endurance; None for something that is no number."""
    if not isinstance(value, int | float):
        return None
    return float(value) if key == "endurance_min" else value * 1000.0 / cruise_ms / 60.0


def flight_min(b: Brief) -> float:
    """Minutes a design of this brief can stay in the air at its cruise speed."""
    if b.endurance_min is not None:
        return b.endurance_min
    return float(b.range_km or 0.0) * 1000.0 / b.cruise_speed_ms / 60.0


# --- files -----------------------------------------------------------------------------------


def _mark(body: str) -> str:
    """The first line of a brief team-run wrote; it stops fitting when somebody edits the rest."""
    digest = hashlib.sha256(body.encode()).hexdigest()[:12]
    return f"{HEAD}({digest}): {YOURS} is your brief, this adds the choices of team.yaml\n"


def _written_by_us(path: Path) -> bool:
    """True for a brief.yaml that team-run wrote and nobody has changed since."""
    first, _, body = path.read_text(encoding="utf-8").partition("\n")
    return path.with_name(YOURS).is_file() and first + "\n" == _mark(body)


def _raw_brief(folder: Path, name: str) -> dict:
    """The user's own brief of a type, as parsed YAML."""
    path = folder / name / BRIEF_FILE
    if not path.is_file():
        raise TeamError(f"{name} has no brief yet ({path})", f"write {name}/{BRIEF_FILE} first")
    try:
        path = path.with_name(YOURS) if _written_by_us(path) else path
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise TeamError(f"{path}: {exc}", "correct the YAML of that brief") from exc
    if not isinstance(raw, dict):
        raise TeamError(f"{path} is empty", f"write {name}/{BRIEF_FILE} first")
    return raw


def write_brief(folder: Path, b: Brief) -> None:
    """The brief of a type as the team needs it, for every later command. The user's own file stays
    beside it as brief.yours.yaml, and is left alone when the team changes nothing."""
    path = folder / BRIEF_FILE
    try:
        if Brief.model_validate(yaml.safe_load(path.read_text(encoding="utf-8"))) == b:
            return
    except ValidationError:
        pass  # a brief that leaves its range or endurance to the job
    if not _written_by_us(path):
        path.with_name(YOURS).write_bytes(path.read_bytes())
    body = yaml.safe_dump(b.model_dump(mode="json", exclude_unset=True), sort_keys=False)
    path.write_text(_mark(body) + body, encoding="utf-8", newline="\n")

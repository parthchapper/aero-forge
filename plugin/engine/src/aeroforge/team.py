"""The team file (plan 4, T2): `designs/<team>/team.yaml`, one job and up to six types of drone.

Each type has an ordinary design folder inside the team's folder (`<team>/<type>/brief.yaml`), so
every single-drone command works on it. team.yaml adds what only a team has: copies, who carries
whom, and the number of propellers. A choice a type makes in team.yaml (controls, alienness, seed,
avionics) wins over the same choice in its brief."""

import difflib
import re
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import (
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    ValidationError,
)

from aeroforge.constants import number
from aeroforge.errors import InputError
from aeroforge.models import Brief, Frozen, UnitInterval
from aeroforge.paths import TEAM_FILE

BRIEF_FILE = "brief.yaml"
PATTERNS = {1: "centre", 2: "pods", 3: "centre_pods"}  # a drone's own propellers -> prop_pattern
CARRIER_PROPELLERS, MINI_PROPELLERS = 2, 1  # when the file gives none
DOCKED_PROPELLERS = (2, 5)
CARRIED_MAX = 2  # one mini on each wingtip
NAME = re.compile(r"^[a-z][a-z0-9_-]*$")
BRIEF_CHOICES = ("alienness", "seed", "avionics_kg", "avionics_box_m")


class TeamError(InputError):
    """The team file cannot be used; `fix` is one thing to try."""

    def __init__(self, message: str, fix: str) -> None:
        super().__init__(message)
        self.fix = fix


class _Job(Frozen):
    wind_ms: NonNegativeFloat = Field(default_factory=lambda: number("team_wind_ms"))


class RouteJob(_Job):
    """Fly a line (or a loop, `closed`) so that every point is seen again within revisit_min."""

    kind: Literal["route"]
    length_km: PositiveFloat
    revisit_min: PositiveFloat
    closed: bool = False

    def words(self) -> str:
        """The job in a few words."""
        shape = "loop" if self.closed else "route"
        return f"{self.length_km:g} km {shape}, seen again every {self.revisit_min:g} min"


class AreaJob(_Job):
    """Cover an area in strips within a time limit."""

    kind: Literal["area"]
    area_km2: PositiveFloat
    strip_m: PositiveFloat
    overlap: float = Field(default_factory=lambda: number("team_area_overlap"), ge=0.0, lt=1.0)
    time_limit_min: PositiveFloat

    def words(self) -> str:
        """The job in a few words."""
        return (
            f"{self.area_km2:g} km2 in {self.strip_m:g} m strips within {self.time_limit_min:g} min"
        )


class PointsJob(_Job):
    """Visit points and stay at each for a while, within a time limit."""

    kind: Literal["points"]
    count: PositiveInt
    spacing_km: PositiveFloat
    minutes_each: NonNegativeFloat
    time_limit_min: PositiveFloat

    def words(self) -> str:
        """The job in a few words."""
        return (
            f"{self.count} points {self.spacing_km:g} km apart, {self.minutes_each:g} min each,"
            f" within {self.time_limit_min:g} min"
        )


class AlwaysOnJob(_Job):
    """Keep one drone on station all the time."""

    kind: Literal["always_on"]
    distance_km: NonNegativeFloat
    turnaround_min: NonNegativeFloat

    def words(self) -> str:
        """The job in a few words."""
        return (
            f"one always on station {self.distance_km:g} km away,"
            f" {self.turnaround_min:g} min on the ground between flights"
        )


Job = Annotated[RouteJob | AreaJob | PointsJob | AlwaysOnJob, Field(discriminator="kind")]


class DroneType(Frozen):
    """One type of drone: what the team adds, and the choices any single drone takes."""

    copies: int | None = None  # None: 1, or for a mini as many as the carriers carry
    propellers: int | None = None  # all of them while docked
    carries: dict[str, int] | None = None
    side: Literal["left", "right"] | None = None  # of a single mini; None = right
    air_docking: bool | None = None  # None = on for a carrier
    controls: dict[str, Any] | None = None
    alienness: UnitInterval | None = None
    seed: NonNegativeInt | None = None
    avionics_kg: PositiveFloat | None = None
    avionics_box_m: tuple[PositiveFloat, PositiveFloat, PositiveFloat] | None = None


class Team(Frozen):
    """The checked team file. Build it with `load_team` or `parse_team`."""

    mission: str = ""
    job: Job
    types: dict[str, DroneType]

    def carriers_of(self, name: str) -> list[str]:
        """The types that carry this one."""
        return [n for n, t in self.types.items() if name in (t.carries or {})]

    def order(self) -> list[str]:
        """The types in the order they are designed: minis first, carriers last (they wait for the
        size and weight of their mini)."""
        return sorted(
            self.types, key=lambda n: 0 if self.carriers_of(n) else 1 + bool(self.carried(n))
        )

    def copies(self, name: str) -> int:
        """How many of this type fly: a mini's default is one for every place that carries it."""
        given = self.types[name].copies
        return given if given is not None else (self.places(name) or 1)

    def places(self, name: str) -> int:
        """Minis of this type that all copies of its carriers hold."""
        return sum(
            self.copies(c) * (self.types[c].carries or {})[name] for c in self.carriers_of(name)
        )

    def carried(self, name: str) -> tuple[str, int] | None:
        """(mini, how many) of a carrier, None for any other type."""
        return next(iter((self.types[name].carries or {}).items()), None)

    def side(self, name: str) -> str | None:
        """Where a carrier holds its minis: "both", "left" or "right"."""
        load = self.carried(name)
        if load is None:
            return None
        return "both" if load[1] == CARRIED_MAX else (self.types[name].side or "right")

    def air_docking(self, name: str) -> bool:
        """Whether a carrier's minis come back to it in the air."""
        return self.types[name].carries is not None and self.types[name].air_docking is not False

    def own_propellers(self, name: str) -> int | None:
        """Propellers on the drone itself; None leaves the choice to the search."""
        t, load = self.types[name], self.carried(name)
        if load is not None:
            minis = load[1] * (self.own_propellers(load[0]) or MINI_PROPELLERS)
            return CARRIER_PROPELLERS if t.propellers is None else t.propellers - minis
        if t.propellers is None and self.carriers_of(name):
            return MINI_PROPELLERS
        return t.propellers


# --- checks ----------------------------------------------------------------------------------


def parse_team(raw: object) -> Team:
    """The team of a parsed YAML file; TeamError names the first thing wrong and its fix."""
    if not isinstance(raw, dict):
        raise TeamError("the team file is empty", "give it a job and at least one type")
    try:
        team = Team.model_validate(raw)
    except ValidationError as exc:
        raise _plain_error(exc) from exc
    _check_names(team)
    for name in team.types:
        _check_load(team, name)
    for name in team.types:
        _check_propellers(team, name)
        _check_copies(team, name)
    return team


def load_team(path: Path) -> Team:
    """The checked team of a team.yaml."""
    try:
        return parse_team(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError) as exc:
        raise TeamError(f"{path}: {exc}", "check the path and the YAML of team.yaml") from exc


def _plain_error(exc: ValidationError) -> TeamError:
    """The first pydantic problem as one line."""
    first = exc.errors()[0]
    where = ".".join(str(p) for p in first["loc"]) or TEAM_FILE
    if first["type"] == "extra_forbidden":
        return TeamError(f"{where}: there is no such setting", "remove it or correct its name")
    if first["type"].startswith("union_tag"):
        kinds = "route, area, points or always_on"
        return TeamError(f"job: its kind must be {kinds}", f"set job.kind to {kinds}")
    return TeamError(f"{where}: {first['msg']}", "correct that line of team.yaml")


def _check_names(team: Team) -> None:
    limit = int(number("team_types_max"))
    if not team.types:
        raise TeamError("the team has no types", "add at least one under `types`")
    if len(team.types) > limit:
        raise TeamError(
            f"{len(team.types)} types; a team has at most {limit}",
            "use copies of one type instead of types that are nearly the same",
        )
    for name in team.types:
        if not NAME.match(name):
            raise TeamError(
                f"{name!r} cannot be a type name (it is also a folder name)",
                "use lower-case letters, digits, - and _, starting with a letter",
            )


def _check_load(team: Team, name: str) -> None:
    """What a type carries: a known mini that carries nothing, at most one on each wingtip."""
    t = team.types[name]
    if t.carries is None:
        for key in ("side", "air_docking"):
            if getattr(t, key) is not None:
                raise TeamError(
                    f"{name}: `{key}` is for a carrier, and {name} carries nothing",
                    f"remove `{key}`, or add `carries`",
                )
        return
    if len(t.carries) != 1:
        raise TeamError(
            f"{name} carries {len(t.carries)} types of mini; one is possible",
            f"name one mini, such as `carries: {{{next(iter(t.carries), 'mini')}: 2}}`",
        )
    mini, count = next(iter(t.carries.items()))
    if mini not in team.types:
        close = difflib.get_close_matches(mini, team.types, n=1)
        hint = f"did you mean {close[0]!r}?" if close else f"add {mini!r} under `types`"
        raise TeamError(f"{name} carries {mini!r}, which is not a type of this team", hint)
    if mini == name or team.types[mini].carries is not None:
        raise TeamError(
            f"{mini} is carried by {name}, so it cannot carry a drone itself",
            f"remove `carries` from {mini}" if mini != name else "carry another type",
        )
    if not 1 <= count <= CARRIED_MAX:
        raise TeamError(
            f"{name} carries {count} x {mini}; only 1 or 2 fit, one on each wingtip",
            f"set `carries: {{{mini}: 2}}` and add copies of {name} for more",
        )
    if t.side is not None and count == CARRIED_MAX:
        raise TeamError(
            f"{name}: `side` is for a single mini, and {name} carries {count}",
            f"remove `side`, or set `carries: {{{mini}: 1}}`",
        )


def _check_propellers(team: Team, name: str) -> None:
    """The count must leave the drone 1 to 3 of its own, and agree with prop_pattern."""
    t, own, load = team.types[name], team.own_propellers(name), team.carried(name)
    if own is None:
        return
    if own not in PATTERNS:
        if load is None:
            raise TeamError(f"{name}: {own} propellers; 1, 2 or 3 are possible", "set 1, 2 or 3")
        mini, count = load
        each = team.own_propellers(mini) or MINI_PROPELLERS
        lo, hi = DOCKED_PROPELLERS
        fits = [str(k) for k in range(lo, hi + 1) if k - count * each in PATTERNS]
        raise TeamError(
            f"{name}: {t.propellers} propellers do not add up: {count} x {mini} with {each} each"
            f" leaves {own} for {name}, which needs 1 to 3",
            f"set `propellers` to {' or '.join(fits)}" if fits else f"give {mini} fewer propellers",
        )
    if load is not None:
        total = own + load[1] * (team.own_propellers(load[0]) or MINI_PROPELLERS)
        if not DOCKED_PROPELLERS[0] <= total <= DOCKED_PROPELLERS[1]:
            raise TeamError(
                f"{name}: {total} propellers while docked; 2 to 5 are possible",
                f"set `propellers` of {name} or {load[0]} lower",
            )
    asked = (t.controls or {}).get("prop_pattern")
    if asked is not None and asked != PATTERNS[own]:
        raise TeamError(
            f"{name}: its own {own} propeller(s) mean prop_pattern {PATTERNS[own]!r},"
            f" but its controls ask for {asked!r}",
            "remove prop_pattern from its controls, or change `propellers`",
        )


def _check_copies(team: Team, name: str) -> None:
    copies, places = team.copies(name), team.places(name)
    if copies < 1:
        raise TeamError(
            f"{name}: {copies} copies; a type needs at least 1",
            f"set `copies: 1`, or remove {name} from the team",
        )
    if copies < places:
        raise TeamError(
            f"{name}: {copies} copies, but the carriers hold {places}",
            f"set `copies: {places}`, or leave `copies` out",
        )


# --- the brief of one type -------------------------------------------------------------------


def type_brief(team: Team, folder: Path, name: str) -> tuple[Brief, list[str]]:
    """(brief, notes) that a type is designed to: its own brief.yaml, the choices team.yaml makes
    for it, its propellers, and for a mini the carrier's launch and cruise speed (they take off
    and cruise as one aircraft). Writes nothing."""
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
    if controls:
        raw["controls"] = controls
    try:
        return Brief.model_validate(raw), notes
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"]) or "brief"
        raise TeamError(
            f"{name}: {where}: {first['msg']}",
            f"correct {name}/{BRIEF_FILE} or its team.yaml entry",
        ) from exc


def _raw_brief(folder: Path, name: str) -> dict:
    path = folder / name / BRIEF_FILE
    if not path.is_file():
        raise TeamError(f"{name} has no brief yet ({path})", f"write {name}/{BRIEF_FILE} first")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise TeamError(f"{path}: {exc}", "correct the YAML of that brief") from exc
    if not isinstance(raw, dict):
        raise TeamError(f"{path} is empty", f"write {name}/{BRIEF_FILE} first")
    return raw

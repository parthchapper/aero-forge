"""How many of each type the job needs (plan 4 T4). Every result is rounded up; a number the user
gives wins, and the tool says what it achieves."""

import math
from dataclasses import dataclass
from pathlib import Path

from aeroforge.constants import number
from aeroforge.models import Brief
from aeroforge.team import (
    AlwaysOnJob,
    AreaJob,
    Job,
    PointsJob,
    RouteJob,
    Team,
    TeamError,
    check_copies,
)
from aeroforge.team_brief import flight_min, type_brief
from aeroforge.team_job import (
    TINY,
    JobError,
    area_rate_m2_s,
    ground_ms,
    minutes,
    point_min,
    travel_min,
    trip_km,
)


@dataclass(frozen=True)
class Flyer:
    """What the count needs to know of a drone."""

    cruise_ms: float
    flight_min: float


@dataclass(frozen=True)
class Work:
    """What a job asks of one type. `exact`: drones before rounding up; `least`: a floor on it."""

    exact: float
    least: int
    why: str
    achieves: str  # with {n} copies: a format string for `Size.achieves`
    unit: float  # what one copy achieves, in the unit of `achieves`
    inverse: bool = False  # True when more copies make the number smaller (a revisit time)
    whole: float = math.inf  # more than this is not possible (100 %)

    @property
    def needed(self) -> int:
        """Drones the job needs, at least 1."""
        return max(1, self.least, math.ceil(self.exact - TINY))

    def with_copies(self, n: int) -> str:
        """What n copies achieve, in words."""
        value = self.unit / n if self.inverse else self.unit * n
        return self.achieves.format(min(self.whole, value))


@dataclass(frozen=True)
class Size:
    """The count of one type and the reasons for it."""

    copies: int
    needed: int | None  # None for a mini: its count follows its carriers
    spares: int
    why: str
    achieves: str


def _route(job: RouteJob, f: Flyer) -> Work:
    speed = ground_ms(f.cruise_ms, job.wind_ms)
    turn = job.turnaround_min
    trip = minutes(trip_km(job), speed)
    share = (f.flight_min + turn) / f.flight_min  # drones flying and drones being charged
    reach_km = speed * f.flight_min * 60.0 / 1000.0
    sites = max(1, math.ceil(trip_km(job) / reach_km - 1e-3))
    why = (
        f"a trip of {trip_km(job):g} km takes {trip:.0f} min at {speed:.1f} m/s over the ground;"
        f" {f.flight_min:.0f} min of flight, {turn:g} min on the ground after it"
    )
    if sites > 1:
        why += f"; one charge covers {reach_km:.1f} km, so the route needs {sites} launch sites"
    says = "every point is seen again every {:.0f} min"
    return Work(trip / job.revisit_min * share, sites, why, says, trip * share, inverse=True)


def _flights(limit_min: float, f: Flyer, turn_min: float) -> int:
    """Whole flights of one drone that end within the time limit; at least one, cut short."""
    return max(1, math.floor((limit_min + turn_min) / (f.flight_min + turn_min) + TINY))


def _on_job_min(job: AreaJob | PointsJob, f: Flyer) -> tuple[float, float]:
    """(minutes on the job per flight, minutes of travel)."""
    travel = travel_min(job, f.cruise_ms)
    left = min(f.flight_min, job.time_limit_min) - travel
    if left <= 0.0:
        raise JobError(
            f"the way to the job and back takes {travel:.0f} min, but a flight has"
            f" {min(f.flight_min, job.time_limit_min):.0f} min",
            "raise the endurance, the cruise speed or time_limit_min, or start closer",
        )
    return left, travel


def _area(job: AreaJob, f: Flyer) -> Work:
    rate = area_rate_m2_s(job, f.cruise_ms)
    left, _ = _on_job_min(job, f)
    flights = _flights(job.time_limit_min, f, job.turnaround_min)
    one_km2 = rate * left * 60.0 * flights / 1e6
    why = (
        f"one drone covers {one_km2:.2f} km2 in {job.time_limit_min:g} min ({flights} flight(s),"
        f" {left:.0f} min over the area in each, {rate * 60 / 1e6:.3f} km2 per min)"
    )
    says = f"{{:.0f}} % of the area within {job.time_limit_min:g} min"
    return Work(job.area_km2 / one_km2, 1, why, says, 100.0 * one_km2 / job.area_km2, whole=100.0)


def _points(job: PointsJob, f: Flyer) -> Work:
    each = point_min(job, f.cruise_ms)
    left, _ = _on_job_min(job, f)
    flights = _flights(job.time_limit_min, f, job.turnaround_min)
    visits = math.floor(left / each + TINY) * flights
    if visits < 1:
        raise JobError(
            f"one point takes {each:.0f} min with the way to it, but a flight has {left:.0f} min",
            "raise the endurance or time_limit_min, or stay a shorter time (minutes_each)",
        )
    why = (
        f"one drone visits {visits} points in {job.time_limit_min:g} min ({each:.1f} min each with"
        f" the way to it, {flights} flight(s))"
    )
    says = f"{{:.0f}} of {job.count} points within {job.time_limit_min:g} min"
    return Work(job.count / visits, 1, why, says, float(visits), whole=float(job.count))


def _always_on(job: AlwaysOnJob, f: Flyer) -> Work:
    travel = travel_min(job, f.cruise_ms)
    on = f.flight_min - travel
    if on <= 0.0:
        raise JobError(
            f"the way to the station and back takes {travel:.0f} min, but a flight has"
            f" {f.flight_min:.0f} min",
            "raise the endurance or the cruise speed, or start closer (distance_km)",
        )
    cycle = f.flight_min + job.turnaround_min
    why = (
        f"of every {cycle:.0f} min ({f.flight_min:.0f} in the air, {job.turnaround_min:g} on the"
        f" ground) a drone is on station for {on:.0f}"
    )
    says = "a drone on station {:.0f} % of the time"
    return Work(cycle / on, 1, why, says, 100.0 * on / cycle, whole=100.0)


def work_of(job: Job, f: Flyer) -> Work:
    """What the job asks when this drone does all of it; JobError names what blocks it."""
    if job.kind == "route":
        return _route(job, f)
    if job.kind == "area":
        return _area(job, f)
    return _points(job, f) if job.kind == "points" else _always_on(job, f)


def flyer(b: Brief, cruise_ms: float | None = None) -> Flyer:
    """The drone of a brief; cruise_ms: the speed its finished design cruises at."""
    if cruise_ms is None or b.endurance_min is not None:
        return Flyer(cruise_ms or b.cruise_speed_ms, flight_min(b))
    return Flyer(cruise_ms, flight_min(b) * b.cruise_speed_ms / cruise_ms)


def spares(copies: int) -> int:
    """Spare drones to build beside the count."""
    return math.ceil(copies / number("team_spares_per") - TINY)


def _solo(name: str, given: object, job: Job, f: Flyer) -> Size:
    """The count of a type that is not carried."""
    try:
        w = work_of(job, f)
    except JobError as exc:
        if given == "auto":
            raise TeamError(f"{name}: {exc}", exc.fix) from exc
        n = int(str(given or 1))
        return Size(n, None, spares(n), f"cannot do the job: {exc}", "not the job")
    n = w.needed if given == "auto" else int(str(given or 1))
    why = w.why if given == "auto" or n == w.needed else f"{w.why}; the job needs {w.needed}"
    return Size(n, w.needed, spares(n), why, w.with_copies(n))


def _mini(team: Team, name: str, f: Flyer, carrier_min: float) -> Size:
    """A mini's count: every place on the carriers, or the user's number."""
    places = team.places(name)
    given = team.types[name].copies
    n = places if given in (None, "auto") else int(str(given))
    trips = math.floor(carrier_min / (f.flight_min + number("team_wing_recharge_min")))
    why = (
        f"the carriers hold {places}; recharged on the wing, each could make {max(1, trips)}"
        " trip(s) per carrier flight, which is not planned on: docking in the air is unproven"
    )
    return Size(n, None, spares(n), why, f"{min(n, places)} of {places} places filled")


def sized(
    team: Team, folder: Path, cruise_ms: dict[str, float] | None = None
) -> tuple[Team, dict[str, Size]]:
    """(the team with every `auto` worked out, the count of each type). cruise_ms: the speeds of
    finished designs."""
    speeds = cruise_ms or {}
    flyers = {n: flyer(type_brief(team, folder, n)[0], speeds.get(n)) for n in team.types}
    sizes: dict[str, Size] = {}
    for name in sorted(team.types, key=lambda n: bool(team.carriers_of(n))):  # carriers first
        lead = team.carriers_of(name)
        if lead:
            sizes[name] = _mini(team, name, flyers[name], flyers[lead[0]].flight_min)
        else:
            sizes[name] = _solo(name, team.types[name].copies, team.job, flyers[name])
        t = team.types[name].model_copy(update={"copies": sizes[name].copies})
        team = team.model_copy(update={"types": {**team.types, name: t}})
    for name in team.types:
        check_copies(team, name)
    return team, {n: sizes[n] for n in team.order()}


def _noun(job: Job) -> str:
    """The job in one word."""
    words = {"route": "patrol", "area": "survey", "points": "tour", "always_on": "watch"}
    return words[job.kind]


def _purpose(team: Team, mini: str, copies: int) -> str:
    """What the minis of a type are for, as team.yaml says it."""
    many, does = copies > 1, (team.types[mini].does or "").strip().rstrip(".")
    who = f"The {mini}s" if many else f"The {mini}"
    if not does:
        verb = "do" if many else "does"
        return (
            f"{who} {verb} a job of {'their' if many else 'its'} own, which team.yaml leaves out."
        )
    return f"{who} {does}." if many else f"{who} is there to {does}."


def plain_test(team: Team, sizes: dict[str, Size]) -> str:
    """Does one drone, or copies of one type, do the job as well as this (sized) team? One line."""
    total = sum(s.copies for s in sizes.values())
    able = {n: s.needed for n, s in sizes.items() if s.needed is not None}
    if not able:
        return "No type of this team can do the job; the counts say what blocks each one."
    best = min(able, key=lambda n: (able[n], n))
    need = able[best]
    minis = [n for n in team.types if team.carriers_of(n)]
    if minis and best not in minis:
        few = need <= sizes[best].copies
        what = f"the {best}" if need == 1 else f"{need} copies of the {best}"
        start = f"The {_noun(team.job)} needs {'only ' if few else ''}{what}"
        start += "." if few else f", and the team has {sizes[best].copies}: it is too small."
        return " ".join([start, *(_purpose(team, n, sizes[n].copies) for n in minis)])
    if total == 1:
        return f"One {best} does this job."
    if need == 1:
        return f"One {best} alone does this job as well as the team of {total}."
    if need < total or (need == total and len(team.types) > 1):
        return f"{need} copies of {best} do this job as well as the team of {total}."
    if need == total:
        return f"This job needs all {total} copies of {best}; one alone is not enough."
    return f"The team of {total} is too small: the job needs {need} copies of {best}."

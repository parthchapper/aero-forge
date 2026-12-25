"""Times and distances of a team's job (plan 4 T4): what the wind leaves of the cruise speed, and
the range or endurance a type needs when its brief gives none."""

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aeroforge.constants import number
from aeroforge.errors import InputError

if TYPE_CHECKING:
    from aeroforge.team import AlwaysOnJob, AreaJob, Job, PointsJob, RouteJob, Team

TINY = 1e-9  # a result this close under a whole number is that number


class JobError(InputError):
    """The job cannot be done this way; the message names what blocks it, `fix` what to change."""

    def __init__(self, message: str, fix: str) -> None:
        super().__init__(message)
        self.fix = fix


def one_way_ms(cruise_ms: float, wind_ms: float) -> float:
    """Ground speed straight into the wind [m/s]."""
    if cruise_ms <= wind_ms:
        raise JobError(
            f"the wind ({wind_ms:g} m/s) is as fast as the drone ({cruise_ms:g} m/s cruise)",
            "raise cruise_speed_ms, or lower the job's wind_ms",
        )
    return cruise_ms - wind_ms


def ground_ms(cruise_ms: float, wind_ms: float) -> float:
    """Average ground speed there and back, along the wind [m/s]."""
    one_way_ms(cruise_ms, wind_ms)
    return (cruise_ms**2 - wind_ms**2) / cruise_ms


def minutes(km: float, speed_ms: float) -> float:
    """Minutes to fly a distance."""
    return km * 1000.0 / speed_ms / 60.0


def trip_km(job: "RouteJob") -> float:
    """One full trip of a route: there and back, or once round a loop [km]."""
    return job.length_km * (1.0 if job.closed else 2.0)


def travel_min(job: "AreaJob | PointsJob | AlwaysOnJob", cruise_ms: float) -> float:
    """From the base to the job and back [min]."""
    return minutes(2.0 * job.distance_km, ground_ms(cruise_ms, job.wind_ms))


def area_rate_m2_s(job: "AreaJob", cruise_ms: float) -> float:
    """New ground covered per second."""
    return ground_ms(cruise_ms, job.wind_ms) * job.strip_m * (1.0 - job.overlap)


def point_min(job: "PointsJob", cruise_ms: float) -> float:
    """One point: the way to it and the time at it [min]."""
    return minutes(job.spacing_km, ground_ms(cruise_ms, job.wind_ms)) + job.minutes_each


def farthest_km(job: "Job") -> float:
    """The farthest a drone gets from its base on this job [km]."""
    if job.kind == "route":
        return job.length_km / (2.0 if job.closed else 1.0)
    if job.kind == "area":
        return job.distance_km + math.sqrt(2.0 * job.area_km2)
    if job.kind == "points":
        return job.distance_km + job.count * job.spacing_km
    return job.distance_km


@dataclass(frozen=True)
class Need:
    """What a brief must ask for, and why."""

    field: str  # range_km or endurance_min
    value: float
    why: str


def mission_need(team: "Team", name: str, cruise_ms: float) -> Need:
    """The range or endurance the job asks of a type that cruises at cruise_ms."""
    if team.carriers_of(name):
        return _mini_need(team, name, cruise_ms)
    job = team.job
    if job.kind == "route":
        trip = trip_km(job)
        air = trip * cruise_ms / ground_ms(cruise_ms, job.wind_ms)
        why = f"one full trip of {trip:g} km, as {air:.1f} km through {job.wind_ms:g} m/s of wind"
        return Need("range_km", round(air, 2), why)
    travel = travel_min(job, cruise_ms)
    most = number("team_flight_max_min") - travel
    if job.kind == "always_on":
        work, what = number("team_station_min"), "on station"
    elif job.kind == "area":
        whole = job.area_km2 * 1e6 / area_rate_m2_s(job, cruise_ms) / 60.0
        work, what = min(whole, job.time_limit_min - travel), "over the area"
    else:
        whole = job.count * point_min(job, cruise_ms)
        work, what = min(whole, job.time_limit_min - travel), "at the points"
    work = min(work, most)
    if work <= 0.0:
        raise JobError(
            f"{name}: the way to the job and back takes {travel:.0f} min and leaves no time for it",
            "raise cruise_speed_ms or time_limit_min, or start closer (distance_km)",
        )
    return Need(
        "endurance_min", round(work + travel, 1), f"{work:.0f} min {what}, {travel:.0f} min travel"
    )


def _mini_need(team: "Team", name: str, cruise_ms: float) -> Need:
    """A mini rides out docked. It flies its own job, the way back to the carrier and some docking
    tries, and must still reach the base or a landing place when docking fails."""
    t, job = team.types[name], team.job
    into_wind = one_way_ms(cruise_ms, job.wind_ms)
    work = number("team_mini_job_min") if t.job_min is None else t.job_min
    back = minutes(number("team_mini_back_km"), into_wind)
    tries = number("team_docking_min")
    away = farthest_km(job) if t.landing_km is None else t.landing_km
    home = minutes(away, into_wind)
    where = "the base" if t.landing_km is None else "a landing place"
    why = (
        f"{work:g} min of its own job, {back:.0f} min back to the carrier, {tries:g} min of docking"
        f" tries, and {home:.0f} min to {where} {away:g} km away if docking fails"
    )
    return Need("endurance_min", round(work + back + tries + home, 1), why)

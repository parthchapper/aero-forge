"""Benchmarks against real aircraft (P5): an explicit design.yaml and a spec.yaml of published
values per aircraft, evaluated at the published weight and CG.

The designs are not balanced or re-sized (no prepare step): the engine's numbers are read off the
published aircraft as it is. Mass is predicted from the geometry and compared on its own; the aero
quantities are flown at the published weight, so a mass error does not leak into them."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml
from pydantic import ValidationError

from aeroforge.aero import CRUISE_POINT, STALL_POINT
from aeroforge.brief import launch_value, resolve
from aeroforge.checks import (
    Inputs,
    check_energy,
    check_power,
    check_stall,
    check_static,
    check_structure,
    check_trim,
)
from aeroforge.constants import number
from aeroforge.derive import electric_w
from aeroforge.mass import total_mass_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Brief, Design, FlightPoint, Requirements
from aeroforge.tier2 import tier2
from aeroforge.trim import AeroResult, tier1
from aeroforge.tunnel import solve
from aeroforge.tunnel_body import blended_wings
from aeroforge.tunnel_solver import TunnelError

SPEC_FILE, DESIGN_FILE = "spec.yaml", "design.yaml"
LOITER_ID, PULLUP_ID, GUST_ID = "P2", "P5", "P6"
# predicted quantities that have a published counterpart and a correction factor
QUANTITIES = ("mass_kg", "stall_speed_ms", "cruise_power_w", "endurance_min")
_PUBLISHED = {"mass_kg": "auw_kg"}
# the engine checks a flying aircraft should pass (lateral, fit and efficiency need a full design)
CHECKS = (check_static, check_trim, check_stall, check_power, check_energy, check_structure)


class BenchmarkError(ValueError):
    """A benchmark folder is missing a file or a value the run needs."""


@dataclass(frozen=True)
class Benchmark:
    """One real aircraft: its spec (published values, evaluation inputs) and its geometry."""

    key: str
    spec: dict
    design: Design


def published(b: Benchmark, quantity: str) -> float | None:
    """The published value of a quantity, or None when none was found."""
    value = b.spec["published"].get(_PUBLISHED.get(quantity, quantity), {}).get("value")
    return None if value is None else float(value)


def load(folder: Path) -> Benchmark:
    """The benchmark in one folder."""
    try:
        spec = yaml.safe_load((folder / SPEC_FILE).read_text(encoding="utf-8"))
        design = Design.model_validate(
            yaml.safe_load((folder / DESIGN_FILE).read_text(encoding="utf-8"))
        )
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise BenchmarkError(f"{folder}: {exc}") from exc
    return Benchmark(folder.name, spec, design)


def load_all(root: Path) -> tuple[Benchmark, ...]:
    """Every benchmark under root (the folders holding a spec.yaml), by name."""
    folders = sorted(p.parent for p in root.glob(f"*/{SPEC_FILE}"))
    if not folders:
        raise BenchmarkError(f"{root}: no benchmark folders (each needs {SPEC_FILE})")
    return tuple(load(f) for f in folders)


def requirements(b: Benchmark) -> Requirements:
    """Requirements that describe the published aircraft: its weight, pack and speeds."""
    ev = b.spec["evaluation"]
    weight = published(b, "mass_kg")
    battery = published(b, "battery_wh") or ev.get("battery_wh")
    if weight is None or battery is None:
        raise BenchmarkError(f"{b.key}: needs a published weight and a battery energy")
    area = b.design.lifting_area_m2
    cruise, launch = float(ev["cruise_speed_ms"]), float(ev["launch_speed_ms"])
    span = 2 * max(abs(c.le_m[1]) for s in b.design.surfaces for c in s.sections)
    n_limit, gust = number("n_limit_default", "checks"), number("gust_ms_default", "checks")
    pullup = cruise * number("dash_cruise_ratio", "checks")
    return Requirements(
        mtow_kg=weight,
        lifting_area_min_m2=area,
        span_max_m=span,
        ref_length_m=number("ref_length_per_sqrt_area") * float(np.sqrt(area)),
        battery_wh=float(battery),
        payload_box_m=(0.1, 0.05, 0.03),
        recovery=b.spec["evaluation"].get("recovery", "belly"),
        points=(
            FlightPoint(id=STALL_POINT, speed_ms=launch, load_factor=1.0),
            FlightPoint(id=LOITER_ID, speed_ms=cruise, load_factor=1.0),
            FlightPoint(id=CRUISE_POINT, speed_ms=cruise, load_factor=1.0),
            FlightPoint(id=PULLUP_ID, speed_ms=pullup, load_factor=n_limit),
            FlightPoint(id=GUST_ID, speed_ms=cruise, load_factor=1.0, gust_ms=gust),
        ),
    )


def cg_m(b: Benchmark, req: Requirements) -> np.ndarray:
    """The evaluation CG: the spec's station, at the height of the engine's mass model."""
    items = flown_items(b.design, req, 0.0)
    z = sum(i.mass_kg * i.xyz_m[2] for i in items) / total_mass_kg(items)
    return np.array([float(b.spec["evaluation"]["cg_x_m"]), 0.0, z])


def _tier_numbers(aero: AeroResult, cg_x: float) -> dict[str, float]:
    """Cruise trim numbers of one tier."""
    t = next(t for t in aero.trims if t.point == CRUISE_POINT)
    return {
        "static_margin": t.static_margin,
        "neutral_point_x_m": cg_x + t.static_margin * aero.flight.c_ref_m,
        "cl_cruise": t.cl,
        "l_over_d_cruise": t.cl / t.cd,
        "stall_speed_ms": aero.stall_speed_ms,
    }


def _tunnel_numbers(
    b: Benchmark, req: Requirements, cg: np.ndarray, aero: AeroResult
) -> dict[str, float | str]:
    """The wind tunnel at the evaluation CG: blended body, else (as the tunnel does) wings only."""
    cruise = next(t for t in aero.trims if t.point == CRUISE_POINT)
    wings, _ = blended_wings(b.design)
    try:
        try:
            s = solve(b.design, req, cg, cruise.speed_ms, wings, cruise.cl)
        except TunnelError:
            s = solve(b.design, req, cg, cruise.speed_ms, None, cruise.cl)
    except TunnelError as exc:
        return {"refused": str(exc)}
    dv, dp = s.derived, s.point
    alpha = dv.best_l_over_d_alpha_deg - dv.alpha_zero_lift_deg
    return {
        "static_margin": dv.static_margin,
        "neutral_point_x_m": dv.neutral_point_x_m,
        "l_over_d_cruise": dp.l_over_d,
        "l_over_d_best": dv.best_l_over_d,
        "cl_best": dv.cl_alpha_per_rad * float(np.radians(alpha)),
    }


def _brief(b: Benchmark, req: Requirements) -> Brief:
    """The mission the checks judge the aircraft against: hand launch, default stall limit, and
    the published endurance (10 min where none is published)."""
    return Brief(
        payload_mass_kg=1e-6,
        payload_box_m=req.payload_box_m,
        span_max_m=req.span_max_m,
        cruise_speed_ms=float(b.spec["evaluation"]["cruise_speed_ms"]),
        endurance_min=published(b, "endurance_min") or 10.0,
        launch="hand",
        stall_max_ms=launch_value("launch_stall_max_ms", "hand"),
    )


def engine_check_margins(b: Benchmark, req: Requirements, aero: AeroResult) -> dict[str, float]:
    """Margin of each engine check on the aircraft as published (>= 0 passes)."""
    x = Inputs(b.design, resolve(_brief(b, req)), req, flown_items(b.design, req, 0.0), aero)
    return {r.id: r.margin for r in (check(x) for check in CHECKS)}


def predict(b: Benchmark) -> dict[str, object]:
    """Engine (both tiers) and tunnel predictions of one benchmark, with no correction."""
    req = requirements(b)
    cg = cg_m(b, req)
    a1 = tier1(b.design, req, (cg, cg), req.mtow_kg)
    a2 = tier2(b.design, req, (cg, cg), req.mtow_kg)
    speed = float(b.spec["evaluation"]["cruise_speed_ms"])
    power = electric_w(a1, CRUISE_POINT, speed)  # tier 1: the tier the search and energy use
    usable_j = req.battery_wh * number("battery_usable_frac") * 3600.0
    return {
        "mass_kg": total_mass_kg(flown_items(b.design, req, 0.0)),
        "stall_speed_ms": a1.stall_speed_ms,
        "cruise_power_w": power,
        "endurance_min": usable_j / power / 60.0,
        "tier1": _tier_numbers(a1, float(cg[0])),
        "tier2": _tier_numbers(a2, float(cg[0])),
        "tunnel": _tunnel_numbers(b, req, cg, a2),
        "checks": engine_check_margins(b, req, a1),
    }


def error_pct(predicted: float, value: float) -> float:
    """Signed error of a prediction as a percentage of the published value."""
    return 100.0 * (predicted - value) / value


def errors(b: Benchmark, predicted: dict[str, object]) -> dict[str, float | None]:
    """% error per quantity; None where nothing is published."""
    out: dict[str, float | None] = {}
    for q in QUANTITIES:
        value = published(b, q)
        out[q] = None if value is None else error_pct(float(predicted[q]), value)
    return out


def factors(rows: list[dict]) -> dict[str, dict[str, object]]:
    """Correction factor per quantity: the geometric mean of published / predicted over the
    benchmarks that publish it, with their names."""
    out: dict[str, dict[str, object]] = {}
    for q in QUANTITIES:
        used = [(r["benchmark"], 1.0 + r["error_pct"][q] / 100.0) for r in rows
                if r["error_pct"][q] is not None]  # fmt: skip
        if used:
            logs = [-np.log(ratio) for _, ratio in used]
            out[q] = {"value": float(np.exp(np.mean(logs))), "benchmarks": [n for n, _ in used]}
    return out


def run(root: Path) -> dict[str, object]:
    """Predictions, errors and factors of every benchmark under root."""
    rows = []
    for b in load_all(root):
        predicted = predict(b)
        rows.append(
            {
                "benchmark": b.key,
                "predicted": predicted,
                "published": {q: published(b, q) for q in (*QUANTITIES, "static_margin")},
                "error_pct": errors(b, predicted),
            }
        )
    return {"benchmarks": rows, "factors": factors(rows)}

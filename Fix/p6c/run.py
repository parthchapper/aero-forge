"""Parts 2a, 2c and 2d for every refined p1_ref finalist, and 2b for f00.

usage: python run.py [finalist ...]     writes results/<finalist>.json
"""

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np
from aeroforge.aero import buildup_samples, flight_points, flight_state, point_speeds
from aeroforge.balance import _slide
from aeroforge.brief import launch_speed_ms, resolve
from aeroforge.checks import _report
from aeroforge.fitcheck import fit_margins
from aeroforge.mass import BASIS_OWN, cg_range, mass_items, total_mass_kg
from aeroforge.refine_search import REPAIRED_STATUSES, required_checks
from aeroforge.tier2 import tier2, vlm_samples
from aeroforge.trim import evaluate as trim_evaluate
from aeroforge.trim import tier1, trim_point
from aeroforge.tunnel import analyse
from aeroforge.tunnel_solver import TunnelError

import common


def _checks(report) -> dict[str, float]:  # noqa: ANN001
    return {c.id: round(c.margin, 4) for c in report.checks}


def _failed(report) -> list[str]:  # noqa: ANN001
    need = required_checks(report.bar)
    return [c.id for c in report.checks if c.id in need and not c.passed]


def _samples(design, req, speeds, ref):  # noqa: ANN001, ANN202
    cruise = next(p.speed_ms for p in req.points if p.id == "P3")
    return {
        1: buildup_samples(design, req, speeds, cruise, ref),
        2: vlm_samples(design, req, speeds, cruise, ref)[0],
    }


def _trim_stall(design, req, brief, items, samples, weight, x, aft, capped):  # noqa: ANN001, ANN202
    """Worst trim and stall margins of tier 1 and tier 2 with the whole CG range at x."""
    cg = np.array([x, aft[1], aft[2]])
    worst = {}
    for tier, sm in samples.items():
        aero = trim_evaluate(design, req, (cg, cg), lambda *_, s=sm: s, tier, weight)
        rep = _report(design, brief, req, items, replace(aero, tier=1), capped, BASIS_OWN)
        for c in rep.checks:
            if c.id in ("trim", "stall"):
                worst[c.id] = min(worst.get(c.id, np.inf), c.margin)
    return worst


def cg_limits(design, req, brief, m, capped) -> dict:  # noqa: ANN001
    """Aft limit: the lower of the tier-1 and tier-2 neutral points minus FLOOR. Forward limit: the
    most forward CG where trim and stall still pass at both tiers."""
    items, cgs, weight = common.flown(design, req, brief)
    aft, c = cgs[1], m["c_ref"]
    np1 = m["cg_aft_x"] + min(m["tier1"].values()) * c
    np2 = m["cg_aft_x"] + min(m["tier2"].values()) * c
    samples = _samples(design, req, point_speeds(req), aft)

    def ok(x: float) -> bool:
        worst = _trim_stall(design, req, brief, items, samples, weight, x, aft, capped)
        return min(worst.values()) >= 0.0

    aft_limit = min(np1, np2) - common.FLOOR * c
    out = {"np1_x": np1, "np2_x": np2, "aft_limit_x": aft_limit, "fwd_limit_x": None}
    out["at_aft_limit"] = _trim_stall(
        design, req, brief, items, samples, weight, aft_limit, aft, capped
    )
    if min(out["at_aft_limit"].values()) < 0.0:
        return out
    lo, hi = aft_limit - 0.8 * c, aft_limit  # hi passes
    if ok(lo):
        out["fwd_limit_x"], out["fwd_limit_beyond"] = lo, True
        return out
    for _ in range(14):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if ok(mid) else (mid, hi)
    out["fwd_limit_x"] = hi
    return out


def f00_shifts(design, report, req, brief) -> list[dict]:  # noqa: ANN001
    """Part 2b: geometry and incidence fixed, the whole CG range moved forward by 0, 9, 21 mm."""
    items, cgs, weight = common.flown(design, req, brief)
    speed = launch_speed_ms(resolve(brief))
    base = next(p for p in flight_points(req) if p.id == "P1")
    launch = (
        replace(base, speed_ms=speed)
        if hasattr(base, "__dataclass_fields__")
        else (base.model_copy(update={"speed_ms": speed}))
    )
    speeds = np.unique(np.append(point_speeds(req), speed))
    samples = _samples(design, req, speeds, cgs[1])
    rows = []
    for mm in (0.0, 9.0, 21.0):
        d = np.array([mm / 1000, 0.0, 0.0])
        moved = (cgs[0] - d, cgs[1] - d)
        row = {"shift_mm": mm, "cg_fwd_x": float(moved[0][0]), "cg_aft_x": float(moved[1][0])}
        for tier, fn in ((1, tier1), (2, tier2)):
            aero = fn(design, req, moved, weight)
            rep = _report(design, brief, req, items, aero, report.fin_scale_capped, BASIS_OWN)
            by_id = {c.id: c for c in rep.checks}
            flight = flight_state(design, req, weight)
            t = trim_point(samples[tier], launch, 1.0, "fwd", moved[0], flight)
            row[f"tier{tier}"] = {
                "margins": _checks(rep),
                "static": [
                    by_id["static"].detail["static_margin_min"],
                    by_id["static"].detail["static_margin_max"],
                ],
                "launch_speed_margin": by_id["stall"].detail["launch_speed"],
                "tw_margin": by_id["power"].detail["thrust_to_weight"],
                "max_deflection_deg": max(
                    abs(x.deflection_deg) for x in aero.trims if x.point in common.steady(req)
                ),
                "launch_deflection_deg": t.deflection_deg,
                "launch_cl": t.cl,
                "clmax": aero.clmax,
                "stall_speed_ms": aero.stall_speed_ms,
            }
        row.update(reach(design, req, brief, mm, items))
        rows.append(row)
    return rows


def reach(design, req, brief, mm: float, flown) -> dict:  # noqa: ANN001
    """How far the box slide gets toward a CG mm forward, and the nose ballast for the rest."""
    payload = brief.payload_mass_kg
    aft0 = float(cg_range(mass_items(design, req, payload))[1][0])
    if mm == 0.0:
        return {"slide_reaches_mm": 0.0, "ballast_g": 0.0}
    moved, battery_dx, stack_dx = _slide(design, req, payload, aft0 - mm / 1000)
    got = (aft0 - float(cg_range(mass_items(moved, req, payload))[1][0])) * 1000
    rest = max(0.0, mm - got) / 1000
    x_cg = float(cg_range(flown)[1][0]) - got / 1000
    x_ballast = common.nose_x(design) + 0.02  # assumed: ballast 20 mm behind the nose
    grams = 1000 * total_mass_kg(flown) * rest / (x_cg - rest - x_ballast)
    before, after = fit_margins(design, req), fit_margins(moved, req)
    return {
        "fit_before": min(before.values()),
        "fit_after_slide": min(after.values()),
        "slide_reaches_mm": got,
        "ballast_g": grams if rest > 2e-4 else 0.0,
        "battery_dx_mm": battery_dx * 1000,
        "stack_dx_mm": stack_dx * 1000,
    }


def ruled(genome, brief, req, before) -> dict:  # noqa: ANN001
    """The design re-balanced under the rule, judged as `verify` would, plus tier-1 trim/stall."""
    d2, r2, info = common.apply_rule(genome, brief, req)
    items, cgs, weight = common.flown(d2, req, brief)
    r1 = _report(d2, brief, req, items, tier1(d2, req, cgs, weight), r2.fin_scale_capped, BASIS_OWN)
    return {
        **info,
        "failed": _failed(r2),
        "margins": _checks(r2),
        "tier1_trim": _checks(r1)["trim"],
        "tier1_stall": _checks(r1)["stall"],
        "body_shift_mm": (r2.body_shift_m - before.body_shift_m) * 1000,
        "nose_x": common.nose_x(d2),
    }


def one(fid: str) -> str:
    t0 = time.time()
    brief, row = common.p1_brief(), common.refined_rows()[fid]
    genome, req = common.refined_input(fid)
    design, report = common.judge(genome, brief, req)
    stored = {c["id"]: c["margin"] for c in row["after"]}
    now = _checks(report)
    m = common.both_tiers(design, req, brief)
    try:
        tun = analyse(design, req, brief.payload_mass_kg, "p1_ref", fid).derived
        tunnel = {"sm": tun.static_margin, "np_x": tun.neutral_point_x_m}
    except TunnelError as e:  # the tunnel refuses sweeps that break its own validity rules
        tunnel = {"sm": None, "np_x": None, "refused": str(e)}
    out = {
        "id": fid,
        "status": row["status"],
        "reproduces_refined": all(abs(now.get(k, 9) - v) <= 2e-3 for k, v in stored.items()),
        "margin_diffs": {
            k: [v, now.get(k)] for k, v in stored.items() if abs(now.get(k, 9) - v) > 2e-3
        },
        "nose_x": common.nose_x(design),
        "base": m,
        "tunnel": tunnel,
        "failed_now": _failed(report),
        "limits": cg_limits(design, req, brief, m, report.fin_scale_capped),
    }
    if fid == "f00":
        out["shifts"] = f00_shifts(design, report, req, brief)
    out["rule"] = ruled(genome, brief, req, report)
    out["was_repaired"] = row["status"] in REPAIRED_STATUSES
    common.RESULTS.mkdir(exist_ok=True)
    (common.RESULTS / f"{fid}.json").write_text(json.dumps(out, indent=1, default=float), "utf-8")
    took = f"{time.time() - t0:.0f} s"
    return f"{fid} done: reproduces={out['reproduces_refined']} rule={out['rule']['stop']} {took}"


if __name__ == "__main__":
    ids = sys.argv[1:] or list(common.refined_rows())
    with ProcessPoolExecutor(max_workers=min(10, len(ids))) as pool:
        for line in pool.map(one, ids):
            print(line, flush=True)

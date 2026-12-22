"""report.md section "Balance and stability" (P7; drafted in Fix/p6c).

The delivered design is flown at tier 1 and tier 2 at its own mass. The CG range to use ends aft
where the lower tier still has the bottom of the static band at the worst flown point, and forward
where the higher tier reaches the top of the band, or further forward to hold the design's own CG
range or its payload travel, never past the point where trim or stall fails in either tier."""

from dataclasses import dataclass

import numpy as np

from aeroforge.aero import CRUISE_POINT, AeroError, Samples, buildup_samples, point_speeds
from aeroforge.brief import resolve
from aeroforge.cg_rule import aft_margins
from aeroforge.checks import Inputs, check_stall, check_trim
from aeroforge.constants import numbers
from aeroforge.mass import BASIS_OWN, MassItem, cg_range, own_weight_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Brief, Design, Requirements
from aeroforge.tier2 import vlm_samples
from aeroforge.trim import AeroResult, evaluate

TITLE = "## Balance and stability"
GLIDE = "**Glide test before powered flight.**"
BISECT = 14  # halvings of the forward-limit search (well under 0.1 mm)


@dataclass(frozen=True)
class Stability:
    """Static margins (by tier, by flown point) at the aft CG, and the CG limits, x in m."""

    margins: dict[int, dict[str, float]]
    cg_fwd_x: float
    cg_aft_x: float
    nose_x: float
    c_ref_m: float
    fwd_limit_x: float
    aft_limit_x: float
    cap_x: float  # forward of this the higher tier is over the top of the band
    flies: bool  # trim and stall pass at the aft limit


def nose_x(d: Design) -> float:
    """x of the foremost body nose, else of the foremost leading edge [m]."""
    if d.bodies:
        return float(min(b.nose_m[0] for b in d.bodies))
    return float(min(c.le_m[0] for s in d.surfaces for c in s.sections))


class _Flight:
    """A design with its samples at both tiers: trims it about any CG without new aero runs."""

    def __init__(self, d: Design, brief: Brief, req: Requirements) -> None:
        self.d, self.req, self.brief = d, req, resolve(brief)
        self.items: tuple[MassItem, ...] = flown_items(d, req, brief.payload_mass_kg, BASIS_OWN)
        self.cgs = cg_range(self.items)
        self.weight = own_weight_kg(self.items, BASIS_OWN)
        speeds = point_speeds(req)
        cruise = next(p.speed_ms for p in req.points if p.id == CRUISE_POINT)
        self.samples: dict[int, Samples] = {
            1: buildup_samples(d, req, speeds, cruise, self.cgs[1]),
            2: vlm_samples(d, req, speeds, cruise, self.cgs[1])[0],
        }

    def aero(self, tier: int, cgs: tuple[np.ndarray, np.ndarray]) -> AeroResult:
        """Trims of the tier over cgs."""
        sm = self.samples[tier]
        return evaluate(self.d, self.req, cgs, lambda *_: sm, tier, self.weight)

    def flies(self, x: float) -> bool:
        """Trim and stall pass in both tiers with the CG at x."""
        cg = np.array([x, *self.cgs[1][1:]])
        try:
            inputs = [
                Inputs(
                    self.d,
                    self.brief,
                    self.req,
                    self.items,
                    self.aero(t, (cg, cg)),
                    False,
                    BASIS_OWN,
                )
                for t in self.samples
            ]
        except AeroError:
            return False
        return all(c(x_in).passed for x_in in inputs for c in (check_trim, check_stall))


def _forward_limit(f: _Flight, wanted_x: float, aft_x: float) -> float:
    """wanted_x when the design flies there, else the most forward CG where it does."""
    if wanted_x >= aft_x or f.flies(wanted_x):
        return min(wanted_x, aft_x)
    bad, ok = wanted_x, aft_x
    for _ in range(BISECT):
        mid = (bad + ok) / 2
        bad, ok = (bad, mid) if f.flies(mid) else (mid, ok)
    return ok


def stability(d: Design, brief: Brief, req: Requirements) -> Stability:
    """Both tiers' margins of d and the CG range to use. AeroError when a tier cannot fly it."""
    f = _Flight(d, brief, req)
    lo, hi = numbers("static_margin_band", "checks")
    aero = {t: f.aero(t, f.cgs) for t in f.samples}
    margins = {t: aft_margins(a, req) for t, a in aero.items()}
    values = [v for m in margins.values() for v in m.values()]
    c = float(aero[2].flight.c_ref_m)
    fwd_x, aft_x = float(f.cgs[0][0]), float(f.cgs[1][0])
    aft_limit = aft_x + (min(values) - lo) * c
    cap = aft_x + (max(values) - hi) * c
    wanted = min(cap, fwd_x, aft_limit - (aft_x - fwd_x))
    ok = f.flies(aft_limit)
    fwd = _forward_limit(f, wanted, aft_limit) if ok else aft_limit
    return Stability(margins, fwd_x, aft_x, nose_x(d), c, fwd, aft_limit, cap, ok)


def _range_lines(s: Stability) -> list[str]:
    """The CG range, where it is nose-heavy, and where the design as delivered sits in it."""

    def mm(x: float) -> str:
        return f"{1000 * (x - s.nose_x):.0f}"

    lo, hi = numbers("static_margin_band", "checks")
    if not s.flies:
        return ["- **CG range to use: none.** Trim or stall fails at the aft limit."]
    out = [
        f"- **CG range to use: {mm(s.fwd_limit_x)} to {mm(s.aft_limit_x)} mm behind the nose, in"
        f" every loading** (payload in and out). At the aft end the lower tier still gives"
        f" {lo:.0%}; trim and stall pass at both ends in both tiers."
    ]
    if s.cap_x > s.fwd_limit_x + 5e-4:
        over = s.cap_x >= s.aft_limit_x
        where = "over this whole range" if over else f"ahead of {mm(s.cap_x)} mm"
        out.append(
            f"- Nose-heavy {where}: one tier reads more than {hi:.0%}, the top of the engine's"
            " band. More stable, slower to answer the elevator."
        )
    behind = 1000 * (s.cg_aft_x - s.aft_limit_x)
    at = (
        f"its aft end is **{behind:.0f} mm behind the aft limit: move the battery forward**"
        if behind > 0.5
        else "its aft end is inside the aft limit"
    )
    return [*out, f"- As delivered it balances at {mm(s.cg_fwd_x)} to {mm(s.cg_aft_x)} mm; {at}."]


def _spread_lines(s: Stability, tunnel: float | None) -> list[str]:
    """Cruise and worst-point margins by method, and how far they disagree."""
    cruise = {t: m[CRUISE_POINT] for t, m in s.margins.items()}
    named = [("tier 1 (AeroBuildup)", cruise[1]), ("tier 2 (VLM)", cruise[2])]
    named += [("wind tunnel (VLM)", tunnel)] if tunnel is not None else []
    values = [v for _, v in named]
    spread = max(values) - min(values)
    lowest = min(v for m in s.margins.values() for v in m.values())
    return [
        "- Static margin at cruise, aft CG: "
        + ", ".join(f"{n} {v:.1%}" for n, v in named)
        + f". **They differ by {spread:.1%} of the mean chord ({1000 * spread * s.c_ref_m:.0f} mm"
        f" of CG).** Lowest at any flight point: {lowest:.1%}. Tier 2 and the tunnel are the same"
        " kind of method, so their agreement is not a second opinion."
    ]


def stability_section(d: Design, brief: Brief, req: Requirements, tunnel: dict | None) -> str:
    """The "Balance and stability" section of report.md for the delivered design."""
    sm = float(tunnel["derived"]["static_margin"]) if tunnel else None
    try:
        s = stability(d, brief, req)
        body = [*_range_lines(s), *_spread_lines(s, sm)]
    except AeroError as exc:
        body = [f"- **CG range to use: not known.** A tier could not fly the design ({exc})."]
    glide = (
        f"- {GLIDE} None of these figures has been measured. Start at the forward end and move the"
        " CG back in small steps."
    )
    return "\n".join(["", TITLE, "", *body, glide]) + "\n"

"""When no real battery suits a drone as it is (plan 4 T6): refine sizes the drone again around the
closest real one, whose packs then stay fixed. The drone keeps its calculated battery when that does
not work out either."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from aeroforge.models import Brief, Design, Requirements
from aeroforge.parts_fit import Fit, Option, choose_parts, wings_come_off, with_parts
from aeroforge.refine_limits import YAML_LIMITS, RefineLimits
from aeroforge.stock import part


@dataclass(frozen=True)
class Bought:
    """A drone with its real parts. row: its new row of refined.json when refine ran again."""

    genome: np.ndarray
    req: Requirements
    design: Design
    report: object  # CheckReport
    row: dict[str, object] | None = None
    note: str = ""


def buy(
    genome: np.ndarray,
    brief: Brief,
    req: Requirements,
    used: tuple[str, ...],
    limits: RefineLimits = YAML_LIMITS,
) -> Bought:
    """The drone with bought parts, sized again around a real battery when it needs that."""
    fit = Fit(genome, brief, req)
    plain = Bought(genome, *choose_parts(fit, used))
    if plain.req.stock is None or plain.req.stock.battery is not None or not fit.near:
        return plain
    gap, pack = min(fit.near, key=lambda near: near[0])
    again = refit(fit, pack, used, limits)
    told = f"{pack.fields['packs']} x {pack.name}"
    if again is None:
        note = f"no real battery passes; closest: {told}, {gap:.2f} short, also when sized for it"
        return replace(plain, note=note)
    return replace(again, note=f"sized again for a real battery: {told}")


def refit(fit: Fit, pack: Option, used: tuple[str, ...], limits: RefineLimits) -> Bought | None:
    """The drone refined with `pack` fixed, then given its other parts; None when it does not pass
    what it passed before, or when its wings no longer come off."""
    from aeroforge.refine_cli import refine_finalist
    from aeroforge.refine_search import REPAIRED_STATUSES

    packs = int(str(pack.fields["packs"]))
    wh = packs * part(pack.name)[1].wh
    start = with_parts(fit.req, wh, {"battery": pack})
    row = refine_finalist(fit.genome, fit.brief, start, limits=limits)
    if row["status"] not in REPAIRED_STATUSES:
        return None
    genome = np.array(row["genome"], float)
    req = Requirements.model_validate(row["requirements"])
    req = req.model_copy(update={"carries": fit.req.carries})
    new = Fit(genome, fit.brief, req, pack)
    new.failed, new.free, new.outside = fit.failed, fit.free, fit.outside
    if new.tried({}) is None:
        return None
    done = Bought(genome, *choose_parts(new, used), row=row)
    return done if wings_come_off(done.design, req) or not fit.free else None

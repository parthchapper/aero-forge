"""Masses and aero of a prepared design, under either mass basis (P1, P2)."""

import numpy as np

from aeroforge.mass import BASIS_BASELINE, MassItem, cg_range, own_weight_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Requirements
from aeroforge.prepare import Prepared
from aeroforge.tier2 import tier2
from aeroforge.trim import AeroResult, evaluate


def prepared_aero(
    p: Prepared,
    req: Requirements,
    payload_mass_kg: float,
    tier: int,
    mass_basis: str = BASIS_BASELINE,
) -> tuple[tuple[MassItem, ...], AeroResult]:
    """Masses and aero of a prepared design (tier 1 re-uses its samples). mass_basis "baseline"
    flies it at the derived MTOW (search, derive); "own" at its component mass sum (P1). The
    balance in `prepare` stays on the baseline: the design is the same under both bases."""
    items = flown_items(p.design, req, payload_mass_kg, mass_basis)
    cgs = cg_range(items)
    return items, aero_at(p, req, cgs, tier, own_weight_kg(items, mass_basis))


def aero_at(
    p: Prepared,
    req: Requirements,
    cgs: tuple[np.ndarray, np.ndarray],
    tier: int,
    weight_kg: float | None,
) -> AeroResult:
    """Aero of a prepared design over the CG range at weight_kg (None: the baseline MTOW); tier 1
    re-uses its samples (mass never changes the aerodynamic samples)."""
    if tier == 1:
        return evaluate(p.design, req, cgs, lambda *_: p.samples, 1, weight_kg)
    return tier2(p.design, req, cgs, weight_kg)

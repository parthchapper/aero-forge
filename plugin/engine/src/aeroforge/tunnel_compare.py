"""The tunnel against the engine's tier 1 and tier 2 (P4): one row per quantity, every gap over
tunnel_gap_flag_pct flagged, and a flagged gap carries its reason or says none was found.

A reason is only written from evidence: the tunnel re-run without the body's blended chord (the gap
that closes), or the other engine tier agreeing with the tunnel. A modelling difference that the
numbers cannot show is marked `probable` and says it was not measured."""

from __future__ import annotations

from dataclasses import dataclass

from aeroforge.aero import CRUISE_POINT, Trim
from aeroforge.constants import number
from aeroforge.trim import AeroResult
from aeroforge.tunnel_model import Derived, DesignPoint, GapRow

NO_REASON = "no reason found"
QUANTITIES = (  # (key, unit)
    ("cl_alpha", "1/rad"),
    ("static_margin", "MAC"),
    ("cd_cruise", "-"),
    ("l_over_d_cruise", "-"),
)


@dataclass(frozen=True)
class Numbers:
    """The four compared numbers of one source."""

    cl_alpha: float
    static_margin: float
    cd_cruise: float
    l_over_d_cruise: float

    def of(self, key: str) -> float:
        """Value by row key."""
        return float(getattr(self, key))


@dataclass(frozen=True)
class Context:
    """What the tunnel did that the engine does not: for the reasons."""

    blended: bool
    body_omitted: bool
    deflection_deg: float  # control deflection the engine trims with at cruise (aft CG), tier 2


def tunnel_numbers(dv: Derived, dp: DesignPoint) -> Numbers:
    """The compared numbers of a tunnel run."""
    return Numbers(dv.cl_alpha_per_rad, dv.static_margin, dp.cd, dp.l_over_d)


def cruise_aft(aero: AeroResult) -> Trim:
    """The engine's cruise trim at the aft CG (the CG the tunnel moment reference sits at)."""
    return next(t for t in aero.trims if t.point == CRUISE_POINT and t.cg == "aft")


def engine_numbers(aero: AeroResult) -> Numbers:
    """The compared numbers of an engine tier."""
    t = cruise_aft(aero)
    return Numbers(aero.cl_alpha_per_rad, t.static_margin, t.cd, t.cl / t.cd)


def gap_pct(tunnel: float, engine: float) -> float:
    """Difference as a percentage of the engine's value."""
    return 100.0 * abs(tunnel - engine) / max(abs(engine), 1e-6)


def _closes(t: float, t_alt: float, engine: float) -> float:
    """Share of the gap |t - engine| that moving the tunnel to t_alt closes."""
    gap = abs(t - engine)
    return 0.0 if gap == 0.0 else (gap - abs(t_alt - engine)) / gap


def reason(
    key: str, t: float, t_nb: float | None, engine: float, tier: int, other: float, ctx: Context
) -> str:
    """Why the tunnel and engine tier `tier` differ on `key`; `other` is the other tier's value."""
    if t_nb is not None and _closes(t, t_nb, engine) >= number("tunnel_explain_share"):
        return (
            f"measured: the tunnel blends the body into the wings and tier {tier} models it as "
            f"an AeroBuildup fuselage; without the blended chord the tunnel gives {t_nb:.4g} "
            f"({gap_pct(t_nb, engine):.0f}% from tier {tier})"
        )
    if tier == 1 and gap_pct(t, other) <= number("tunnel_gap_flag_pct"):
        return (
            f"measured: tier 2 (VLM, as the tunnel) agrees with the tunnel within "
            f"{gap_pct(t, other):.0f}%; tier 1 is the AeroBuildup estimate"
        )
    if ctx.body_omitted and key in ("cl_alpha", "static_margin"):
        return (
            "probable, not measured: the tunnel omits a slender smooth body, the engine adds its "
            "AeroBuildup fuselage lift and moment"
        )
    if key in ("cd_cruise", "l_over_d_cruise") and abs(ctx.deflection_deg) >= 0.5:
        return (
            f"probable, not measured: the engine trims with {ctx.deflection_deg:+.1f} deg of "
            "control deflection, the tunnel's controls stay undeflected"
        )
    return NO_REASON


def compare(
    t: Numbers, t_nb: Numbers | None, tier1: Numbers, tier2: Numbers, ctx: Context
) -> tuple[GapRow, ...]:
    """The comparison table: tunnel (with and without the blended body) against tiers 1 and 2."""
    limit = number("tunnel_gap_flag_pct")
    rows = []
    for key, unit in QUANTITIES:
        v, v_nb = t.of(key), None if t_nb is None else t_nb.of(key)
        gaps = (gap_pct(v, tier1.of(key)), gap_pct(v, tier2.of(key)))
        why = [
            reason(key, v, v_nb, e.of(key), n, o.of(key), ctx) if g > limit else None
            for g, e, o, n in zip(gaps, (tier1, tier2), (tier2, tier1), (1, 2), strict=True)
        ]
        rows.append(
            GapRow(
                quantity=key,
                unit=unit,
                tunnel=v,
                tunnel_without_body=v_nb,
                tier1=tier1.of(key),
                tier2=tier2.of(key),
                gap_tier1_pct=gaps[0],
                gap_tier2_pct=gaps[1],
                flagged_tier1=gaps[0] > limit,
                flagged_tier2=gaps[1] > limit,
                reason_tier1=why[0],
                reason_tier2=why[1],
            )
        )
    return tuple(rows)

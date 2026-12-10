"""The tunnel against the engine's tier 1 and tier 2 (P4): one row per quantity, every gap over
tunnel_gap_flag_pct flagged, and a flagged gap carries its reason or says none was found.

A reason is only written from evidence: the tunnel re-run without the body's blended chord, the
engine tier re-run without its fuselage (whichever closes the gap), or the other engine tier
agreeing with the tunnel. A difference the numbers cannot show is marked `probable`."""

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
    key: str,
    t: float,
    t_nb: float | None,
    engine: tuple[float, float | None],
    tier: int,
    other: tuple[float, float | None],
    ctx: Context,
) -> str:
    """Why the tunnel and engine tier `tier` differ on `key`: `engine` is that tier's value and its
    value without the fuselage, `other` the same for the other tier."""
    e, e_nb = engine
    share = number("tunnel_explain_share")
    if t_nb is not None and _closes(t, t_nb, e) >= share:
        return (
            f"measured: the tunnel blends the body into the wings and tier {tier} models it as "
            f"an AeroBuildup fuselage; without the blended chord the tunnel gives {t_nb:.4g} "
            f"({gap_pct(t_nb, e):.0f}% from tier {tier})"
        )
    if e_nb is not None and _closes(e, e_nb, t) >= share:
        return (
            f"measured: tier {tier} adds an AeroBuildup fuselage that the tunnel's thin sheet "
            f"does not model; tier {tier} without it gives {e_nb:.4g} ({gap_pct(t, e_nb):.0f}% "
            "from the tunnel)"
        )
    limit = number("tunnel_gap_flag_pct")
    if tier == 1 and gap_pct(t, other[0]) <= limit:
        return (
            f"measured: tier 2 (VLM, as the tunnel) agrees with the tunnel within "
            f"{gap_pct(t, other[0]):.0f}%; tier 1 is the AeroBuildup estimate"
        )
    if tier == 1 and t_nb is not None and other[1] is not None and gap_pct(t_nb, other[1]) <= limit:
        return (
            f"measured: on the wings alone the tunnel ({t_nb:.4g}) and tier 2 ({other[1]:.4g}) "
            f"agree within {gap_pct(t_nb, other[1]):.0f}%, both being VLM; tier 1 is the "
            "AeroBuildup estimate"
        )
    if key in ("cd_cruise", "l_over_d_cruise") and abs(ctx.deflection_deg) >= 0.5:
        return (
            f"probable, not measured: the engine trims with {ctx.deflection_deg:+.1f} deg of "
            "control deflection, the tunnel's controls stay undeflected"
        )
    return NO_REASON


def compare(
    t: Numbers,
    t_nb: Numbers | None,
    tier1: tuple[Numbers, Numbers | None],
    tier2: tuple[Numbers, Numbers | None],
    ctx: Context,
) -> tuple[GapRow, ...]:
    """The comparison table: the tunnel (with and without the blended body) against tiers 1 and 2
    (each with and without its fuselage; None where the design has no body)."""
    limit = number("tunnel_gap_flag_pct")
    (e1, e1_nb), (e2, e2_nb) = tier1, tier2
    rows = []
    for key, unit in QUANTITIES:
        v, v_nb = t.of(key), None if t_nb is None else t_nb.of(key)
        gaps = (gap_pct(v, e1.of(key)), gap_pct(v, e2.of(key)))

        def nb(n: Numbers | None, k: str = key) -> float | None:
            return None if n is None else n.of(k)

        why = [
            reason(key, v, v_nb, (e.of(key), nb(e_nb)), n, (o.of(key), nb(o_nb)), ctx)
            if g > limit
            else None
            for g, e, e_nb, o, o_nb, n in zip(
                gaps, (e1, e2), (e1_nb, e2_nb), (e2, e1), (e2_nb, e1_nb), (1, 2), strict=True
            )
        ]
        rows.append(
            GapRow(
                quantity=key,
                unit=unit,
                tunnel=v,
                tunnel_without_body=v_nb,
                tier1=e1.of(key),
                tier1_without_body=nb(e1_nb),
                tier2=e2.of(key),
                tier2_without_body=nb(e2_nb),
                gap_tier1_pct=gaps[0],
                gap_tier2_pct=gaps[1],
                flagged_tier1=gaps[0] > limit,
                flagged_tier2=gaps[1] > limit,
                reason_tier1=why[0],
                reason_tier2=why[1],
            )
        )
    return tuple(rows)

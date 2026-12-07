"""Rule-based fit to the mission (U7, SPEC §7): does the design look like it does the job in the
brief? Pure: brief + design in, a 1-5 score and named reasons out. It only ranks and explains;
it never overrides the bomb cap or a check."""

from dataclasses import dataclass

from aeroforge.constants import number
from aeroforge.models import Brief, Design
from aeroforge.style import _body_terms, _geometry, wing_surfaces

TABLE = "mission_fit"
VERDICT_VALUE = {"good": 1.0, "ok": 0.5, "poor": 0.0}


@dataclass(frozen=True)
class Reason:
    """One rule's verdict on the design, in words."""

    verdict: str
    text: str


@dataclass(frozen=True)
class MissionFit:
    """Fit score on the critic's 1-5 scale and the reasons behind it (never empty)."""

    score: float
    reasons: tuple[Reason, ...]

    def top(self, n: int) -> tuple[Reason, ...]:
        """The n reasons that matter most: poor first, then good, then ok."""
        rank = {"poor": 0, "good": 1, "ok": 2}
        return tuple(sorted(self.reasons, key=lambda r: rank[r.verdict])[:n])


def _grade(value: float, good: float, ok: float, higher_is_better: bool = True) -> str:
    """good / ok / poor of value against two thresholds."""
    if not higher_is_better:
        value, good, ok = -value, -good, -ok
    return "good" if value >= good else "ok" if value >= ok else "poor"


def _loiter(b: Brief, ar: float, span_m: float) -> list[Reason]:
    """Long endurance or range: a high-aspect wing that uses the allowed span."""
    if b.endurance_min is not None:
        long, job = (
            b.endurance_min >= number("long_endurance_min", TABLE),
            (f"{b.endurance_min:g} min endurance"),
        )
    else:
        long, job = (
            (b.range_km or 0.0) >= number("long_range_km", TABLE),
            f"{b.range_km:g} km range",
        )
    if not long:
        return []
    ar_v = _grade(ar, number("loiter_ar_good", TABLE), number("loiter_ar_ok", TABLE))
    use = span_m / b.span_max_m
    use_v = _grade(use, number("span_use_good", TABLE), number("span_use_ok", TABLE))
    return [
        Reason(ar_v, f"long mission ({job}) -> high aspect wing: AR {ar:.1f}, {ar_v}"),
        Reason(
            use_v, f"long mission ({job}) -> uses the span allowed: {use:.0%} of span_max, {use_v}"
        ),
    ]


def _fast(b: Brief, ar: float, fineness: float) -> list[Reason]:
    """High cruise speed: a stubby wing and a slender body."""
    if b.cruise_speed_ms < number("fast_cruise_ms", TABLE):
        return []
    ar_v = _grade(ar, number("fast_ar_good", TABLE), number("fast_ar_ok", TABLE), False)
    fine_v = _grade(
        fineness, number("fast_fineness_good", TABLE), number("fast_fineness_ok", TABLE)
    )
    speed = f"fast cruise ({b.cruise_speed_ms:g} m/s)"
    return [
        Reason(ar_v, f"{speed} -> compact wing: AR {ar:.1f}, {ar_v}"),
        Reason(fine_v, f"{speed} -> slender body: fineness {fineness:.1f}, {fine_v}"),
    ]


def _stability(d: Design, sweep_deg: float) -> list[Reason]:
    """One lifting surface and no body tail: needs sweep to read as stable."""
    wings = wing_surfaces(d)
    if len(wings) != 1:
        return []
    ok = abs(sweep_deg) >= number("tailless_sweep_min_deg", TABLE)
    word = "good" if ok else "poor"
    return [
        Reason(
            word, f"one lifting surface -> needs sweep to look stable: {sweep_deg:.0f} deg, {word}"
        )
    ]


def mission_fit(b: Brief, d: Design) -> MissionFit:
    """Score 1-5 and named reasons; a mission no rule applies to scores the scale middle."""
    wings = wing_surfaces(d)
    ar, sweep = wings[0].aspect_ratio, wings[0].sweep_deg
    span_m = _geometry(d, wings)[3]
    reasons = [*_loiter(b, ar, span_m), *_fast(b, ar, _body_terms(d)[0]), *_stability(d, sweep)]
    lo, hi = number("fit_score_min", TABLE), number("fit_score_max", TABLE)
    if not reasons:
        neutral = Reason("ok", "no mission trait asks for a particular shape: neutral")
        return MissionFit((lo + hi) / 2, (neutral,))
    mean = sum(VERDICT_VALUE[r.verdict] for r in reasons) / len(reasons)
    return MissionFit(lo + (hi - lo) * mean, tuple(reasons))


def fit_unit(b: Brief, d: Design) -> float:
    """Mission fit rescaled from the critic's 1-5 to 0-1 (the ranking scale)."""
    lo, hi = number("fit_score_min", TABLE), number("fit_score_max", TABLE)
    return (mission_fit(b, d).score - lo) / (hi - lo)

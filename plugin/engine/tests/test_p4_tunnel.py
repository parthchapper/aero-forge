"""P4: the wind tunnel's pieces: solver, body blend, comparison table, JSON model.

Pure cases run on synthetic numbers; the solver cases fly small asb airplanes; the f00 cases take
the P1 reference pick (seed 7, the plan's gate design) through the real engine once per module."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

import aeroforge.tunnel as tunnel
from aeroforge.airplane import section_airfoil
from aeroforge.brief import load_brief
from aeroforge.checks import evaluate
from aeroforge.constants import number, numbers
from aeroforge.lazy import LazyModule
from aeroforge.mass import BASIS_OWN
from aeroforge.models import Brief, Design, Requirements
from aeroforge.tunnel_body import BLENDED, OMITTED, attach, footprint
from aeroforge.tunnel_compare import (
    NO_REASON,
    Context,
    Numbers,
    compare,
    gap_pct,
    reason,
)
from aeroforge.tunnel_model import TunnelResult
from aeroforge.tunnel_solver import (
    Polar,
    Tunnel,
    TunnelError,
    check_physical,
    derived,
    fit_line,
    run_polar,
    sweep_alphas,
)

asb = LazyModule("aerosandbox")
FIXTURES = Path(__file__).parent / "fixtures"
P1_REF = FIXTURES / "p1_ref"
LIMIT = number("tunnel_gap_flag_pct")


# --- the sweep and the solver on a plain wing ---------------------------------------------------


def _rectangular_wing(aspect_ratio: float = 8.0, chord_m: float = 0.2) -> asb.Airplane:
    half = aspect_ratio * chord_m / 2
    af = section_airfoil(0.0, 0.0, 0.12)
    xsecs = [
        asb.WingXSec(xyz_le=[0.0, y, 0.0], chord=chord_m, twist=0.0, airfoil=af)
        for y in (0.0, half)
    ]
    wing = asb.Wing(name="w", xsecs=xsecs, symmetric=True)
    return asb.Airplane(
        wings=[wing], s_ref=aspect_ratio * chord_m**2, c_ref=chord_m, b_ref=2 * half
    )


def _tunnel(ap: asb.Airplane, ref_x_m: float = 0.05) -> Tunnel:
    return Tunnel(ap, asb.Atmosphere(altitude=0.0), 18.0, np.array([ref_x_m, 0.0, 0.0]))


def test_the_sweep_is_minus_4_to_14_in_steps_of_2() -> None:
    assert numbers("tunnel_alpha_deg") == (-4.0, 14.0, 2.0)
    assert sweep_alphas().tolist() == [-4, -2, 0, 2, 4, 6, 8, 10, 12, 14]


def test_an_ar8_rectangular_wing_has_the_lifting_line_lift_slope() -> None:
    """Plan P4 test: within 10 % of lifting-line theory, a = a0 / (1 + a0 / (pi AR)), a0 = 2 pi."""
    t = _tunnel(_rectangular_wing(8.0))
    line = fit_line(run_polar(t, sweep_alphas()))
    a = np.degrees(line.cl_slope_per_deg)
    a0 = 2 * np.pi
    expected = a0 / (1 + a0 / (np.pi * 8.0))
    assert a == pytest.approx(expected, rel=0.10)


def test_the_neutral_point_of_a_plain_wing_sits_near_its_quarter_chord() -> None:
    t = _tunnel(_rectangular_wing(8.0), ref_x_m=0.0)
    polar = run_polar(t, sweep_alphas())
    line = fit_line(polar)
    dv = derived(polar, line, np.zeros_like(polar.cl), 0.0, 0.2)
    assert dv.neutral_point_x_m == pytest.approx(0.25 * 0.2, abs=0.05 * 0.2)


def test_the_static_margin_falls_one_chord_per_chord_the_reference_moves_aft() -> None:
    """The sign convention: positive margin = neutral point behind the reference point."""
    margins = []
    for ref_x in (0.0, 0.2):
        t = _tunnel(_rectangular_wing(8.0), ref_x_m=ref_x)
        polar = run_polar(t, sweep_alphas())
        margins.append(
            derived(polar, fit_line(polar), np.zeros_like(polar.cl), ref_x, 0.2).static_margin
        )
    assert margins[0] > 0.0 > margins[1]  # ahead of the neutral point is stable, behind it is not
    assert margins[0] - margins[1] == pytest.approx(0.2 / 0.2, abs=0.02)


def test_the_neutral_point_does_not_depend_on_where_moments_are_taken() -> None:
    xs = []
    for ref_x in (0.0, 0.2):
        t = _tunnel(_rectangular_wing(8.0), ref_x_m=ref_x)
        polar = run_polar(t, sweep_alphas())
        xs.append(
            derived(polar, fit_line(polar), np.zeros_like(polar.cl), ref_x, 0.2).neutral_point_x_m
        )
    # the moment transfer uses the normal force, the slope the lift: a hair of drift (balance.py)
    assert xs[0] == pytest.approx(xs[1], abs=0.02 * 0.2)


def test_a_sweep_that_is_not_physical_is_refused_not_reported() -> None:
    t = _tunnel(_rectangular_wing(8.0))
    good = run_polar(t, sweep_alphas())
    check_physical(good, fit_line(good), t)  # a clean sweep passes
    backwards = replace(good, cl=-good.cl)
    with pytest.raises(TunnelError, match="lift slope"):
        check_physical(backwards, fit_line(backwards), t)
    steep = replace(good, cl=good.cl * 1e6)
    with pytest.raises(TunnelError, match="lift slope"):
        check_physical(steep, fit_line(steep), t)
    kinked = replace(good, cl=np.where(good.alpha_deg > 6, good.cl * 0.2, good.cl))
    with pytest.raises(TunnelError, match="straight line"):
        check_physical(kinked, fit_line(kinked), t)


def test_the_polar_arrays_have_one_row_per_alpha() -> None:
    t = _tunnel(_rectangular_wing(8.0))
    p = run_polar(t, sweep_alphas())
    assert isinstance(p, Polar)
    assert len(p.cl) == len(p.cd_induced) == len(p.cm) == 10
    assert np.all(np.diff(p.cl) > 0)  # lift rises with alpha
    assert np.all(p.cd_induced >= -1e-9)


# --- where the body goes ---------------------------------------------------------------------


def test_the_body_ahead_of_the_first_wing_and_behind_the_last_goes_to_those_wings() -> None:
    out = attach((0.0, 1.0), {"front": (0.3, 0.5), "rear": (0.6, 0.8)}, 0.01)
    assert out["front"] == pytest.approx((0.3, 0.0))
    assert out["rear"] == pytest.approx((0.0, 0.2))


def test_the_body_between_two_wings_is_left_out() -> None:
    """Sharing it put one wing's trailing edge on the next one's leading edge (singular VLM)."""
    out = attach((0.0, 1.0), {"front": (0.3, 0.4), "rear": (0.6, 0.8)}, 0.01)
    assert out["front"][1] == 0.0
    assert out["rear"][0] == 0.0


def test_a_single_wing_is_lengthened_at_both_ends() -> None:
    assert attach((0.0, 1.0), {"w": (0.3, 0.6)}, 0.01)["w"] == pytest.approx((0.3, 0.4))


def test_a_wing_clear_of_the_outline_gets_nothing_and_short_ranges_are_dropped() -> None:
    assert attach((0.0, 0.2), {"far": (0.5, 0.9)}, 0.01) == {}
    assert attach((0.0, 1.0), {"w": (0.005, 0.995)}, 0.01)["w"] == (0.0, 0.0)


# --- the comparison table ---------------------------------------------------------------------


def _n(v: float) -> Numbers:
    return Numbers(v, v, v, v)


def _tier(v: float, without: float | None = None) -> tuple[Numbers, Numbers | None]:
    return _n(v), None if without is None else _n(without)


CTX = Context(deflection_deg=0.0)


def test_gap_is_a_percentage_of_the_engine_value() -> None:
    assert gap_pct(1.2, 1.0) == pytest.approx(20.0)
    assert gap_pct(0.8, 1.0) == pytest.approx(20.0)
    assert np.isfinite(gap_pct(1.0, 0.0))  # an engine value of exactly zero cannot make inf


def test_only_gaps_over_the_flag_limit_are_flagged_and_each_flagged_gap_has_a_reason() -> None:
    rows = compare(_n(1.0), None, _tier(1.0 + LIMIT / 100 - 0.001), _tier(2.0), CTX)
    for r in rows:
        assert not r.flagged_tier1 and r.reason_tier1 is None
        assert r.flagged_tier2 and r.reason_tier2
    assert [r.quantity for r in rows] == [
        "cl_alpha",
        "static_margin",
        "cd_cruise",
        "l_over_d_cruise",
    ]


def test_a_gap_nothing_explains_says_no_reason_found() -> None:
    rows = compare(_n(1.0), None, _tier(3.0), _tier(3.0), CTX)
    assert {r.reason_tier1 for r in rows} == {NO_REASON}
    assert {r.reason_tier2 for r in rows} == {NO_REASON}


def test_the_body_is_named_as_the_reason_only_when_removing_it_closes_the_gap() -> None:
    why = reason("cl_alpha", 4.0, 3.0, (3.0, None), 2, (3.0, None), CTX)  # without the body: 3.0
    assert why.startswith("measured") and "blends the body" in why
    unrelated = reason("cl_alpha", 4.0, 3.9, (3.0, None), 2, (9.0, None), CTX)  # closes 10 %
    assert unrelated == NO_REASON


def test_the_engine_fuselage_is_named_when_removing_it_closes_the_gap() -> None:
    why = reason(
        "static_margin", 0.15, None, (0.10, 0.14), 2, (0.9, None), CTX
    )  # 0.14 is near 0.15
    assert why.startswith("measured") and "AeroBuildup fuselage" in why and "0.14" in why
    assert reason("static_margin", 0.15, None, (0.10, 0.11), 2, (0.9, None), CTX) == NO_REASON


def test_tier_1_is_blamed_only_when_tier_2_agrees_with_the_tunnel() -> None:
    assert "tier 2" in reason("cl_alpha", 4.0, None, (2.0, None), 1, (4.1, None), CTX)
    assert reason("cl_alpha", 4.0, None, (2.0, None), 1, (9.0, None), CTX) == NO_REASON


def test_tier_1_is_also_blamed_when_tunnel_and_tier_2_agree_on_the_wings_alone() -> None:
    """Tier 2 with its fuselage is 33 % off the tunnel, but wings only both are VLM and agree."""
    why = reason("static_margin", 0.15, 0.143, (0.05, None), 1, (0.11, 0.138), CTX)
    assert why.startswith("measured: on the wings alone")
    assert reason("static_margin", 0.15, 0.143, (0.05, None), 1, (0.11, 0.30), CTX) == NO_REASON


def test_a_difference_the_numbers_cannot_show_is_marked_probable() -> None:
    trimmed = Context(deflection_deg=-3.0)
    assert reason("cd_cruise", 0.1, None, (0.2, None), 2, (0.9, None), trimmed).startswith(
        "probable"
    )
    assert (
        reason("cl_alpha", 0.1, None, (0.2, None), 2, (0.9, None), trimmed) == NO_REASON
    )  # not drag


# --- the real design: f00 of the P1 reference ---------------------------------------------------


@pytest.fixture(scope="module")
def brief() -> Brief:
    return load_brief(FIXTURES / "missions" / "p1_coastline.yaml")


@pytest.fixture(scope="module")
def req() -> Requirements:
    return Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def f00(brief: Brief, req: Requirements) -> Design:
    rows = {
        f["id"]: f for f in json.loads((P1_REF / "finalists.json").read_text("utf-8"))["finalists"]
    }
    genome = np.array(rows["f00"]["genome"], float)
    return evaluate(genome, brief, req, 2, BASIS_OWN, size_spars=True)[0]


@pytest.fixture(scope="module")
def result(f00: Design, req: Requirements, brief: Brief) -> TunnelResult:
    return tunnel.analyse(f00, req, brief.payload_mass_kg, "p1_ref", "f00")


def test_f00_has_a_flat_panel_body_blended_into_its_wings(result: TunnelResult) -> None:
    (body,) = result.bodies
    assert body.treatment == BLENDED
    assert "flat-panel" in body.why
    assert body.added_area_m2 > 0.0


def test_a_fin_covers_nothing_on_the_wing_plane_and_a_wing_covers_its_chord(f00: Design) -> None:
    fin = next(s for s in f00.surfaces if not s.mirrored)
    wing = f00.surfaces[0]
    assert footprint(fin, 0.0) is None
    lo, hi = footprint(wing, 0.0)  # type: ignore[misc]
    assert hi - lo == pytest.approx(wing.sections[0].chord_m)
    assert footprint(wing, 10.0) is None  # beyond the tip


def test_the_sweep_table_adds_the_labelled_parasite_to_the_vlm_induced_drag(
    result: TunnelResult,
) -> None:
    assert [r.alpha_deg for r in result.sweep] == sweep_alphas().tolist()
    for r in result.sweep:
        assert r.cd == pytest.approx(r.cd_induced + r.cd_parasite)
        assert r.cd_parasite > 0.0
        assert r.l_over_d == pytest.approx(r.cl / r.cd)
    assert "parasite" in " ".join(result.limitations)


def test_the_design_point_flies_the_cruise_lift_the_weight_needs(result: TunnelResult) -> None:
    f, p = result.flow, result.design_point
    assert p.cl == pytest.approx(f.weight_n / (f.dynamic_pressure_pa * f.s_ref_m2), rel=2e-3)
    assert p.alpha_in_sweep


def test_the_panel_forces_add_up_to_the_weight(result: TunnelResult) -> None:
    pn, f = result.panels, result.flow
    lift = sum(a * c for a, c in zip(pn.area_m2, pn.delta_cp, strict=True)) * f.dynamic_pressure_pa
    assert lift == pytest.approx(f.weight_n, rel=0.03)
    assert sum(s.count for s in pn.surfaces) == len(pn.delta_cp) == len(pn.corners_m)
    assert max(pn.delta_cp) > 0.0


def test_the_velocity_field_is_finite_and_has_no_spikes(result: TunnelResult) -> None:
    fld = result.field
    v = np.array(fld.velocity_ms)
    assert v.shape == (len(fld.x_m), len(fld.y_m), len(fld.z_m), 3)
    assert np.all(np.isfinite(v))
    speed = np.linalg.norm(v, axis=-1) / result.flow.speed_ms
    assert speed.min() > 0.7 and speed.max() < 1.3
    assert fld.core_radius_m == pytest.approx(
        number("tunnel_core_chord_frac") * result.flow.c_ref_m
    )


def test_the_limitations_say_what_the_tunnel_does_not_model(result: TunnelResult) -> None:
    text = " ".join(result.limitations)
    for phrase in ("body thickness", "no stall", "untrimmed", "delta_cp", "vortex core"):
        assert phrase in text
    assert any(line.startswith("body0:") for line in result.limitations)


def test_the_lift_slope_does_not_hinge_on_the_number_of_blend_stations(
    f00: Design, req: Requirements, brief: Brief, monkeypatch: pytest.MonkeyPatch
) -> None:
    import aeroforge.tunnel_body as tb

    real = tb.number
    slopes = []
    for n in (3, 5, 9):
        monkeypatch.setattr(
            tb,
            "number",
            lambda k, table="constants", n=n: n if k == "tunnel_blend_stations" else real(k, table),
        )
        out = tunnel.analyse(f00, req, brief.payload_mass_kg, "p1_ref", "f00")
        slopes.append(out.derived.cl_alpha_per_rad)
    assert max(slopes) / min(slopes) < 1.05


def test_a_blend_the_vlm_cannot_solve_is_dropped_and_the_file_says_so(
    f00: Design, req: Requirements, brief: Brief, monkeypatch: pytest.MonkeyPatch
) -> None:
    real, calls = tunnel.check_physical, []

    def refuse_the_first(*args: object) -> None:
        calls.append(1)
        if len(calls) == 1:
            raise TunnelError("test: singular")
        real(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(tunnel, "check_physical", refuse_the_first)
    out = tunnel.analyse(f00, req, brief.payload_mass_kg, "p1_ref", "f00")
    (body,) = out.bodies
    assert body.treatment == OMITTED
    assert "dropped" in body.why and "singular" in body.why
    assert any("dropped" in line for line in out.limitations)
    assert all(r.tunnel_without_body is None for r in out.comparison)


def test_a_bare_wing_that_is_not_physical_fails_loudly(
    f00: Design, req: Requirements, brief: Brief, monkeypatch: pytest.MonkeyPatch
) -> None:
    def always(*_: object) -> None:
        raise TunnelError("test: never physical")

    monkeypatch.setattr(tunnel, "check_physical", always)
    with pytest.raises(TunnelError, match="never physical"):
        tunnel.analyse(f00, req, brief.payload_mass_kg, "p1_ref", "f00")


def test_the_tunnel_with_and_without_the_body_is_in_every_row(result: TunnelResult) -> None:
    assert all(r.tunnel_without_body is not None for r in result.comparison)
    assert all(r.tier1_without_body is not None for r in result.comparison)
    assert all(r.tier2_without_body is not None for r in result.comparison)
    for r in result.comparison:
        assert r.flagged_tier1 == (r.gap_tier1_pct > LIMIT)
        assert (r.reason_tier1 is not None) == r.flagged_tier1
        assert (r.reason_tier2 is not None) == r.flagged_tier2


# --- the JSON model ---------------------------------------------------------------------------


def test_the_result_round_trips_through_json_and_the_schema_rejects_strangers(
    result: TunnelResult,
) -> None:
    text = json.dumps(result.model_dump(mode="json"))
    assert TunnelResult.model_validate_json(text) == result
    data = json.loads(text)
    with pytest.raises(ValidationError):
        TunnelResult.model_validate({**data, "extra": 1})
    del data["limitations"]
    with pytest.raises(ValidationError):
        TunnelResult.model_validate(data)

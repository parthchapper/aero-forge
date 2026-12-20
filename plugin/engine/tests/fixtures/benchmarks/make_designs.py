"""Write <name>/design.yaml from the geometry tables below (metres, x from the wing root LE).

Run from plugin/engine: python tests/fixtures/benchmarks/make_designs.py
Which of these numbers are published and which are assumed is listed in each spec.yaml.
"""

from dataclasses import dataclass
from math import radians, tan
from pathlib import Path

import yaml

from aeroforge.models import (
    Body,
    Box,
    ControlSurface,
    Design,
    Family,
    Propulsor,
    Section,
    Spar,
    Surface,
)

HERE = Path(__file__).parent


@dataclass(frozen=True)
class Plane:
    """One lifting surface: full span (a fin: height), chords, LE position and section."""

    name: str
    span: float
    root_chord: float
    tip_chord: float
    le_x: float
    z: float = 0.0
    tip_dx: float | None = None  # LE offset of the tip; None: unswept quarter-chord line
    dihedral: float = 0.0
    incidence: float = 0.0
    washout: float = 0.0
    camber: float = 0.0
    camber_loc: float = 0.4
    tc: float = 0.10
    control: tuple[float, float, float] | None = None  # chord frac, span start, span end
    fin: bool = False
    spar: tuple[float, float] = (0.008, 0.006)


@dataclass(frozen=True)
class Aircraft:
    """Surfaces (wing first), body (nose x, length, half width, half height) and prop."""

    name: str
    surfaces: tuple[Plane, ...]
    body: tuple[float, float, float, float]
    prop_x: float
    prop_d: float
    pusher: bool
    layout: str


def _dx(p: Plane) -> float:
    return 0.25 * (p.root_chord - p.tip_chord) if p.tip_dx is None else p.tip_dx


def _surface(p: Plane) -> Surface:
    mirrored = not p.fin
    half = p.span if p.fin else p.span / 2
    cant = 90.0 if p.fin else p.dihedral
    rise = half if p.fin else half * tan(radians(p.dihedral))
    tip_y = 0.0 if p.fin else half
    sections = (
        Section(le_m=(p.le_x, 0.0, p.z), chord_m=p.root_chord, cant_deg=cant),
        Section(
            le_m=(p.le_x + _dx(p), tip_y, p.z + rise),
            chord_m=p.tip_chord,
            cant_deg=cant,
            twist_deg=-p.washout,
        ),
    )
    one = half * (p.root_chord + p.tip_chord) / 2
    n = 2 if mirrored else 1
    control = None
    if p.control is not None:
        chord_frac, start, end = p.control
        control = ControlSurface(chord_frac=chord_frac, span_start_frac=start, span_end_frac=end)
    return Surface(
        name=p.name,
        host="centre",
        mirrored=mirrored,
        camber_frac=p.camber,
        camber_loc_frac=p.camber_loc,
        tc=p.tc,
        sweep_deg=0.0,
        cant_deg=cant,
        taper=p.tip_chord / p.root_chord,
        aspect_ratio=(n * half) ** 2 / (n * one),
        tip_style="square",
        joined_to=None,
        sections=sections,
        n_structural=2,
        area_m2=n * one,
        projected_area_m2=0.0 if p.fin else n * one,
        control=control,
        spar=Spar(od_m=p.spar[0], id_m=p.spar[1], chord_frac=0.30),
        incidence_deg=p.incidence,
    )


def _family(a: Aircraft) -> Family:
    wing = a.surfaces[0]
    return Family(
        sweep_deg=0.0,
        taper=wing.tip_chord / wing.root_chord,
        dihedral_deg=wing.dihedral,
        tip_style="square",
        camber_frac=wing.camber,
        camber_loc_frac=wing.camber_loc,
        tc=wing.tc,
        body_fineness=a.body[1] / (2 * max(a.body[2], a.body[3])),
        body_section_exp=2.5,
        body_nose_frac=0.25,
        body_tail_frac=0.45,
        body_width_ratio=a.body[2] / a.body[3],
        body_tail_upsweep_deg=0.0,
        box_layout="inline",
        layout=a.layout,
    )


def _design(a: Aircraft) -> Design:
    nose_x, length, half_w, half_h = a.body
    surfaces = tuple(_surface(p) for p in a.surfaces)
    body = Body(
        name="body0",
        mirrored=False,
        nose_m=(nose_x, 0.0, 0.0),
        length_m=length,
        half_width_m=half_w,
        half_height_m=half_h,
        section_exp=2.5,
        nose_frac=0.25,
        tail_frac=0.45,
        tail_radius_frac=0.2,
    )
    hub = (a.prop_x, 0.0, 0.0)
    prop = Propulsor(
        name="prop0",
        host="body0",
        mirrored=False,
        hub_m=hub,
        attach_m=hub,
        diameter_m=a.prop_d,
        pusher=a.pusher,
    )
    boxes = tuple(
        Box(
            name=n, host="body0", centre_m=(nose_x + f * length, 0.0, 0.0), size_m=(0.1, 0.05, 0.03)
        )
        for n, f in (("battery", 0.2), ("avionics", 0.4), ("payload", 0.35))
    )
    return Design(
        family=_family(a),
        lifting_area_m2=sum(s.projected_area_m2 for s in surfaces),
        surfaces=surfaces,
        bodies=(body,),
        propulsors=(prop,),
        boxes=boxes,
        notes=("benchmark geometry, not a decoded genome",),
    )


def _tail(span: float, chord: float, le_x: float, incidence: float = 0.0) -> Plane:
    return Plane(
        "htail", span, chord, 0.8 * chord, le_x, incidence=incidence,
        tc=0.08, control=(0.35, 0.05, 0.95), spar=(0.006, 0.004),
    )  # fmt: skip


def _fin(height: float, chord: float, le_x: float) -> Plane:
    return Plane(
        "fin", height, chord, 0.6 * chord, le_x, z=0.02, tip_dx=0.35 * chord,
        tc=0.08, control=(0.35, 0.05, 0.95), fin=True, spar=(0.006, 0.004),
    )  # fmt: skip


AILERON = (0.25, 0.45, 0.95)

AIRCRAFT = (
    Aircraft(
        "skywalker_x8",
        (
            Plane(
                "wing",
                2.10,
                0.5176,
                0.197,
                0.0,
                tip_dx=0.5438,
                washout=2.0,
                tc=0.11,
                control=(0.22, 0.30, 0.95),
                spar=(0.012, 0.010),
            ),
        ),
        (-0.14, 0.79, 0.10, 0.07),
        0.66,
        0.356,
        True,
        "flying_wing",
    ),
    Aircraft(
        "bix3",
        (
            Plane(
                "wing",
                1.54,
                0.2177,
                0.1524,
                0.0,
                z=0.05,
                dihedral=6.0,
                incidence=0.5,
                camber=0.035,
                tc=0.117,
                control=AILERON,
            ),
            _tail(0.50, 0.13, 0.62, incidence=-3.0),
            _fin(0.18, 0.15, 0.60),
        ),
        (-0.26, 0.96, 0.065, 0.075),
        0.24,
        0.152,
        True,
        "conventional",
    ),
    Aircraft(
        "ultra_stick_25e",
        (
            Plane(
                "wing",
                1.27,
                0.258,
                0.230,
                0.0,
                z=0.06,
                dihedral=1.0,
                camber=0.02,
                tc=0.12,
                control=AILERON,
                spar=(0.010, 0.008),
            ),
            _tail(0.52, 0.15, 0.66),
            _fin(0.19, 0.17, 0.64),
        ),
        (-0.24, 1.05, 0.055, 0.07),
        -0.25,
        0.305,
        False,
        "conventional",
    ),
    Aircraft(
        "radian",
        (
            Plane(
                "wing",
                2.0,
                0.245,
                0.147,
                0.0,
                z=0.05,
                dihedral=7.0,
                incidence=1.0,
                camber=0.03,
                tc=0.09,
            ),
            _tail(0.50, 0.11, 0.70),
            _fin(0.22, 0.14, 0.68),
        ),
        (-0.27, 1.137, 0.045, 0.06),
        -0.28,
        0.248,
        False,
        "conventional",
    ),
    Aircraft(
        "apprentice_15e",
        (
            Plane(
                "wing",
                1.50,
                0.235,
                0.208,
                0.0,
                z=0.07,
                dihedral=4.0,
                incidence=2.0,
                camber=0.035,
                tc=0.12,
                control=AILERON,
                spar=(0.010, 0.008),
            ),
            _tail(0.55, 0.15, 0.65),
            _fin(0.20, 0.17, 0.63),
        ),
        (-0.22, 1.08, 0.055, 0.075),
        -0.23,
        0.279,
        False,
        "conventional",
    ),
)


def main() -> None:
    """Write every design.yaml."""
    for a in AIRCRAFT:
        folder = HERE / a.name
        folder.mkdir(exist_ok=True)
        text = yaml.safe_dump(_design(a).model_dump(mode="json"), sort_keys=False)
        (folder / "design.yaml").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()

"""The body in the wind tunnel (P4): the VLM models thin lifting surfaces only.

A flat-panel body, or a smooth body wider than it is tall (a lifting body), is blended into the
lifting surfaces: where its top-view outline reaches ahead of, behind or between wings, those wings
get a longer, flat (uncambered) chord there, so the planform is one sheet. A separate plate beside
a wing was tried first and rejected: its trailing vortices ran past the wing's collocation points
and the answers changed by a factor of three with the number of plate stations. A slender smooth
body is omitted. The treatment of every body is reported (and ends up in the JSON's limitations);
body thickness is never modelled."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from aeroforge.airplane import fuselages, section_airfoil, wing
from aeroforge.constants import number
from aeroforge.lazy import LazyModule
from aeroforge.models import Design, Surface
from aeroforge.style import wing_surfaces

asb = LazyModule("aerosandbox")  # imported on first use (about 3 s)

BLENDED, OMITTED = "blended_into_wings", "omitted"
SAMPLES = 201  # x samples of a body outline (the width law is a smooth curve)
Interval = tuple[float, float]
Extension = tuple[float, float]  # chord added ahead of and behind a wing section [m]


@dataclass(frozen=True)
class BodyTreatment:
    """How one body instance enters the tunnel."""

    name: str
    treatment: str
    why: str
    added_area_m2: float = 0.0


@dataclass(frozen=True)
class Outline:
    """Top-view outline of a body: x stations, half widths, centre y [m]."""

    x_m: np.ndarray
    half_m: np.ndarray
    y_m: float

    def span_at(self, lateral_m: float) -> Interval | None:
        """x range where the body reaches at least lateral_m to either side of its centre line."""
        xs = np.linspace(self.x_m[0], self.x_m[-1], SAMPLES)
        inside = np.flatnonzero(np.interp(xs, self.x_m, self.half_m) >= lateral_m)
        return None if inside.size == 0 else (float(xs[inside[0]]), float(xs[inside[-1]]))


def outline_of(f: asb.Fuselage) -> Outline:
    """Outline of one asb fuselage."""
    x = np.array([s.xyz_c[0] for s in f.xsecs], float)
    return Outline(x, np.array([s.width for s in f.xsecs], float) / 2, float(f.xsecs[0].xyz_c[1]))


def is_lifting_body(f: asb.Fuselage, faceted: bool) -> tuple[bool, str]:
    """(blend it?, why): flat-panel bodies and bodies wider than tall are lifting bodies."""
    ratio = max(s.width for s in f.xsecs) / max(max(s.height for s in f.xsecs), 1e-9)
    if faceted:
        return True, "flat-panel body: blended into the wings as a flat sheet"
    if ratio >= number("tunnel_flat_body_ratio"):
        return (
            True,
            f"smooth body {ratio:.1f}x wider than tall: blended into the wings as a flat sheet",
        )
    return False, f"slender smooth body (width/height {ratio:.1f}): omitted from the VLM"


def footprint(s: Surface, y_m: float) -> Interval | None:
    """x range [m] a horizontal lifting surface covers at lateral position y_m (None: not there;
    a surface with no spread in y, a fin, covers nothing on the sheet's plane)."""

    def side(c: object) -> float:
        return abs(c.le_m[1]) if s.mirrored else c.le_m[1]  # type: ignore[attr-defined]

    secs = sorted(s.sections, key=side)
    y = np.array([side(c) for c in secs])
    at = abs(y_m) if s.mirrored else y_m
    if y[-1] - y[0] <= 1e-6 or not y[0] <= at <= y[-1]:
        return None
    le = float(np.interp(at, y, [c.le_m[0] for c in secs]))
    return le, le + float(np.interp(at, y, [c.chord_m for c in secs]))


def attach(span: Interval, covered: dict[str, Interval], min_len_m: float) -> dict[str, Extension]:
    """Chord to add to each wing at one lateral position so the first and last wing reach the body
    outline: the body ahead of the first wing lengthens that wing's leading edge, the body behind
    the last wing its trailing edge. Wings outside the outline get nothing. The body between two
    wings is left out: sharing it would put one wing's trailing edge on the next one's leading
    edge, and the VLM is near singular there (the answers were negative lift slopes). Ranges
    shorter than min_len_m are dropped."""
    wings = sorted(
        ((n, lo, hi) for n, (lo, hi) in covered.items() if hi > span[0] and lo < span[1]),
        key=lambda w: w[1],
    )
    out = {n: (0.0, 0.0) for n, _, _ in wings}
    if wings:
        first, last = wings[0], wings[-1]
        fore = first[1] - span[0]
        aft = span[1] - last[2]
        out[first[0]] = (fore if fore >= min_len_m else 0.0, out[first[0]][1])
        out[last[0]] = (out[last[0]][0], aft if aft >= min_len_m else 0.0)
    return out


def _lateral_stations(o: Outline) -> np.ndarray:
    """y [m] of the stations a blended body adds to the wings: tunnel_blend_stations across the
    body up to tunnel_blend_tip_frac of its half width."""
    reach = number("tunnel_blend_tip_frac") * float(o.half_m.max())
    return o.y_m + np.linspace(-reach, reach, int(number("tunnel_blend_stations")))


def _closing(o: Outline) -> tuple[float, float]:
    """y [m] of the body's two edges, where the added chord is back to zero."""
    return o.y_m - float(o.half_m.max()), o.y_m + float(o.half_m.max())


def _blend(w: asb.Wing, s: Surface, ext: dict[float, Extension]) -> asb.Wing:
    """w with its chord lengthened by ext (lateral y -> fore, aft; linear between its stations, none
    outside them) and flat where lengthened. The wing's own stations stay; the ext stations inside
    its span are added, taking the interpolated section."""
    ys = np.array([x.xyz_le[1] for x in w.xsecs], float)
    if not np.all(np.diff(ys) > 0):
        return w  # a wing that doubles back in y is left alone
    flat = section_airfoil(0.0, 0.0, s.tc)
    keys = np.array(sorted(ext))
    fores = np.array([ext[k][0] for k in keys])
    afts = np.array([ext[k][1] for k in keys])
    inside = [y for y in keys if ys[0] < y < ys[-1] and np.abs(ys - y).min() > 1e-9]
    xsecs = []
    for y in sorted({*map(float, ys), *map(float, inside)}):
        le = [float(np.interp(y, ys, [x.xyz_le[k] for x in w.xsecs])) for k in range(3)]
        chord = float(np.interp(y, ys, [x.chord for x in w.xsecs]))
        twist = float(np.interp(y, ys, [x.twist for x in w.xsecs]))
        fore = float(np.interp(y, keys, fores, left=0.0, right=0.0))
        aft = float(np.interp(y, keys, afts, left=0.0, right=0.0))
        own = w.xsecs[int(np.searchsorted(ys, y, side="right")) - 1].airfoil
        xsecs.append(
            asb.WingXSec(
                xyz_le=[le[0] - fore, le[1], le[2]],
                chord=chord + fore + aft,
                twist=twist,
                airfoil=flat if fore + aft > 0 else own,
            )
        )
    return asb.Wing(name=w.name, xsecs=xsecs, symmetric=w.symmetric)


def blend_body(d: Design, f: asb.Fuselage, wings: dict[str, asb.Wing]) -> dict[str, asb.Wing]:
    """The wings (by surface name) with one lifting body blended in; unchanged ones stay."""
    o = outline_of(f)
    lifting = {s.name: s for s in wing_surfaces(d)}
    min_len = number("tunnel_blend_min_piece_frac") * float(o.x_m[-1] - o.x_m[0])
    per_wing: dict[str, dict[float, Extension]] = {n: {} for n in lifting}
    for y in map(float, _lateral_stations(o)):
        span = o.span_at(abs(y - o.y_m))
        covered = {n: fp for n, s in lifting.items() if (fp := footprint(s, y)) is not None}
        for name, e in (attach(span, covered, min_len) if span else {}).items():
            per_wing[name][y] = e
    for e in per_wing.values():
        if any(sum(v) > 0 for v in e.values()):
            e.update({edge: (0.0, 0.0) for edge in _closing(o)})
    return {
        n: (_blend(wings[n], lifting[n], e) if any(sum(v) > 0 for v in e.values()) else wings[n])
        for n, e in per_wing.items()
    } | {n: w for n, w in wings.items() if n not in lifting}


def blended_wings(d: Design) -> tuple[list[asb.Wing], tuple[BodyTreatment, ...]]:
    """The VLM wings of d, in surface order, with every lifting body blended in, and each body
    instance's treatment."""
    wings = {s.name: wing(s, 0.0, vlm=True) for s in d.surfaces}
    faceted = [b.facets is not None for b in d.bodies for _ in range(2 if b.mirrored else 1)]
    treatments = []
    for f, is_faceted in zip(fuselages(d), faceted, strict=True):
        lifting, why = is_lifting_body(f, is_faceted)
        merged = blend_body(d, f, wings) if lifting else wings
        added = sum(float(merged[n].area() - wings[n].area()) for n in wings)
        if lifting and added <= 1e-9:
            why += "; no wing reaches its outline, nothing was added"
        blended = lifting and added > 1e-9
        treatments.append(
            BodyTreatment(f.name, BLENDED if blended else OMITTED, why, max(added, 0.0))
        )
        wings = merged
    return [wings[s.name] for s in d.surfaces], tuple(treatments)


def with_wings(ap: asb.Airplane, wings: list[asb.Wing]) -> asb.Airplane:
    """ap with its wings replaced (references and fuselages unchanged)."""
    return asb.Airplane(
        name=ap.name,
        wings=wings,
        fuselages=ap.fuselages,
        xyz_ref=ap.xyz_ref,
        s_ref=ap.s_ref,
        c_ref=ap.c_ref,
        b_ref=ap.b_ref,
    )

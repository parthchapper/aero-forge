"""Points inside a wing: its section outline, the frame of a section, and the path of its spar."""

import numpy as np

from aeroforge.airfoil import wing_outline
from aeroforge.constants import number
from aeroforge.models import Section, Surface
from aeroforge.shapes import X_HAT, section_incidence_deg, section_normal


def outline(s: Surface) -> np.ndarray:
    """Unit-chord outline of the surface's airfoil (same for every section)."""
    return wing_outline(
        s.camber_frac,
        s.camber_loc_frac,
        s.tc,
        int(number("airfoil_points_per_side")),
        s.airfoil_facets,
    )


def mid_half(xy: np.ndarray, xc: float) -> tuple[float, float]:
    """(camber-line y, half thickness) / chord at chord station xc."""
    split = len(xy) // 2
    upper, lower = xy[: split + 1][::-1], xy[split:]
    yu = float(np.interp(xc, upper[:, 0], upper[:, 1]))
    yl = float(np.interp(xc, lower[:, 0], lower[:, 1]))
    return (yu + yl) / 2, (yu - yl) / 2


def section_frame(s: Surface, sec: Section) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(leading edge, chord direction, thickness direction) of a section, incidence included."""
    normal = section_normal(sec.cant_deg)
    i = np.radians(section_incidence_deg(s, sec))
    return (
        np.asarray(sec.le_m),
        np.cos(i) * X_HAT - np.sin(i) * normal,
        np.sin(i) * X_HAT + np.cos(i) * normal,
    )


def section_point(s: Surface, sec: Section, xc: float, yc: float) -> np.ndarray:
    """Point at unit-chord (xc, yc) of a section [m] (the loft's own parametrisation)."""
    le, cd, td = section_frame(s, sec)
    return le + sec.chord_m * (xc * cd + yc * td)


def spar_path_m(s: Surface) -> list[np.ndarray]:
    """The middle of the spar tube at each structural section [m], incidence, twist and camber
    included; the last one is where the spar ends at the wingtip."""
    xs = s.spar.chord_frac
    ym = mid_half(outline(s), xs)[0]
    return [section_point(s, sec, xs, ym) for sec in s.sections[: s.n_structural]]

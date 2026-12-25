"""The flap that trims a drone: on the lifting surface with the longest pitch arm."""

from aeroforge.airplane import quarter_mac_x_m
from aeroforge.constants import number, numbers
from aeroforge.models import ControlSurface, Design, Surface
from aeroforge.style import wing_surfaces


def with_pitch_control(d: Design, aft_x_m: float, incidence_deg: float) -> Design:
    """d with a control (chord >= pitch_control_chord_frac, full structural span) and the given
    incidence on the lifting surface with the longest pitch arm to aft_x_m."""
    lifting = wing_surfaces(d)
    if not lifting:
        return d
    best = max(lifting, key=lambda s: (abs(quarter_mac_x_m(s) - aft_x_m), s.projected_area_m2))
    lo, hi = numbers("pitch_control_span_frac")
    gene = best.control.chord_frac if best.control is not None else 0.0
    frac = max(number("pitch_control_chord_frac"), gene)
    control = ControlSurface(chord_frac=frac, span_start_frac=lo, span_end_frac=hi)
    update = {"control": control, "incidence_deg": incidence_deg}
    fixed: tuple[Surface, ...] = tuple(
        s.model_copy(update=update) if s.name == best.name else s for s in d.surfaces
    )
    return d.model_copy(update={"surfaces": fixed})

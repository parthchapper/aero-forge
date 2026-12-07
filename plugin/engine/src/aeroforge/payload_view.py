"""payload_view (U6, SPEC §4): the payload box rests against a body face so a camera can look out
that way. `place_payload` moves it there; `payload_gap_m` measures what is left. Pure."""

from aeroforge.constants import number
from aeroforge.layout import box_lattice
from aeroforge.models import Body, Box, Design
from aeroforge.shapes import inside_body

PAYLOAD = "payload"
# view -> (axis index of x / y / z, direction of the face along it); z is up, x runs aft
FACES = {"forward": (0, -1.0), "down": (2, -1.0), "side": (1, 1.0)}
PACK_AXIS = {"inline": 0, "side_by_side": 1, "stacked": 2}


def _host_body(d: Design, box: Box) -> Body | None:
    return next((b for b in d.bodies if b.name == box.host), None)


def _moved(box: Box, axis: int, by_m: float) -> Box:
    c = list(box.centre_m)
    c[axis] += by_m
    return box.model_copy(update={"centre_m": (c[0], c[1], c[2])})


def _fits(body: Body, box: Box) -> bool:
    pts = box_lattice(box, int(number("box_lattice_points")))
    return bool(inside_body(body, pts).all())


def _slack(body: Body, box: Box, axis: int, sign: float) -> float:
    """Farthest the box can move toward its face along `axis` and stay inside the body [m]
    (0 when it is already against the face)."""
    lo, hi = 0.0, body.length_m
    if not _fits(body, box):
        return 0.0
    for _ in range(int(number("payload_touch_steps"))):
        mid = (lo + hi) / 2
        if _fits(body, _moved(box, axis, sign * mid)):
            lo = mid
        else:
            hi = mid
    return lo


def _payload(d: Design) -> Box | None:
    return next((b for b in d.boxes if b.name == PAYLOAD), None)


def payload_gap_m(d: Design, view: str) -> float | None:
    """Gap between the payload box and the body face of `view` [m]; None when the payload does
    not ride in a body (it is in the wing: there is no body face to rest against)."""
    box = _payload(d)
    body = _host_body(d, box) if box is not None else None
    if box is None or body is None:
        return None
    axis, sign = FACES[view]
    return _slack(body, box, axis, sign)


def _repacked(d: Design, axis: int, sign: float) -> tuple[Box, ...]:
    """Boxes packed along `axis` again with the payload at the end on the face side, the gaps and
    the total length as before (the envelope does not change)."""
    gap = number("box_gap_m")
    ordered = sorted((b for b in d.boxes), key=lambda b: b.centre_m[axis])
    pay = [b for b in ordered if b.name == PAYLOAD]
    rest = [b for b in ordered if b.name != PAYLOAD]
    ordered = [*pay, *rest] if sign < 0 else [*rest, *pay]
    at = min(b.centre_m[axis] - b.size_m[axis] / 2 for b in d.boxes)
    out = {}
    for b in ordered:
        out[b.name] = _moved(b, axis, at + b.size_m[axis] / 2 - b.centre_m[axis])
        at += b.size_m[axis] + gap
    return tuple(out[b.name] for b in d.boxes)


def place_payload(d: Design, view: str) -> Design:
    """d with the payload box against the body face of `view`: put at that end of the box stack
    when the stack runs along the same axis, then slid until it touches. A payload in the wing is
    left where it is (the payload_view check says so)."""
    box = _payload(d)
    body = _host_body(d, box) if box is not None else None
    if box is None or body is None:
        return d
    axis, sign = FACES[view]
    boxes = d.boxes
    if PACK_AXIS.get(d.family.box_layout) == axis:
        boxes = _repacked(d, axis, sign)
    pay = next(b for b in boxes if b.name == PAYLOAD)
    pay = _moved(pay, axis, sign * _slack(body, pay, axis, sign))
    return d.model_copy(update={"boxes": tuple(pay if b.name == PAYLOAD else b for b in boxes)})

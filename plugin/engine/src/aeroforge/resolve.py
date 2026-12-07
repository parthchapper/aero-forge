"""resolve_controls(brief): every control's value and where it came from (U5, SPEC §4).

Precedence, highest first (controls.yaml `precedence`): user (a tagged entry or a CLI flag), brief
(an entry in brief.yaml: Claude's reading of the mission), alienness, randomness, default (the full
range). Pure: no I/O."""

from dataclasses import dataclass, replace
from functools import lru_cache

from aeroforge.alienness import excluded_families
from aeroforge.bounds import Bounds, bounds_from
from aeroforge.brief import effective_randomness, resolve
from aeroforge.conflicts import brief_conflicts
from aeroforge.constants import load_table, number
from aeroforge.controls import BRIEF, USER, Control, ControlError, Setting, entry, table
from aeroforge.models import BodyShape, Brief
from aeroforge.panel_control import plan_for_count

DEFAULT, RANDOMNESS, ALIENNESS = "default", "randomness", "alienness"
KNOB_FIELDS = {
    "novelty_band_bottom": "band_bottom",
    "novelty_band_top": "band_top",
    "novelty_style_weight": "rank_weight",
    "style_floor": "s_min",
    "finalist_spread": "spread",
    "accept_other_failures_max": "accept_other_max",
    "bomb_cap": "bomb_cap",
    "search_budget": "budget",
    "min_conventional_distance": "min_conventional_distance",
    "critic_strangeness_weight": "critic_weight",
}


@dataclass(frozen=True)
class Knobs:
    """Search behaviour of one run (K and F controls that are live): bands in units of d_min."""

    band_bottom: float
    band_top: float
    rank_weight: float
    s_min: float
    spread: float
    accept_other_max: int
    bomb_cap: float
    budget: int
    min_conventional_distance: float = 0.0  # in units of d_min; 0 = no filter (U6)
    critic_weight: float = 1.0  # read by the visual critic in U7
    exclude_layouts: tuple[str, ...] = ()
    surfaces: tuple[int, int] | None = None  # surfaces_allowed [lo, hi]
    tip_joins_allowed: bool = True

    @property
    def filters_need_references(self) -> bool:
        """True when a filter compares a design to the known aircraft."""
        return bool(self.exclude_layouts) or self.min_conventional_distance > 0.0


@dataclass(frozen=True)
class Resolved:
    """One control for the report: value as text, its source and a note when it has no effect."""

    control: Control
    shown: str
    source: str
    note: str = ""


@dataclass(frozen=True)
class ResolvedControls:
    """What a brief's controls resolve to: rows (rank order), gene bounds, knobs, notes."""

    rows: tuple[Resolved, ...]
    bounds: Bounds | None
    knobs: Knobs
    randomness: float
    notes: tuple[str, ...]


def _key(c: Control) -> str:
    return c.target.split(":", 1)[1]


def _derived(c: Control, r: float, a: float | None) -> tuple[float, str]:
    """A knob's value without a typed one: alienness rows a0 / a1, else randomness r0 / r1, else
    the constant (constants.yaml entry of the control's target)."""
    entry_ = load_table("constants")[_key(c)]
    if a is not None and "a0" in entry_:
        value = float(entry_["a0"]) + a * (float(entry_["a1"]) - float(entry_["a0"]))
        if _key(c) == "bomb_cap":  # the dial may leave the cap alone, never lower it
            value = max(value, number("bomb_cap"))
        return value, ALIENNESS
    if "r0" in entry_:
        return float(entry_["r0"]) + r * (float(entry_["r1"]) - float(entry_["r0"])), RANDOMNESS
    return number(_key(c)), DEFAULT


def _knob(c: Control, typed: Setting | None, r: float, a: float | None) -> tuple[float, str]:
    if typed is not None and typed.lo is not None:
        return typed.lo, typed.source
    return _derived(c, r, a)


def _show(v: float) -> str:
    return f"{v:g}"


def _brief_row(c: Control, b: Brief, full: Brief, r: float, flag: bool) -> Resolved:
    """A brief field: the brief's value (source brief) or the filled default."""
    if c.name == "randomness":
        base = b.randomness if b.randomness is not None else number("randomness_default")
        raised = b.randomness is None and r > base
        given = BRIEF if b.randomness is not None else (ALIENNESS if raised else DEFAULT)
        return Resolved(c, _show(r), USER if flag and r != base else given)
    value = getattr(full, c.name, None)
    if c.name == "endurance_min" and value is None:
        value = f"range {full.range_km:g} km"
    given = getattr(b, c.name, None) is not None or (c.name == "endurance_min" and bool(b.range_km))
    return Resolved(c, "-" if value is None else str(value), BRIEF if given else DEFAULT)


def _knob_values(
    settings: dict[str, Setting], r: float, a: float | None, budget: int | None
) -> dict[str, tuple[float, str]]:
    """Each live knob's value and source by control name (the budget flag outranks the brief)."""
    values = {}
    for name in KNOB_FIELDS:
        c = table()[name]
        base = _knob(c, settings.get(name), r, a)
        flagged = name == "search_budget" and budget is not None and float(budget) != base[0]
        values[name] = (float(budget), USER) if flagged else base
    return values


def _knobs(values: dict[str, tuple[float, str]]) -> Knobs:
    """Knobs from resolved values; refuses a band whose bottom is above its top."""
    k = Knobs(**{f: values[n][0] for n, f in KNOB_FIELDS.items()})
    k = replace(k, accept_other_max=int(k.accept_other_max), budget=int(k.budget))
    ceiling = table()["bomb_cap"].hi
    if not 0.0 < k.bomb_cap <= ceiling:  # the cap is never switched off, by any control
        raise ControlError(f"bomb_cap {k.bomb_cap:g} must be above 0 and at most {ceiling:g}")
    if k.band_bottom > k.band_top:
        raise ControlError(
            f"novelty_band_bottom {k.band_bottom:g} is above novelty_band_top {k.band_top:g}"
        )
    return k


def default_knobs(r: float) -> Knobs:
    """The knobs of a run with no controls at randomness r (the 0.3 behaviour)."""
    return _knobs(_knob_values({}, r, None, None))


def _filters(settings: dict[str, Setting], a: float | None) -> dict[str, object]:
    """The filter fields of Knobs: typed controls, else the families the alienness throws out
    (a family the brief's own `layout` control names stays: what you set wins)."""
    typed = settings.get("exclude_layouts")
    if typed is not None:
        exclude = typed.choices
    else:
        layout = settings.get("layout")
        asked = layout.choices if layout is not None else ()
        exclude = tuple(f for f in excluded_families(a) if f not in asked) if a is not None else ()
    count, joins = settings.get("surfaces_allowed"), settings.get("tip_joins_allowed")
    return {
        "exclude_layouts": exclude,
        "surfaces": None if count is None else (int(count.lo or 0), int(count.hi or 0)),
        "tip_joins_allowed": joins.flag is not False if joins is not None else True,
    }


def _settings(b: Brief) -> dict[str, Setting]:
    fields = frozenset(type(b).model_fields)
    return {n: entry(n, raw, fields) for n, raw in sorted((b.controls or {}).items())}


def _row(c: Control, s: Setting | None, knobs: Knobs, src: str) -> Resolved:
    """Row of a non-brief control: a typed value, a knob's value, or the full range."""
    if s is not None:
        note = "" if c.live else f"accepted; takes effect in {c.status}, no effect yet"
        return Resolved(c, s.show(), s.source, note)
    if c.name in KNOB_FIELDS:
        late = f"accepted; takes effect in {c.status}" if not c.live and src != DEFAULT else ""
        return Resolved(c, _show(getattr(knobs, KNOB_FIELDS[c.name])), src, late)
    if c.name == "exclude_layouts" and knobs.exclude_layouts:
        return Resolved(c, ", ".join(knobs.exclude_layouts), ALIENNESS)
    return Resolved(c, "full range" if c.default == "auto" else c.default, DEFAULT)


def resolve_controls(
    b: Brief, randomness: float | None = None, budget: int | None = None
) -> ResolvedControls:
    """Resolve every control of brief b; `randomness` and `budget` are CLI flags (user source)."""
    r = effective_randomness(b, randomness)
    settings = _settings(b)
    values = _knob_values(settings, r, b.alienness, budget)
    knobs = replace(_knobs(values), **_filters(settings, b.alienness))
    full = resolve(b)
    rows = []
    for c in table().values():
        if c.is_brief_field:
            rows.append(_brief_row(c, b, full, r, randomness is not None))
            continue
        src = values.get(c.name, (0.0, DEFAULT))[1]
        flagged = c.name == "search_budget" and src == USER
        typed = None if flagged else settings.get(c.name)
        rows.append(_row(c, typed, knobs, src))
    notes = tuple(f"{x.control.name}: {x.note}" for x in rows if x.note)
    if "panel_count_exact" in settings and "body_panel_count" not in settings:
        notes += ("panel_count_exact: needs body_panel_count; no effect",)
    _exact_count_reachable(settings)
    if found := brief_conflicts(b, settings):
        raise ControlError("\n".join(found))
    return ResolvedControls(tuple(rows), bounds_from(settings, b.alienness), knobs, r, notes)


@lru_cache(maxsize=8)
def _cap_cached(brief_json: str) -> float:
    return resolve_controls(Brief.model_validate_json(brief_json)).knobs.bomb_cap


def bomb_cap_of(b: Brief) -> float:
    """The resolved bomb_cap of brief b (cached: every candidate asks)."""
    return _cap_cached(b.model_dump_json())


@lru_cache(maxsize=8)
def _settings_cached(brief_json: str) -> dict[str, Setting]:
    return _settings(Brief.model_validate_json(brief_json))


def settings_of(b: Brief) -> dict[str, Setting]:
    """The validated `controls` entries of brief b (cached: every candidate asks)."""
    return _settings_cached(b.model_dump_json())


@lru_cache(maxsize=8)
def _bounds_cached(brief_json: str) -> Bounds | None:
    b = Brief.model_validate_json(brief_json)
    return bounds_from(_settings_cached(brief_json), b.alienness)


def bounds_of(b: Brief) -> Bounds | None:
    """Gene bounds of brief b (cached: every candidate asks)."""
    return _bounds_cached(b.model_dump_json())


def as_knobs(r_or_knobs: "float | Knobs") -> Knobs:
    """Knobs as given, or those of a run with no controls at randomness r."""
    return r_or_knobs if isinstance(r_or_knobs, Knobs) else default_knobs(r_or_knobs)


def controls_payload(rc: ResolvedControls) -> list[dict[str, str]]:
    """Controls of a run that are not at their default (and every live knob), for finalists.json
    and report.md: name, value text, source, note."""
    keep = [r for r in rc.rows if r.source != DEFAULT or r.control.name in KNOB_FIELDS]
    return [
        {"name": r.control.name, "value": r.shown, "source": r.source, "note": r.note} for r in keep
    ]


def _exact_count_reachable(settings: dict[str, Setting]) -> None:
    """validate: an exact body panel count must be reachable by some panel plan (a plain
    reference body; strict alignment limits the end styles), else say which counts are."""
    count, exact = settings.get("body_panel_count"), settings.get("panel_count_exact")
    if count is None or exact is None or not exact.flag or count.lo is None:
        return
    strict = "strict" in settings.get("edge_alignment", Setting()).choices
    plan, ok = plan_for_count(int(count.lo), BodyShape(style="faceted"), strict)
    if not ok:
        raise ControlError(
            f"body_panel_count {int(count.lo)} cannot be met exactly"
            f"{' with strict edge alignment' if strict else ''}: the nearest plan has "
            f"{plan.sides} sides, {plan.stations} stations"
        )

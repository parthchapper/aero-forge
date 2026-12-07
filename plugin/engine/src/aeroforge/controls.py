"""Controls (U5, SPEC §4): the table in data/controls.yaml, validation of a brief's `controls`
map, and the resolution of each control to a value with its source. Pure: no I/O."""

import difflib
from dataclasses import dataclass
from functools import cache
from typing import Any

from aeroforge.constants import load_table
from aeroforge.errors import InputError

FORMS = ("float", "count", "choice", "bool", "box", "brief")
ENTRY_KEYS = frozenset({"value", "source", "from"})
USER, BRIEF = "user", "brief"


class ControlError(InputError):
    """A control is unknown, out of range, malformed or duplicates a brief field."""


@dataclass(frozen=True)
class Control:
    """One controls.yaml row."""

    name: str
    rank: int
    step: str
    group: str
    kind: str
    target: str
    form: str
    status: str
    single: bool
    unit: str
    default: str
    lo: float | None
    hi: float | None
    choices: tuple[str, ...]
    aliases: dict[str, str]
    needs: tuple[dict[str, Any], ...]
    overridden_by: tuple[str, ...]
    always_note: str
    cues: tuple[str, ...]
    meaning: str
    effect: str

    @property
    def live(self) -> bool:
        """True when applied now (else accepted and noted; it takes effect in a later step)."""
        return self.status == "live"

    @property
    def is_brief_field(self) -> bool:
        """True for controls that are brief fields (never written under `controls:`)."""
        return self.form == "brief"


@dataclass(frozen=True)
class Setting:
    """A validated control value: a range (lo == hi pins), choices, a flag or a box."""

    lo: float | None = None
    hi: float | None = None
    choices: tuple[str, ...] = ()
    flag: bool | None = None
    box: tuple[float, ...] = ()
    source: str = BRIEF
    cue: str = ""

    @property
    def pinned(self) -> bool:
        """A single value: a pinned range or one choice."""
        return (self.lo is not None and self.lo == self.hi) or len(self.choices) == 1

    def show(self) -> str:
        """Plain text of the value for tables."""
        if self.lo is not None:
            return f"{self.lo:g}" if self.pinned else f"{self.lo:g} to {self.hi:g}"
        if self.choices:
            return ", ".join(self.choices)
        if self.flag is not None:
            return str(self.flag).lower()
        return "x".join(f"{b:g}" for b in self.box)


@cache
def table() -> dict[str, Control]:
    """Every control by name, rank order."""
    out = {}
    for r in load_table("controls")["controls"]:
        out[r["name"]] = Control(
            name=r["name"],
            rank=int(r["rank"]),
            step=str(r["step"]),
            group=r["group"],
            kind=r["kind"],
            target=r["target"],
            form=r["form"],
            status=r["status"],
            single=bool(r.get("single", False)),
            unit=r.get("unit", "-"),
            default=str(r["default"]),
            lo=float(r["lo"]) if "lo" in r else None,
            hi=float(r["hi"]) if "hi" in r else None,
            choices=tuple(str(c) for c in r.get("choices", ())),
            aliases={str(k): str(v) for k, v in r.get("aliases", {}).items()},
            needs=tuple(r.get("needs", ())),
            overridden_by=tuple(r.get("overridden_by", ())),
            always_note=str(r.get("always_note", "")),
            cues=tuple(r.get("cues", ())),
            meaning=r["meaning"],
            effect=r["effect"],
        )
    return out


def _is_number(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def _range(c: Control, raw: object) -> tuple[float, float]:
    """lo and hi of a numeric control value: one number pins, [lo, hi] is a range."""
    vals = list(raw) if isinstance(raw, list | tuple) else [raw, raw]
    if len(vals) != 2 or not all(_is_number(v) for v in vals):
        raise ControlError(f"{c.name}: expected a number or [lo, hi], got {raw!r}")
    lo, hi = float(vals[0]), float(vals[1])
    if lo > hi:
        raise ControlError(f"{c.name}: lo {lo:g} is above hi {hi:g}")
    if c.form == "count" and (lo != int(lo) or hi != int(hi)):
        raise ControlError(f"{c.name}: expected whole numbers, got {raw!r}")
    if c.single and lo != hi:
        raise ControlError(f"{c.name}: takes one value, got {raw!r}")
    if c.lo is not None and (lo < c.lo or hi > c.hi):
        raise ControlError(f"{c.name}: {raw!r} is outside {c.lo:g} to {c.hi:g}")
    return lo, hi


def _label(c: Control, item: object) -> str:
    """One choice label: YAML on/off booleans and numbers read as their text, aliases applied."""
    text = ("on" if item else "off") if isinstance(item, bool) else str(item)
    return c.aliases.get(text, text)


def _choices(c: Control, raw: object) -> tuple[str, ...]:
    items = list(raw) if isinstance(raw, list | tuple) else [raw]
    labels = tuple(dict.fromkeys(_label(c, i) for i in items))
    bad = [x for x in labels if x not in c.choices]
    if not labels or bad:
        raise ControlError(f"{c.name}: {bad or raw!r} not in {list(c.choices)}")
    return labels


def _setting(c: Control, raw: object) -> Setting:
    """Validated value of control c (SPEC §4: a value, a [lo, hi] range or a list of choices)."""
    if c.form in ("float", "count"):
        lo, hi = _range(c, raw)
        return Setting(lo=lo, hi=hi)
    if c.form == "choice":
        return Setting(choices=_choices(c, raw))
    if c.form == "bool":
        if not isinstance(raw, bool):
            raise ControlError(f"{c.name}: expected true or false, got {raw!r}")
        return Setting(flag=raw)
    box = raw if isinstance(raw, list | tuple) else ()
    if len(box) != 3 or not all(_is_number(b) and b > 0 for b in box):
        raise ControlError(f"{c.name}: expected [length, width, height] in m, got {raw!r}")
    return Setting(box=tuple(float(b) for b in box))


def entry(name: str, raw: object, brief_fields: frozenset[str] | set[str]) -> Setting:
    """Setting of a `controls` entry: a bare value, or {value, source: user|brief, from: words}."""
    if name in brief_fields:
        raise ControlError(f"{name}: is a brief field, write it in the brief, not under controls")
    rows = table()
    if name not in rows:
        near = difflib.get_close_matches(name, rows, n=1)
        raise ControlError(
            f"{name}: unknown control" + (f" (did you mean {near[0]}?)" if near else "")
        )
    c = rows[name]
    if c.is_brief_field:
        raise ControlError(f"{name}: is a brief field, write it in the brief, not under controls")
    source, cue = BRIEF, ""
    if isinstance(raw, dict):
        if "value" not in raw or not set(raw) <= ENTRY_KEYS:
            raise ControlError(f"{name}: a mapping needs value and may have source, from")
        source, cue = str(raw.get("source", BRIEF)), str(raw.get("from", ""))
        if source not in (USER, BRIEF):
            raise ControlError(f"{name}: source must be user or brief, got {source!r}")
        raw = raw["value"]
    return Setting(**{**_setting(c, raw).__dict__, "source": source, "cue": cue})


def check_controls(raw: object, brief_fields: frozenset[str] | set[str]) -> None:
    """Raise ControlError (one line) for the first bad entry of a brief's `controls` map."""
    if raw is None:
        return
    if not isinstance(raw, dict):
        raise ControlError("controls must be a mapping of control name to value")
    for name in sorted(raw):
        entry(str(name), raw[name], brief_fields)

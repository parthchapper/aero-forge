"""CLI handler of `controls` (SPEC §12, U5): the table of controls, or a brief's resolved ones."""

import argparse
from pathlib import Path

from aeroforge.brief import load_brief
from aeroforge.controls import Control, table
from aeroforge.errors import SpecError
from aeroforge.resolve import controls_payload, resolve_controls

Summary = dict[str, object]
EXIT_OK = 0


def _range_text(c: Control) -> str:
    """Range or choices of a control as plain text."""
    if c.choices:
        return " | ".join(c.choices)
    if c.lo is not None:
        return f"{c.lo:g} to {c.hi:g}" + ("" if c.unit == "-" else f" {c.unit}")
    return {"box": "[length, width, height] m", "bool": "true | false"}.get(c.form, c.form)


def _row(c: Control) -> dict[str, object]:
    return {
        "rank": c.rank,
        "name": c.name,
        "group": c.group,
        "kind": c.kind,
        "range": _range_text(c),
        "default": c.default,
        "wired_in": c.step if c.live else f"not yet ({c.step})",
        "status": c.status,
        "in_brief": c.is_brief_field,
        "meaning": c.meaning,
        "effect": c.effect,
        "cues": list(c.cues),
    }


def add_controls_parser(sub: argparse._SubParsersAction) -> None:
    """Register `controls [--group G] [--brief B] [--randomness R]`."""
    ctl = sub.add_parser("controls", help="the control table, or a brief's resolved controls")
    ctl.add_argument("--group", default=None, help="only this group (mission, search, body, ...)")
    ctl.add_argument("--brief", type=Path, default=None, help="resolve this brief's controls")
    ctl.add_argument("--randomness", type=float, default=None, help="override the brief's r")


def groups() -> tuple[str, ...]:
    """Group names in table order."""
    return tuple(dict.fromkeys(c.group for c in table().values()))


def controls_cmd(group: str | None, brief: Path | None, randomness: float | None) -> Summary:
    """The control table (optionally one group), or a brief's resolved controls with sources."""
    if group is not None and group not in groups():
        raise SpecError(f"unknown group {group!r}; expected one of {list(groups())}")
    if brief is None:
        rows = [_row(c) for c in table().values() if group in (None, c.group)]
        return {"cmd": "controls", "count": len(rows), "controls": rows}
    rc = resolve_controls(load_brief(brief), randomness)
    shown = [r for r in rc.rows if group in (None, r.control.group)]
    return {
        "cmd": "controls",
        "brief": str(brief),
        "controls": [
            {"name": r.control.name, "value": r.shown, "source": r.source, "note": r.note}
            for r in shown
        ],
        "set": controls_payload(rc),
        "knobs": {k: getattr(rc.knobs, k) for k in rc.knobs.__dataclass_fields__},
        "bounds": rc.bounds.model_dump() if rc.bounds is not None else None,
        "notes": list(rc.notes),
    }

"""data/parts.yaml (plan 4 T6): the parts that can be bought, and which one does a job."""

from __future__ import annotations

import math

from aeroforge.constants import load_table
from aeroforge.models import Frozen, Vec3

KINDS = ("battery", "motor", "esc", "servo", "magnet", "contact", "winch_motor")


class Part(Frozen):
    """One bought part. Only the ratings its kind has are set."""

    name: str
    mass_kg: float
    source: str
    size_m: Vec3 | None = None
    note: str = ""
    wh: float = 0.0
    amps: float = 0.0
    watts: float = 0.0
    torque_nm: float = 0.0
    pull_n: float = 0.0
    poles: int = 0


def parts(kind: str) -> list[Part]:
    """The parts of one kind, the lightest first."""
    rows = [Part.model_validate(r) for r in load_table("parts")[kind]]
    return sorted(rows, key=lambda p: (p.mass_kg, p.name))


def part(name: str) -> tuple[str, Part]:
    """(kind, part) of a name."""
    return next((k, p) for k in KINDS for p in parts(k) if p.name == name)


def volts() -> float:
    """Nominal voltage of every pack."""
    return float(load_table("parts")["voltage_v"])


def power_plug(amps: float) -> tuple[Part, int]:
    """(plug, how many side by side) for a current: one if any plug is enough."""
    plugs = [p for p in parts("contact") if p.poles == 2]
    fits = next((p for p in plugs if p.amps >= amps), None)
    return (fits, 1) if fits is not None else (plugs[-1], math.ceil(amps / plugs[-1].amps))

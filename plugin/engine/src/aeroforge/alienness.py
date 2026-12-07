"""The alienness dial (U6, SPEC §9): what a value a in [0, 1] sets besides the linear `a0` / `a1`
knob rows of constants.yaml. Pure: no I/O."""

import numpy as np

from aeroforge.constants import constant


def randomness_floor(a: float) -> float:
    """Least search randomness at alienness a (piecewise linear through the plan's table)."""
    points = np.array(constant("constants", "alienness_randomness_floor"), dtype=float)
    return float(np.interp(a, points[:, 0], points[:, 1]))


def excluded_families(a: float) -> tuple[str, ...]:
    """Layout families the dial throws out at alienness a (a family goes from its threshold up)."""
    table = constant("constants", "alienness_exclude_layouts")
    assert isinstance(table, dict)
    return tuple(name for name, start in table.items() if a >= float(start))

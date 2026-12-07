"""Finalist filters (U6, SPEC §9): each takes a descriptor and says whether it removes the design.

The reference family of a design is the family of its nearest known aircraft among the 44
references (data/families.yaml). Pure: no I/O."""

from dataclasses import dataclass
from functools import cache

import numpy as np

from aeroforge.constants import load_table, number
from aeroforge.descriptor import NAMES, body_top_share
from aeroforge.resolve import Knobs

BOMB_CAP, EXCLUDE, MIN_CONVENTIONAL = "bomb_cap", "exclude_layouts", "min_conventional_distance"
SURFACES, TIP_JOINS = "surfaces_allowed", "tip_joins_allowed"
FILTERS = (BOMB_CAP, EXCLUDE, MIN_CONVENTIONAL, SURFACES, TIP_JOINS)
CONVENTIONAL = "conventional"
SURFACE_INDEX, JOINED_INDEX = NAMES.index("surface_count"), NAMES.index("joined_count")


@dataclass(frozen=True)
class References:
    """The known aircraft the filters compare against: names and descriptors, same order."""

    names: tuple[str, ...]
    descs: np.ndarray

    def nearest(self, x: np.ndarray) -> tuple[str, float]:
        """Name of the closest reference and its descriptor distance."""
        d = np.sqrt(((self.descs - np.asarray(x)) ** 2).sum(axis=1))
        k = int(np.argmin(d))
        return self.names[k], float(d[k])

    def distance_to(self, x: np.ndarray, name: str) -> float:
        """Descriptor distance to one named reference."""
        return float(np.linalg.norm(self.descs[self.names.index(name)] - np.asarray(x)))


@cache
def families() -> dict[str, str]:
    """Family of each reference name (data/families.yaml, assumed grouping)."""
    return {name: fam for fam, names in load_table("families").items() for name in names}


def surface_count(x: np.ndarray) -> int:
    """Surfaces of the design (wing, tails, canard) read from its descriptor."""
    return round(float(x[SURFACE_INDEX]) * number("desc_surface_count_max"))


def failed_filters(
    x: np.ndarray | None, k: Knobs, refs: References | None, d_min: float
) -> tuple[str, ...]:
    """Names of the filters that remove a design with descriptor x (a design without a descriptor
    fails the bomb cap, as it always did)."""
    if x is None:
        return (BOMB_CAP,)
    x = np.asarray(x)
    out = [BOMB_CAP] if body_top_share(x) > k.bomb_cap else []
    if k.filters_need_references and refs is None:
        raise ValueError("a family filter needs the reference descriptors")
    if k.exclude_layouts and families()[refs.nearest(x)[0]] in k.exclude_layouts:  # type: ignore[union-attr]
        out.append(EXCLUDE)
    near = k.min_conventional_distance > 0.0
    if near and refs.distance_to(x, CONVENTIONAL) < k.min_conventional_distance * d_min:  # type: ignore[union-attr]
        out.append(MIN_CONVENTIONAL)
    if k.surfaces is not None and not k.surfaces[0] <= surface_count(x) <= k.surfaces[1]:
        out.append(SURFACES)
    if not k.tip_joins_allowed and float(x[JOINED_INDEX]) > 0.0:
        out.append(TIP_JOINS)
    return tuple(out)


def filter_why(name: str, k: Knobs, d_min: float) -> str:
    """One plain line: what the filter removes under these knobs."""
    return {
        BOMB_CAP: f"body_top_share above {k.bomb_cap:.2f}",
        EXCLUDE: f"nearest known aircraft in {', '.join(k.exclude_layouts) or 'none'}",
        MIN_CONVENTIONAL: (
            f"closer to the conventional reference than {k.min_conventional_distance:.2f} d_min"
            f" ({k.min_conventional_distance * d_min:.3f})"
        ),
        SURFACES: f"not between {k.surfaces[0]} and {k.surfaces[1]} surfaces" if k.surfaces else "",
        TIP_JOINS: "has a joined tip",
    }[name]

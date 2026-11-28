"""Gene bounds from resolved controls (U5, SPEC §4 / §5 invariant 13): data the decoder reads.

A control narrows a gene without changing the genome length: a float gene's u in [0, 1] maps to
lo' + u (hi' - lo'); a choice gene's u picks among the allowed labels only. None means the full
ranges (references, the baseline and d_min always decode with None)."""

from pydantic import BaseModel, ConfigDict, Field

from aeroforge.constants import number
from aeroforge.controls import Setting, table


class Bounds(BaseModel):
    """Resolved gene ranges and choices of one run, by gene name, plus the body panel count."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    num: dict[str, tuple[float, float]] = Field(default_factory=dict)
    pick: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    panel_count: int | None = None
    panel_exact: bool = False

    def typed(self, gene: str) -> bool:
        """True when a control narrows or pins this gene."""
        return gene in self.num or gene in self.pick


def _gene_range(name: str, s: Setting) -> tuple[float, float]:
    """Gene-space range of a numeric control: a count [a, b] reads floor(value), so b becomes
    b + 1 - eps and a pinned n sits mid-cell."""
    assert s.lo is not None and s.hi is not None
    if table()[name].form != "count":
        return s.lo, s.hi
    if s.lo == s.hi:
        return s.lo + 0.5, s.lo + 0.5
    return s.lo, s.hi + 1.0 - number("count_gene_eps")


def bounds_from(settings: dict[str, Setting]) -> Bounds | None:
    """Bounds of the live gene controls in settings (None when nothing narrows a gene)."""
    num: dict[str, tuple[float, float]] = {}
    pick: dict[str, tuple[str, ...]] = {}
    count, exact = None, False
    for name, s in settings.items():
        c = table()[name]
        if not c.live:
            continue
        if c.target == "panel_count":
            count = int(s.lo or 0)
        elif name == "panel_count_exact":
            exact = bool(s.flag)
        elif c.target.startswith("gene:"):
            gene = c.target.split(":", 1)[1]
            if s.choices:
                pick[gene] = s.choices
            else:
                num[gene] = _gene_range(name, s)
    if not (num or pick or count):
        return None
    return Bounds(num=num, pick=pick, panel_count=count, panel_exact=exact)

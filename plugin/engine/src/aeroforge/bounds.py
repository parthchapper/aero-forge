"""Gene bounds from resolved controls (U5, SPEC §4 / §5 invariant 13): data the decoder reads.

A control narrows a gene without changing the genome length: a float gene's u in [0, 1] maps to
lo' + u (hi' - lo'); a choice gene's u picks among the allowed labels only. None means the full
ranges (references, the baseline and d_min always decode with None)."""

from pydantic import BaseModel, ConfigDict, Field

from aeroforge.constants import constant, load_table, number
from aeroforge.controls import Setting, table


class Bounds(BaseModel):
    """Resolved gene ranges and choices of one run, by gene name, plus the body panel count."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    num: dict[str, tuple[float, float]] = Field(default_factory=dict)
    pick: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    panel_count: int | None = None
    panel_exact: bool = False
    payload_view: str | None = None  # body face the payload box rests against (U6)
    derived: tuple[str, ...] = ()  # genes a policy or the alienness pull narrowed, not typed
    soft: tuple[str, ...] = ()  # derived genes a layout preset may still overwrite (the pull)

    def typed(self, gene: str) -> bool:
        """True when a control narrows or pins this gene (the alienness pull is not a typed
        value: a layout preset still outranks it)."""
        return (gene in self.num or gene in self.pick) and gene not in self.soft


POLICY_CONTROLS = ("fin_policy", "tip_joins_allowed")


def _gene_range(name: str, s: Setting) -> tuple[float, float]:
    """Gene-space range of a numeric control: a count [a, b] reads floor(value), so b becomes
    b + 1 - eps and a pinned n sits mid-cell."""
    assert s.lo is not None and s.hi is not None
    if table()[name].form != "count":
        return s.lo, s.hi
    if s.lo == s.hi:
        return s.lo + 0.5, s.lo + 0.5
    return s.lo, s.hi + 1.0 - number("count_gene_eps")


def _policies(
    settings: dict[str, Setting], num: dict[str, tuple[float, float]], pick: dict[str, tuple]
) -> tuple[str, ...]:
    """fin_policy narrows the cant of s1-s3 and tip_joins_allowed false pins their tip joins to
    none and drops the joined layout; a gene typed on its own keeps its own range (SPEC §4)."""
    made: list[str] = []
    policy = settings.get("fin_policy")
    if policy is not None and policy.choices[0] != "any":
        span = constant("constants", "fin_policy_cant_deg")[policy.choices[0]]  # type: ignore[index]
        for i in (1, 2, 3):
            if f"s{i}_cant_deg" not in num:
                num[f"s{i}_cant_deg"] = (float(span[0]), float(span[1]))
                made.append(f"s{i}_cant_deg")
    joins = settings.get("tip_joins_allowed")
    if joins is not None and joins.flag is False:
        wanted = {f"s{i}_tip_join": ("none",) for i in (1, 2, 3)}
        wanted["layout"] = tuple(c for c in table()["layout"].choices if c != "joined")
        for gene, labels in wanted.items():
            if gene not in pick:
                pick[gene] = labels
                made.append(gene)
    return tuple(made)


def pull_genes(num: dict[str, tuple[float, float]], alienness: float) -> tuple[str, ...]:
    """Squeeze every float gene no control sets toward the `conventional` reference's value: the
    range keeps `alienness_range_scale(a)` of its width on each side (a = 1 keeps all of it), so a
    low dial decodes near-conventional designs (U6, assumed: the plan has no gene effect)."""
    from aeroforge.genetable import gene_table  # genetable imports this module

    entry = load_table("constants")["alienness_range_scale"]
    scale = float(entry["a0"]) + alienness * (float(entry["a1"]) - float(entry["a0"]))
    conv = load_table("reference")["conventional"]
    made = []
    for g in gene_table():
        if g.kind != "float" or g.name in num or scale >= 1.0:
            continue
        fallback = (g.lo + g.hi) / 2 if g.ref_default is None else g.ref_default
        mid = float(conv.get(g.name, fallback))
        num[g.name] = (max(g.lo, mid - scale * (mid - g.lo)), min(g.hi, mid + scale * (g.hi - mid)))
        made.append(g.name)
    return tuple(made)


def bounds_from(settings: dict[str, Setting], alienness: float | None = None) -> Bounds | None:
    """Bounds of the live gene controls in settings, and the alienness pull on the genes left
    free (None when nothing narrows a gene)."""
    num: dict[str, tuple[float, float]] = {}
    pick: dict[str, tuple[str, ...]] = {}
    count, exact = None, False
    for name, s in settings.items():
        c = table()[name]
        if not c.live or name in POLICY_CONTROLS:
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
    derived = _policies(settings, num, pick)
    pulled = pull_genes(num, alienness) if alienness is not None else ()
    view = settings["payload_view"].choices[0] if "payload_view" in settings else None
    view = None if view == "none" else view
    if not (num or pick or count or view):
        return None
    return Bounds(
        num=num,
        pick=pick,
        panel_count=count,
        panel_exact=exact,
        payload_view=view,
        derived=(*derived, *pulled),
        soft=pulled,
    )

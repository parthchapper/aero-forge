"""What the user asked of a drone that no check covers: verify ranks the finalists that have it
first, and the summary says it when the chosen one has it not. A miss never makes a drone fail."""

from aeroforge.models import Design

PROPELLERS, WINGS = "propellers", "wings"
ORDER = (PROPELLERS, WINGS)  # the most important wish first
MISSES = "misses"  # key of a verified.json row: {wish: what is wrong}; only there when asked


def propeller_count(d: Design) -> int:
    """Propellers on the drone itself."""
    return sum(2 if p.mirrored else 1 for p in d.propulsors)


def misses(d: Design, propellers: int | None, modules: bool = False) -> dict[str, str]:
    """The wishes a design does not meet, in words. propellers: how many were asked for; modules:
    whether it is made to come apart."""
    from aeroforge.split import split  # only a drone made in modules needs it

    out = {}
    has = propeller_count(d)
    if propellers is not None and has != propellers:
        own = f"{has} propeller{'s' if has != 1 else ''} of its own"
        out[PROPELLERS] = f"has {own}, not the {propellers} asked for"
    fixed = split(d).fixed if modules else ()
    if fixed:
        out[WINGS] = f"keeps the {' and the '.join(fixed)} on the body: no free place to cut"
    return out


def wish_rank(row: dict) -> tuple[bool, ...]:
    """Sort key of a verified.json row: False first, for each wish in its order."""
    return tuple(wish in row.get(MISSES, {}) for wish in ORDER)


def told(row: dict, rows: list[dict]) -> str:
    """The misses of a chosen finalist in one sentence, '' without any. It says so when no other
    finalist that passes does better."""
    found = row.get(MISSES, {})
    if not found:
        return ""
    others = [r for r in rows if not r["failed"] and r["id"] != row["id"]]
    said = []
    for wish, text in found.items():
        better = any(wish not in r.get(MISSES, {}) for r in others)
        said.append(text if better else f"{text} (no finalist that passes does better)")
    return f"It {'; it '.join(said)}."

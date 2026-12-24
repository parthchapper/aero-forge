"""LOOKS-ONLY label: a design that fails any check is not flyable, and the label names every
failed check (user, P7; U8 named only mass, power and efficiency).

A design `refine` repaired (P3) carries no label: it passes every required check, and the
plan shows the banner only when no finalist is repaired (user ruling, P3 gate)."""

from aeroforge.checks import CheckReport

LABEL = "LOOKS-ONLY — NOT FLYABLE"


def looks_only_banner(report: CheckReport, repaired: bool = False) -> str:
    """'LOOKS-ONLY — NOT FLYABLE: mass, energy' naming every failed check, else ''; always ''
    for a repaired design (`repaired`: its refine status is REPAIRED or REPAIRED (LOOK ADJUSTED),
    or it already passed)."""
    if repaired:
        return ""
    failed = [c.id for c in report.checks if not c.passed]
    return f"{LABEL}: {', '.join(failed)}" if failed else ""

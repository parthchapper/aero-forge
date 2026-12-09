"""LOOKS-ONLY label: a design that fails mass, power or efficiency is not flyable (user, U8).

A design `refine` repaired (P3) carries no label: it passes every required check, and the
plan shows the banner only when no finalist is repaired (user ruling, P3 gate)."""

from aeroforge.checks import CheckReport
from aeroforge.constants import constant

LABEL = "LOOKS-ONLY — NOT FLYABLE"


def looks_only_banner(report: CheckReport, repaired: bool = False) -> str:
    """'LOOKS-ONLY — NOT FLYABLE: mass, power' when a named check failed, else ''; always ''
    for a repaired design (`repaired`: its refine status is REPAIRED or REPAIRED (LOOK ADJUSTED),
    or it already passed)."""
    if repaired:
        return ""
    named = set(constant("constants", "looks_only_checks"))  # type: ignore[call-overload]
    failed = [c.id for c in report.checks if not c.passed and c.id in named]
    return f"{LABEL}: {', '.join(failed)}" if failed else ""

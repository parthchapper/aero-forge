"""LOOKS-ONLY label: a design that fails mass, power or efficiency is not flyable (user, U8)."""

from aeroforge.checks import CheckReport
from aeroforge.constants import constant

LABEL = "LOOKS-ONLY — NOT FLYABLE"


def looks_only_banner(report: CheckReport, repaired: bool | None = None) -> str:
    """'LOOKS-ONLY — NOT FLYABLE: mass, power' when a named check failed, else ''; never when
    refine repaired a finalist (`repaired` True; None: refine did not run) (P3)."""
    if repaired:
        return ""
    named = set(constant("constants", "looks_only_checks"))  # type: ignore[call-overload]
    failed = [c.id for c in report.checks if not c.passed and c.id in named]
    return f"{LABEL}: {', '.join(failed)}" if failed else ""

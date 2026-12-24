"""Says when a passing stall, power or energy margin is thinner than the error the engine showed
against real aircraft (P5, Fix/validation.md). A note for the reader: it changes no check."""

from aeroforge.checks import CheckReport, CheckResult
from aeroforge.constants import number

NOTE = "passes on paper; margin is smaller than the engine's known error"


def margins_needed() -> dict[str, tuple[float, str]]:
    """Check id -> (margin that still passes when the real value is off by the P5 ratio, what was
    off). Stall and power margins are shares of the limit, (limit - value) / limit; the energy
    margin is a share of the need, (usable - need) / need, so its threshold is larger."""
    stall, power = number("known_error_stall_speed"), number("known_error_cruise_power")
    fast = f"real stall speed was {stall:g} x the predicted one"
    hungry = f"real cruise power was {power:g} x the predicted one"
    return {
        "stall": (1.0 - 1.0 / stall, fast),
        "power": (1.0 - 1.0 / power, hungry),
        "energy": (power - 1.0, hungry),
    }


def _own_margin(c: CheckResult) -> float:
    """The margin the P5 error applies to: the power check also holds thrust-to-weight, which P5
    did not measure, so its power part is read when the detail names it."""
    return float(c.detail.get(c.id, c.margin))


def known_error_rows(report: CheckReport) -> list[str]:
    """One line per passing check whose margin is inside the known error; empty when none is."""
    need = margins_needed()
    return [
        f"- **{c.id} {_own_margin(c):+.3f}: {NOTE}** ({need[c.id][1]}, on one aircraft; a margin"
        f" of {need[c.id][0]:+.2f} would cover that)."
        for c in report.checks
        if c.id in need and c.passed and _own_margin(c) < need[c.id][0]
    ]

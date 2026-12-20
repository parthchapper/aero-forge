"""Correction factors from the validation against real aircraft (P5, Fix/validation.md).

Each factor is published / predicted (geometric mean over the benchmarks that publish the
quantity), stored in checks.yaml. They apply on the own-mass basis only, so the search and derive,
which judge on the baseline basis, are unchanged."""

from aeroforge.constants import number


def mass_factor() -> float:
    """Real / predicted all-up mass."""
    return number("correction_mass", "checks")


def stall_speed_factor() -> float:
    """Real / predicted stall speed."""
    return number("correction_stall_speed", "checks")


def cruise_power_factor() -> float:
    """Real / predicted electric power in level flight."""
    return number("correction_cruise_power", "checks")

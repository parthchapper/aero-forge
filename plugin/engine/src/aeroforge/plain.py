"""Plain-English one-line messages for engine failures, each with a suggested fix."""

from dataclasses import dataclass

SETUP_FIX = "run /forge setup to repair the Python environment"
_INFEASIBLE_FIX = {
    "stall": "raise span_max or the stall speed, or lower the payload",
    "mass": "lower endurance or payload, or accept a heavier aircraft (raise mass_max)",
    "power": "lower dash_speed_ms or raise the mass limit",
    "fit": "make the payload boxes smaller or allow a longer body",
}
_DEFAULT_INFEASIBLE_FIX = "relax the check named in the message"
# (class name or reason text) -> (what happened, what to try); first match wins
_RULES: tuple[tuple[str, str, str], ...] = (
    (
        "FacetError",
        "A flat-panel body could not be built from these shape settings.",
        "set facet_coarseness to off or raise body_panel_count, or run again with a new seed",
    ),
    (
        "AeroError",
        "The aerodynamics could not be solved for this design (no usable lift slope).",
        "run again with a new seed; if every design fails, widen span_max or lower the speed",
    ),
    (
        "timed out",
        "One design took longer than the per-design time limit and was dropped.",
        "nothing needed for a few; if many, lower body_panel_count or set facet_coarseness to low",
    ),
    (
        "GeometryError",
        "The CAD kernel could not build one of the parts.",
        "run again with a new seed; report the design folder if it repeats",
    ),
    (
        "MeshError",
        "A part could not be turned into a mesh for the viewer.",
        "run `build` again with a new seed; report the design folder if it repeats",
    ),
    (
        "DecodeError",
        "These controls leave no valid aircraft inside their limits.",
        "loosen a control (see `/forge controls`) or lower alienness",
    ),
)
_MAX_REASON_CHARS = 160


@dataclass(frozen=True)
class Plain:
    """What happened and one thing to try."""

    message: str
    fix: str

    def line(self) -> str:
        """The two parts as one sentence pair."""
        return f"{self.message} Try: {self.fix}."


def explain_text(text: str) -> Plain | None:
    """The plain message for a reason string or exception name, None when no rule matches."""
    for key, message, fix in _RULES:
        if key in text:
            return Plain(message, fix)
    return None


def explain(exc: BaseException) -> Plain:
    """Plain message for an exception; infeasible briefs name their check and its fix."""
    check = getattr(exc, "check", None)
    if isinstance(check, str):
        fix = _INFEASIBLE_FIX.get(check, _DEFAULT_INFEASIBLE_FIX)
        return Plain(f"The brief cannot be met: the {check} check rules it out.", fix)
    if isinstance(exc, ImportError | OSError):
        return Plain(f"The engine environment is broken ({type(exc).__name__}).", SETUP_FIX)
    found = explain_text(type(exc).__name__)
    if found is not None:
        return found
    return Plain(
        f"Unexpected {type(exc).__name__}: {str(exc)[:_MAX_REASON_CHARS]}",
        "run again; if it repeats, keep the design folder and report it",
    )

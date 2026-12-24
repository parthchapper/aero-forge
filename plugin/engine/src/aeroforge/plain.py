"""Plain-English one-line messages for engine failures, each with a suggested fix."""

import re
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
        "timed out on the wall clock",
        "The PC gave a design too little processor time, so the wall-clock limit dropped it.",
        "close other heavy programs, keep the terminal in front, and run again with the same seed",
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
_MAX_LINE = 240
_FIELD_AT_FAULT = re.compile(r"^([A-Za-z_][\w.\[\]]*)\s*$", re.MULTILINE)
# input errors (exit 2): class name -> what to do; the message is the error's own first line,
# which already names the control, field or file
_INPUT_FIXES = {
    "ControlError": "correct that control's value in the brief (`/forge controls` has the ranges)",
    "BriefError": "edit that field in brief.yaml (`/forge controls` lists the valid names)",
    "SpecError": "check the name or path you gave, or run the earlier step first",
    "ReferenceError": "use a name from `data/reference.yaml`",
    "InputError": "check the command's arguments with `--help`",
    "TuneError": "mark more designs good and bad in the gallery before tuning",
    "CritiqueError": "re-run the visual critic so critique.json matches the verified finalists",
    "FileNotFoundError": "check the path, or run the earlier step that writes it",
}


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


def _first_line(exc: BaseException) -> str:
    """The error's text cut to one line; a pydantic report is reduced to its first field."""
    text = str(exc)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    field = _FIELD_AT_FAULT.search(text)
    if len(lines) > 1 and "validation error" in lines[0] and field is not None:
        return f"{field.group(1)}: {lines[lines.index(field.group(0)) + 1].strip()}"[:_MAX_LINE]
    return (lines[0] if lines else type(exc).__name__)[:_MAX_LINE]


def explain(exc: BaseException) -> Plain:
    """Plain message for an exception; infeasible briefs name their check and its fix."""
    check = getattr(exc, "check", None)
    if isinstance(check, str):
        fix = _INFEASIBLE_FIX.get(check, _DEFAULT_INFEASIBLE_FIX)
        return Plain(f"The brief cannot be met: the {check} check rules it out.", fix)
    if isinstance(exc, ImportError):
        return Plain(f"The engine environment is broken ({type(exc).__name__}).", SETUP_FIX)
    own = getattr(exc, "fix", None)  # a refusal that brings its own fix (TeamError)
    if isinstance(own, str):
        return Plain(_first_line(exc), own)
    for cls in type(exc).__mro__:
        if cls.__name__ in _INPUT_FIXES:
            return Plain(_first_line(exc), _INPUT_FIXES[cls.__name__])
    found = explain_text(type(exc).__name__)
    if found is not None:
        return found
    return Plain(
        f"Unexpected {type(exc).__name__}: {str(exc)[:_MAX_REASON_CHARS]}",
        "run again; if it repeats, keep the design folder and report it",
    )

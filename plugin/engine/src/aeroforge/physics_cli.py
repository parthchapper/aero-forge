"""CLI handlers for validate, derive and check (SPEC §12); each returns (summary, exit code)."""

import json
from pathlib import Path

import numpy as np
import yaml
from pydantic import ValidationError

from aeroforge.brief import BriefError, load_brief
from aeroforge.controls import ControlError
from aeroforge.derive import InfeasibleError, derive
from aeroforge.errors import SpecError
from aeroforge.mass import MassBasis
from aeroforge.models import Adjust, Design, Requirements
from aeroforge.plain import explain
from aeroforge.resolve import bounds_of, resolve_controls

EXIT_OK, EXIT_CHECK_FAILED = 0, 1
BRIEF_FILE, REQUIREMENTS_FILE, CHECK_FILE = "brief.yaml", "requirements.json", "check.json"
DESIGN_FILE = "design.yaml"
OWN_CHECK_FILE = "check_own.json"

Summary = dict[str, object]


def validate_cmd(brief_path: Path) -> tuple[Summary, int]:
    """Exit 0 when the brief validates (BriefError otherwise)."""
    b = load_brief(brief_path)
    try:
        rc = resolve_controls(b)
    except ControlError as exc:
        raise BriefError(f"{brief_path}: {exc}") from exc
    return {
        "cmd": "validate",
        "brief": str(brief_path),
        "valid": True,
        "launch": b.launch,
        "notes": list(rc.notes),
    }, EXIT_OK


def _plain_fields(exc: BaseException) -> dict[str, str]:
    """The one-line message and suggested fix of a failure, for the JSON summary."""
    plain = explain(exc)
    return {"message": plain.message, "fix": plain.fix}


def derive_cmd(brief_path: Path, out: Path | None) -> tuple[Summary, int]:
    """Write requirements.json next to the brief (or to out); an infeasible brief exits 1."""
    b = load_brief(brief_path)
    try:
        req = derive(b)
    except InfeasibleError as exc:
        return {
            "cmd": "derive",
            "feasible": False,
            "check": exc.check,
            "error": str(exc),
            **_plain_fields(exc),
        }, EXIT_CHECK_FAILED
    target = out or brief_path.with_name(REQUIREMENTS_FILE)
    target.write_text(req.model_dump_json(indent=1), encoding="utf-8", newline="\n")
    return {
        "cmd": "derive",
        "feasible": True,
        "mtow_kg": round(req.mtow_kg, 4),
        "lifting_area_min_m2": round(req.lifting_area_min_m2, 4),
        "battery_wh": round(req.battery_wh, 3),
        "ref_length_m": round(req.ref_length_m, 4),
        "points_ms": {p.id: round(p.speed_ms, 3) for p in req.points},
        "baseline_cruise_ld": [req.baseline_cruise_ld_tier1, req.baseline_cruise_ld_tier2],
        "requirements": str(target),
    }, EXIT_OK


def _design_genome(spec_path: Path) -> np.ndarray:
    """Genome named by design.yaml: `reference: <name>` or `genes: {name: value}`."""
    try:
        spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise SpecError(f"{spec_path}: {exc}") from exc
    if not isinstance(spec, dict) or len(spec) != 1 or not ({"reference", "genes"} & set(spec)):
        raise SpecError(
            f"{spec_path}: expected exactly one of `reference: <name>` or `genes: {{...}}`"
        )
    from aeroforge.reference import encode, reference_genome  # heavy: not for validate

    if "reference" in spec:
        return reference_genome(str(spec["reference"]))
    if not isinstance(spec["genes"], dict):
        raise SpecError(f"{spec_path}: genes must map gene names to values")
    return encode(spec["genes"])


def _pick_genome(folder: Path) -> tuple[str, np.ndarray]:
    """Id and genome of a design dir's pick (P1 gate): the first of the verified order with
    critique.json's pick moved first, as build delivers it (P1 audit A3), read from
    finalists.json, so a committed fixture dir checks without a search."""
    from aeroforge.deliver_cli import _order  # deliver_cli imports this module

    try:
        pick = _order(folder)[0]
        rows = json.loads((folder / "finalists.json").read_text(encoding="utf-8"))["finalists"]
        return pick, np.array(next(r["genome"] for r in rows if r["id"] == pick), float)
    except (OSError, ValueError, KeyError, IndexError, StopIteration) as exc:
        raise SpecError(f"{folder}: no verified pick in verified.json + finalists.json") from exc


def _basis_summary(d: Design, req: Requirements, payload_kg: float, basis: MassBasis) -> Summary:
    """What the bases assume (plan P1 "report both bases", audit A4): the flight mass of this
    run, the installed power at each basis, and the battery (the same for both)."""
    from aeroforge.mass import flight_requirements, installed_power_w, mass_items

    fly = {
        k: flight_requirements(req, mass_items(d, req, payload_kg, k), k)
        for k in ("baseline", "own")
    }
    return {
        "flight_mass_kg": round(fly[basis].mtow_kg, 4),
        "installed_power_w": {k: round(installed_power_w(r), 1) for k, r in fly.items()},
        "battery_wh": round(req.battery_wh, 3),
    }


def write_design(path: Path, design: Design) -> None:
    """Delivered design.yaml (SPEC §11): the full Design; PyYAML floats round-trip exactly."""
    text = yaml.safe_dump(design.model_dump(mode="json"), sort_keys=False)
    path.write_text(text, encoding="utf-8", newline="\n")


def load_design(path: Path) -> Design:
    """Validated delivered design.yaml."""
    try:
        return Design.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise SpecError(f"{path}: {exc}") from exc


def _requirements(path: Path) -> Requirements:
    """Validated requirements.json."""
    try:
        return Requirements.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as exc:
        raise SpecError(f"{path}: {exc}") from exc


def check_cmd(
    spec_path: Path, tier: int, mass_basis: MassBasis = "baseline"
) -> tuple[Summary, int]:
    """Check the design in design.yaml against brief.yaml + requirements.json beside it, flown at
    mass_basis; "own" writes check_own.json so both bases sit side by side. A design dir checks
    its pick and writes check_baseline.json / check_own.json."""
    folder = spec_path if spec_path.is_dir() else spec_path.parent
    b = load_brief(folder / BRIEF_FILE)
    from aeroforge.aero import AeroError
    from aeroforge.checks import evaluate
    from aeroforge.genome import DecodeError, decode
    from aeroforge.reference import ReferenceError

    req = _requirements(folder / REQUIREMENTS_FILE)
    try:
        pick, genome = (
            _pick_genome(folder) if spec_path.is_dir() else (None, _design_genome(spec_path))
        )
        decode(genome, req, Adjust(bounds=bounds_of(b)))
    except (ReferenceError, DecodeError) as exc:
        raise SpecError(f"{spec_path}: {exc}") from exc
    try:
        design, report = evaluate(genome, b, req, tier, mass_basis)
    except AeroError as exc:
        return {
            "cmd": "check",
            "tier": tier,
            "mass_basis": mass_basis,
            "feasible": False,
            "error": str(exc),
        }, EXIT_CHECK_FAILED
    # a design dir's check.json is the delivered pick's report (build, report): never overwrite it
    name = f"check_{mass_basis}.json" if spec_path.is_dir() else CHECK_FILE
    out = folder / (OWN_CHECK_FILE if mass_basis == "own" else name)
    out.write_text(json.dumps(report.model_dump(), indent=1), encoding="utf-8", newline="\n")
    summary: Summary = {
        "cmd": "check",
        "tier": tier,
        "mass_basis": mass_basis,
        "finalist": pick,
        **_basis_summary(design, req, b.payload_mass_kg, mass_basis),
        "feasible": report.feasible,
        "violation": round(report.violation, 4),
        "passable": report.passable,
        "failed": [c.id for c in report.checks if not c.passed],
        "margins": {c.id: round(c.margin, 4) for c in report.checks},
        "check": str(out),
    }
    return summary, EXIT_OK if report.feasible else EXIT_CHECK_FAILED

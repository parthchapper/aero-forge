"""CLI handlers for validate, derive and check (SPEC §12); each returns (summary, exit code)."""

import json
from pathlib import Path

import numpy as np
import yaml
from pydantic import ValidationError

from aeroforge.brief import BriefError, load_brief
from aeroforge.controls import ControlError
from aeroforge.derive import InfeasibleError, design_requirements
from aeroforge.errors import SpecError
from aeroforge.mass import BASIS_BASELINE, require_mass_basis
from aeroforge.mini_file import minis_wh, read_mini, with_mini
from aeroforge.models import Adjust, Brief, Design, Requirements
from aeroforge.plain import explain
from aeroforge.resolve import bounds_of, resolve_controls

EXIT_OK, EXIT_CHECK_FAILED = 0, 1
BRIEF_FILE, REQUIREMENTS_FILE, CHECK_FILE = "brief.yaml", "requirements.json", "check.json"
DESIGN_FILE = "design.yaml"

Summary = dict[str, object]


def _validate_benchmarks(folder: Path) -> tuple[Summary, int]:
    """Predicted vs published for every benchmark under folder (P5). Errors are measured, not
    judged: the exit code is 0 whenever every benchmark runs."""
    from aeroforge.benchmarks import BenchmarkError, run  # heavy: not for a brief

    try:
        return {"cmd": "validate", "benchmarks_dir": str(folder), **run(folder)}, EXIT_OK
    except BenchmarkError as exc:
        raise SpecError(str(exc)) from exc


def validate_cmd(brief_path: Path) -> tuple[Summary, int]:
    """Exit 0 when the brief validates (BriefError otherwise). A directory is a benchmark set."""
    if brief_path.is_dir():
        return _validate_benchmarks(brief_path)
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
        carries = read_mini(brief_path.parent)
        if carries is not None:
            b = b.model_copy(update={"dock_wh": minis_wh(b, carries)})
        req = design_requirements(b)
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
        "mass_target_kg": round(req.mass_target_kg or req.mtow_kg, 4),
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


def requirements(path: Path) -> Requirements:
    """Validated requirements.json."""
    try:
        req = Requirements.model_validate_json(path.read_text(encoding="utf-8"))
        return with_mini(path.parent, req)
    except (OSError, ValidationError) as exc:
        raise SpecError(f"{path}: {exc}") from exc


def _folder_genome(
    folder: Path, finalist: str | None, base: Requirements
) -> tuple[np.ndarray, str, Requirements]:
    """Genome and requirements of a design dir (P1, `check D`): the finalist asked for, else the
    adopted genome.json, else the first of verified.json's `preferred` (the pick), read from
    finalists.json. A finalist `refine` repaired (P3) comes with its refined genome and its own
    requirements (battery Wh, cruise speed); any other with the dir's (`base`)."""
    from aeroforge.refined import finalist_inputs, read_refined
    from aeroforge.search_cli import FINALISTS_FILE, VERIFIED_FILE

    def load(name: str) -> dict:
        try:
            return json.loads((folder / name).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SpecError(f"{folder / name}: {exc} (run search and verify first)") from exc

    genome_file = folder / "genome.json"
    if finalist is None and genome_file.is_file():
        adopted = load("genome.json")
        own = adopted.get("requirements")
        req = with_mini(folder, Requirements.model_validate(own)) if own is not None else base
        return np.array(adopted["genome"], float), str(adopted["finalist"]), req
    fid = finalist or str(load(VERIFIED_FILE)["preferred"][0])
    rows = {f["id"]: f for f in load(FINALISTS_FILE)["finalists"]}
    if fid not in rows:
        raise SpecError(f"{folder / FINALISTS_FILE}: no finalist {fid!r} (ids: {sorted(rows)})")
    genome, req, _ = finalist_inputs(read_refined(folder), rows[fid], base)
    return genome, fid, req


def check_file(mass_basis: str, in_dir: bool) -> str:
    """Name of the report `check` writes (P1): a design.yaml at the baseline keeps the 1.0
    check.json; a design dir, or any own-mass check, writes check_<basis>.json so the delivered
    check.json is never replaced by another basis."""
    return CHECK_FILE if mass_basis == BASIS_BASELINE and not in_dir else f"check_{mass_basis}.json"


def check_genome(
    spec_path: Path, finalist: str | None, req: Requirements, b: Brief
) -> tuple[np.ndarray, str | None, Requirements]:
    """(genome, finalist id or None, requirements) that `check` judges, after a decode that
    proves it valid."""
    from aeroforge.genome import DecodeError, decode
    from aeroforge.reference import ReferenceError

    try:
        if spec_path.is_dir():
            genome, fid, req = _folder_genome(spec_path, finalist, req)
        else:
            genome, fid = _design_genome(spec_path), None
        decode(genome, req, Adjust(bounds=bounds_of(b)))
    except (ReferenceError, DecodeError) as exc:
        raise SpecError(f"{spec_path}: {exc}") from exc
    return genome, fid, req


def check_cmd(
    spec_path: Path, tier: int, mass_basis: str = BASIS_BASELINE, finalist: str | None = None
) -> tuple[Summary, int]:
    """Check the design in design.yaml against brief.yaml + requirements.json beside it, or (a
    design dir) the adopted design or the verified pick of that dir. mass_basis "baseline" judges
    it at the derived MTOW, "own" (P1) at its component mass sum (see check_file for the name)."""
    try:
        require_mass_basis(mass_basis)
    except ValueError as exc:
        raise SpecError(f"--mass-basis: {exc}") from exc
    in_dir = spec_path.is_dir()
    folder = spec_path if in_dir else spec_path.parent
    b = load_brief(folder / BRIEF_FILE)
    from aeroforge.aero import AeroError
    from aeroforge.cg_rule import evaluate_placed
    from aeroforge.checks import evaluate

    req = requirements(folder / REQUIREMENTS_FILE)
    genome, fid, req = check_genome(spec_path, finalist, req, b)
    try:
        if in_dir and tier == 2:  # the design verify delivers: CG rule on
            _, report = evaluate_placed(genome, b, req, mass_basis)
        else:
            _, report = evaluate(genome, b, req, tier, mass_basis, size_spars=True)
    except AeroError as exc:
        return {
            "cmd": "check",
            "tier": tier,
            "feasible": False,
            "error": str(exc),
        }, EXIT_CHECK_FAILED
    out = folder / check_file(mass_basis, in_dir)
    out.write_text(json.dumps(report.model_dump(), indent=1), encoding="utf-8", newline="\n")
    summary: Summary = {
        "cmd": "check",
        "tier": tier,
        "feasible": report.feasible,
        "violation": round(report.violation, 4),
        "passable": report.passable,
        "failed": [c.id for c in report.checks if not c.passed],
        "margins": {c.id: round(c.margin, 4) for c in report.checks},
        "check": str(out),
        "mass_basis": mass_basis,
    }
    if fid is not None:
        summary["finalist"] = fid
    return summary, EXIT_OK if report.feasible else EXIT_CHECK_FAILED

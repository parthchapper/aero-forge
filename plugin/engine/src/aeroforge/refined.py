"""refined.json (P3): what `refine` wrote for a design dir, and how the later commands read it.

Light on purpose (no aero or CAD imports): verify, check, build and report all read it. A refined
finalist carries its own requirements (battery Wh and cruise speed are requirement values, not
genes) next to its refined genome."""

import json
from pathlib import Path

import numpy as np

from aeroforge.errors import SpecError
from aeroforge.models import Requirements

REFINED_FILE = "refined.json"
REFINED_BASIS = "own"  # refine judges a finalist at its own component mass (P1 decision A1)


def read_refined(folder: Path) -> dict[str, dict]:
    """The refined finalists of a design dir by id; empty when `refine` has not run."""
    path = folder / REFINED_FILE
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return {row["id"]: row for row in payload["finalists"]}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SpecError(f"{path}: {exc} (run refine again)") from exc


def finalist_inputs(
    refined: dict[str, dict], entry: dict, base: Requirements
) -> tuple[np.ndarray, Requirements, str | None]:
    """(genome, requirements, refine status) a finalists.json entry is judged with: its refined
    genome and requirements when `refine` ran on it (status named), else its own genome and the
    dir's requirements (status None). A refined row made from another genome than the entry's
    (a later search) is stale: SpecError."""
    row = refined.get(entry["id"])
    if row is None:
        return np.array(entry["genome"], float), base, None
    if row["original_genome"] != entry["genome"]:
        raise SpecError(
            f"{REFINED_FILE}: {entry['id']} was refined from another genome than finalists.json"
            " now holds (search ran again): run refine again"
        )
    req = Requirements.model_validate(row["requirements"])
    if base.carries is not None:
        req = req.model_copy(update={"carries": base.carries})
    return np.array(row["genome"], float), req, str(row["status"])

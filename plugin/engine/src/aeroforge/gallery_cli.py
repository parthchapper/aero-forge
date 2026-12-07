"""Gallery and tune-style commands (CAD, render and style fitting: slow imports)."""

import logging
from pathlib import Path

import numpy as np
import yaml
from pydantic import ValidationError

from aeroforge.brief import BRIEFS, brief_requirements
from aeroforge.constants import number
from aeroforge.errors import GeometryError, InputError, MeshError
from aeroforge.finish import fin_capped
from aeroforge.gallery import Tile, gallery_html
from aeroforge.genetable import pin_choice
from aeroforge.genome import DecodeError, decode, random_genomes
from aeroforge.geom import build_parts, exact_volumes_m3
from aeroforge.mesh import tessellate
from aeroforge.models import Requirements
from aeroforge.render import render_png
from aeroforge.style import (
    FEATURES,
    NUISANCE,
    StyleModel,
    features,
    fin_terms,
    packaged_model,
    scores,
)
from aeroforge.tune import (
    Marks,
    deployed,
    fit_logistic,
    gate_good_in_top,
    kfold_accuracy,
    labelled,
    model_table,
    no_push,
    top_and_random,
)

STYLE_HEADER = (
    "# Style model: score = sigmoid(sum(weight * (f - mean) / std) + bias)."
    " Written by `aeroforge tune-style`.\n"
)

log = logging.getLogger("aeroforge")


def _tile(
    index: int, genome: np.ndarray, req: Requirements, tiles_dir: Path, score: float | None
) -> Tile:
    """Decode, build, render one genome; a failure becomes a tile with the reason."""
    tile_id = f"g{index:03d}"
    try:
        design = decode(genome, req)
        meshes = tessellate(build_parts(design), exact_volumes_m3(design))
    except (DecodeError, GeometryError, MeshError) as exc:
        log.warning("%s failed: %s", tile_id, exc)
        err = f"{type(exc).__name__}: {exc}"
        return Tile(tile_id, tuple(map(float, genome)), None, None, err, score)
    px = int(number("gallery_tile_px"))
    paths = []
    for view in ("iso", "top"):
        name = f"{tile_id}_{view}.png"
        (tiles_dir / name).write_bytes(render_png(meshes, view, px))
        paths.append(f"{tiles_dir.name}/{name}")
    log.info("%s rendered (%d parts)", tile_id, len(meshes))
    return Tile(tile_id, tuple(map(float, genome)), paths[0], paths[1], None, score)


def _style_scores(genomes: np.ndarray, req: Requirements, model: StyleModel) -> np.ndarray:
    """Style score per genome; a genome that fails to decode scores -inf."""
    out = np.full(len(genomes), -np.inf)
    for i, g in enumerate(genomes):
        try:
            out[i] = scores(model, features(decode(g, req))[None, :])[0]
        except DecodeError as exc:
            log.warning("pool genome %d failed to decode: %s", i, exc)
    return out


def _pinned(genomes: np.ndarray, pins: dict[str, str]) -> np.ndarray:
    """genomes with each choice gene in pins set to its label; airfoil_facets=faceted cycles the
    counts 3..8 over the rows."""
    out = genomes
    for gene, label in pins.items():
        if (gene, label) == ("airfoil_facets", "faceted"):
            out = np.array(
                [pin_choice(r[None, :], gene, str(3 + i % 6))[0] for i, r in enumerate(out)]
            )
        else:
            out = pin_choice(out, gene, label)
    return out


def _picks(
    n: int, seed: int, req: Requirements, top_by_style: bool, pins: dict[str, str] | None = None
) -> tuple[np.ndarray, list[float | None]]:
    """Genomes to render and their style scores (None for a plain random gallery); pins sets
    those choice genes of every drawn genome."""
    rng = np.random.default_rng(seed)

    def draw(count: int) -> np.ndarray:
        return _pinned(random_genomes(rng, count), pins or {})

    if not top_by_style:
        return draw(n), [None] * n
    pool = draw(int(number("style_pool_size")))
    pool_scores = _style_scores(pool, req, packaged_model())
    decoded = np.isfinite(pool_scores)
    pool, pool_scores = pool[decoded], pool_scores[decoded]
    rows = top_and_random(pool_scores, n, rng)
    return pool[rows], [float(s) for s in pool_scores[rows]]


def gallery_cmd(
    n: int, seed: int, out: Path, brief: str, top_by_style: bool, pins: dict[str, str]
) -> dict[str, object]:
    """Render n genomes into out/gallery.html."""
    tiles_dir = out / "tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)
    req = brief_requirements(brief)
    genomes, tile_scores = _picks(n, seed, req, top_by_style, pins)
    tiles = [
        _tile(i, g, req, tiles_dir, s)
        for i, (g, s) in enumerate(zip(genomes, tile_scores, strict=True))
    ]
    page = out / "gallery.html"
    page.write_text(gallery_html(tiles, seed, brief), encoding="utf-8")
    failed = [t.tile_id for t in tiles if t.error is not None]
    return {
        "cmd": "gallery",
        "seed": seed,
        "brief": brief,
        "n": n,
        "top_by_style": top_by_style,
        "pins": pins,
        "built": n - len(failed),
        "failed": failed,
        "gallery": str(page),
    }


def _load_marks(path: Path) -> Marks:
    """Validated marks.json."""
    try:
        return Marks.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as exc:
        raise InputError(f"{path}: {exc}") from exc


def _rows(
    sets: list[tuple[Marks, list[str]]],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """Feature + fin nuisance rows, labels (good 1), genome groups, stale marks dropped.

    A mark made before the fin cap on a design whose fin the cap now shrinks judged a shape that
    no longer exists, so it is dropped.
    """
    x, y, groups, group_of, stale = [], [], [], {}, 0
    for marks, briefs in sets:
        for brief in briefs:
            req = brief_requirements(brief)
            for it in labelled(marks):
                try:
                    d = decode(np.array(it.genome), req)
                except DecodeError as exc:
                    log.warning("%s (%s) skipped: %s", it.id, brief, exc)
                    continue
                if not marks.fin_cap and fin_capped(d):
                    stale += 1
                    continue
                x.append(np.concatenate([features(d), fin_terms(d)]))
                y.append(1.0 if it.mark == "good" else 0.0)
                groups.append(group_of.setdefault(it.genome, len(group_of)))
    x_arr = np.array(x).reshape(-1, len(FEATURES) + len(NUISANCE))
    return x_arr, np.array(y), np.array(groups), stale


def tune_cmd(paths: list[Path], briefs: list[str] | None, out: Path) -> dict[str, object]:
    """Fit style.yaml to marks; summary has k-fold accuracy and the majority baseline."""
    sets = []
    for path in paths:
        marks = _load_marks(path)
        use = [marks.brief] if marks.brief else (briefs or [])
        if not use or any(b not in BRIEFS for b in use):
            raise InputError(f"{path}: brief {marks.brief!r} unknown; pass --brief {BRIEFS}")
        sets.append((marks, use))
    x, y, groups, stale = _rows(sets)
    l2 = number("style_l2")
    full = fit_logistic(x, y, l2)
    model = no_push(deployed(full, len(FEATURES)))
    rng = np.random.default_rng(int(number("style_fold_seed")))
    acc = kfold_accuracy(x, y, groups, int(number("style_k_folds")), l2, rng)
    source = f"tune-style on {', '.join(p.name for p in paths)}; briefs {briefs or 'from files'}"
    out.write_text(
        STYLE_HEADER + yaml.safe_dump(model_table(model, source), sort_keys=False),
        encoding="utf-8",
        newline="\n",
    )
    top_n = int(number("style_gate_top_n"))
    return {
        "cmd": "tune-style",
        "rows": len(y),
        "stale_marks_dropped": stale,
        "genomes": len(np.unique(groups)),
        "good": int(y.sum()),
        "bad": int(len(y) - y.sum()),
        "kfold_accuracy": round(acc, 4),
        "majority_baseline": round(float(max(y.mean(), 1.0 - y.mean())), 4),
        "train_accuracy": round(
            float(np.mean((scores(model, x[:, : len(FEATURES)]) >= 0.5) == (y == 1))), 4
        ),
        "nuisance_weights": {
            n: round(float(w), 4)
            for n, w in zip(NUISANCE, full.weights[len(FEATURES) :], strict=True)
        },
        "weights": {n: round(float(w), 4) for n, w in zip(FEATURES, model.weights, strict=True)},
        f"good_in_top_{top_n}": {
            str(p): gate_good_in_top(m, top_n) for p, (m, _) in zip(paths, sets, strict=True)
        },
        "style": str(out),
    }

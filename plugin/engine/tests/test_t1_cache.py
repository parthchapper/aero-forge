"""Plan 4, T1: the decoded designs the tests share equal a fresh decode, and a changed constant or
source file decodes them again."""

from pathlib import Path

import decode_cache
import numpy as np
import pytest
from conftest import shared_sets, u2_random_genomes
from decode_cache import cached_decode, data_files, decode_sources, file_key, set_key, trim

from aeroforge.brief import brief_requirements
from aeroforge.genetable import pin_choice
from aeroforge.genome import decode
from aeroforge.models import Requirements

ROWS = 32  # enough for the worker pool, as when a full set is decoded


def _u2_set() -> tuple[np.ndarray, Requirements]:
    genomes = pin_choice(u2_random_genomes(20261112, 100), "body_style", "faceted")
    return genomes, brief_requirements("stub")


@pytest.mark.slow
@pytest.mark.parametrize("name", [*shared_sets(), "u2"])
def test_a_cached_design_equals_a_fresh_decode(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Made and read on this machine: another processor may round the last digit differently, and
    the cloud's shared sets come from another one."""
    monkeypatch.setenv("AEROFORGE_TEST_CACHE", str(tmp_path))
    genomes, req = _u2_set() if name == "u2" else shared_sets()[name]
    rows = genomes[np.linspace(0, len(genomes) - 1, ROWS).astype(int)]
    fresh = [decode(g, req) for g in rows]
    assert cached_decode(rows, req) == fresh  # decoded by the workers and saved
    assert cached_decode(rows, req) == fresh  # read back


def test_the_cache_is_read_back_and_the_second_read_decodes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, req: Requirements
) -> None:
    monkeypatch.setenv("AEROFORGE_TEST_CACHE", str(tmp_path))
    genomes = shared_sets()["designs"][0][:2]
    first = cached_decode(genomes, req)
    monkeypatch.setattr(decode_cache, "decode_all", lambda *_a: pytest.fail("decoded again"))
    assert cached_decode(genomes, req) == first


def test_changing_one_constant_or_one_source_line_changes_the_key(tmp_path: Path) -> None:
    files = [*decode_sources(), *data_files()]
    names = {p.name for p in files}
    assert {"genome.py", "models.py", "constants.py", "constants.yaml", "genes.yaml"} <= names
    key = file_key(files)
    for name, old, new in (
        ("constants.yaml", "s_min: {value: 0.6", "s_min: {value: 0.61"),
        ("genome.py", "def decode(", "def  decode("),
    ):
        path = next(p for p in files if p.name == name)
        text = path.read_text(encoding="utf-8")
        assert old in text
        copy = tmp_path / name
        copy.write_text(text.replace(old, new), encoding="utf-8")
        assert file_key([copy if p == path else p for p in files]) != key
        copy.write_text(text, encoding="utf-8", newline="\r\n")  # line endings do not count
        assert file_key([copy if p == path else p for p in files]) == key


def test_the_set_key_follows_the_genomes_the_brief_and_the_bounds(req: Requirements) -> None:
    genomes = shared_sets()["designs"][0][:3]
    keys = {
        set_key(genomes, req),
        set_key(genomes[:2], req),
        set_key(genomes, brief_requirements("small_boxes")),
        set_key(genomes, req, "bounds"),
    }
    assert len(keys) == 4


def test_only_the_newest_keys_stay(tmp_path: Path) -> None:
    import os

    for k in range(7):
        (tmp_path / f"k{k}").mkdir()
        os.utime(tmp_path / f"k{k}", (1000 + k, 1000 + k))
    trim(tmp_path)
    assert sorted(d.name for d in tmp_path.iterdir()) == ["k2", "k3", "k4", "k5", "k6"]

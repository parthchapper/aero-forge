"""Designs decoded once and shared by the tests (plan 4, T1).

The shared populations (up to 1,000 random designs) take minutes to decode. They are kept in
`~/.aero-forge/test_cache/<code key>/<set key>.pkl`: the code key hashes every data table and every
source file `genome.py` imports, directly or not; the set key hashes the genomes, the brief's
requirements and the bounds. Any change to either decodes again. The five newest code keys stay.

    python tests/decode_cache.py --key      print the code key (the cloud caches under it)
    python tests/decode_cache.py --build    decode every shared set that is missing
    python tests/decode_cache.py --trim     keep only this code key's files"""

import ast
import functools
import hashlib
import os
import pickle
import platform
import shutil
import sys
from pathlib import Path

import numpy as np

SRC = Path(__file__).resolve().parents[1] / "src" / "aeroforge"
PYPROJECT = SRC.parents[1] / "pyproject.toml"
ROOT_MODULE = "genome"
KEEP_KEYS = 5
CHUNK = 8


def cache_root() -> Path:
    """The cache folder (AEROFORGE_TEST_CACHE moves it: the cache's own tests use a temp one)."""
    override = os.environ.get("AEROFORGE_TEST_CACHE")
    return Path(override) if override else Path.home() / ".aero-forge" / "test_cache"


def imported_modules(path: Path) -> set[str]:
    """Names of the aeroforge modules a source file imports anywhere, functions included."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names |= {f"{node.module}.{a.name}" for a in node.names}
    parts = {n.split(".")[1] for n in names if n.startswith("aeroforge.")}
    return {p for p in parts if (SRC / f"{p}.py").is_file()}


def decode_sources(root: str = ROOT_MODULE) -> list[Path]:
    """Every engine source file the root module reaches through imports, sorted by name."""
    seen: set[str] = set()
    todo = {root, "__init__"}
    while todo:
        name = todo.pop()
        seen.add(name)
        todo |= imported_modules(SRC / f"{name}.py") - seen
    return [SRC / f"{n}.py" for n in sorted(seen)]


def data_files() -> list[Path]:
    """Every data table and airfoil file, sorted."""
    return sorted(p for p in (SRC / "data").rglob("*") if p.is_file() and p.suffix != ".pyc")


def file_key(files: list[Path]) -> str:
    """Hash of the names and contents of the files (line endings do not count), the platform and
    the Python version: a decode is only reused on the kind of machine that made it."""
    h = hashlib.sha256(f"{sys.platform} {platform.machine()} {sys.version_info[:2]}".encode())
    for path in files:
        h.update(path.name.encode() + b"\0")
        h.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:20]


@functools.cache
def code_key() -> str:
    """The code key of this checkout."""
    return file_key([*decode_sources(), *data_files(), PYPROJECT])


def set_key(genomes: np.ndarray, req: object, bounds: object = None) -> str:
    """Hash of one population: its genomes, the requirements and the bounds."""
    h = hashlib.sha256(repr(genomes.shape).encode() + np.ascontiguousarray(genomes).tobytes())
    h.update(req.model_dump_json().encode())  # type: ignore[attr-defined]
    h.update(repr(bounds).encode())
    return h.hexdigest()[:20]


def _decode_one(genome: np.ndarray, req: object, bounds: object) -> object:
    from aeroforge.genome import decode
    from aeroforge.models import Adjust

    if bounds is None:
        return decode(genome, req)  # type: ignore[arg-type]
    return decode(genome, req, Adjust(bounds=bounds))  # type: ignore[arg-type]


def decode_all(genomes: np.ndarray, req: object, bounds: object = None) -> list:
    """Decode the rows in order, on the worker pool when there are enough of them."""
    from aeroforge.workers import worker_pool

    fn = functools.partial(_decode_one, req=req, bounds=bounds)
    if len(genomes) < 4 * CHUNK:
        return [fn(g) for g in genomes]
    cores = os.cpu_count() or 2
    workers = cores if os.environ.get("CI") else min(16, max(1, cores - 2))
    with worker_pool(workers) as pool:
        return list(pool.map(fn, genomes, chunksize=CHUNK))


def trim(root: Path, keep: int = KEEP_KEYS) -> None:
    """Delete the oldest code keys, so that `keep` stay."""
    dirs = sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: -d.stat().st_mtime)
    for old in dirs[keep:]:
        shutil.rmtree(old, ignore_errors=True)


def cached_decode(genomes: np.ndarray, req: object, bounds: object = None) -> list:
    """The decoded designs of a population, from the cache or decoded now and saved."""
    folder = cache_root() / code_key()
    path = folder / f"{set_key(genomes, req, bounds)}.pkl"
    if path.is_file():
        with path.open("rb") as f:
            return pickle.load(f)
    designs = decode_all(genomes, req, bounds)
    folder.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(f".{os.getpid()}.part")  # two test processes may decode the same set
    part.write_bytes(pickle.dumps(designs, protocol=pickle.HIGHEST_PROTOCOL))
    part.replace(path)
    os.utime(folder)
    trim(cache_root())
    return designs


def build() -> None:
    """Decode every set the shared fixtures hand out."""
    import conftest

    for name, (genomes, req) in conftest.shared_sets().items():
        print(f"{name}: {len(cached_decode(genomes, req))} designs", flush=True)


def main() -> int:
    if "--key" in sys.argv:
        print(code_key())
    if "--build" in sys.argv:
        build()
    if "--trim" in sys.argv and cache_root().is_dir():
        for d in cache_root().iterdir():
            if d.is_dir() and d.name != code_key():
                shutil.rmtree(d, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())

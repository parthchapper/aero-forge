"""Turns a case written by make_case.py into the inviscid one of PROTOCOL.md step 3.

usage: python euler.py <case dir>
Laminar, nu 1e-12, slip on the airplane. Everything else (schemes, relaxation, forces) stays.
"""

import re
import sys
from pathlib import Path


def sub(path: Path, pattern: str, repl: str) -> None:
    text, n = re.subn(pattern, repl, path.read_text(), flags=re.S)
    if n != 1:
        raise SystemExit(f"{path}: {n} matches for {pattern!r}")
    path.write_text(text, encoding="utf-8", newline="\n")


def main(case: str) -> None:
    d = Path(case)
    for name in ("momentumTransport", "turbulenceProperties"):
        sub(d / f"constant/{name}", r"simulationType RAS;\s*RAS \{[^}]*\}", "simulationType laminar;")
    sub(d / "constant/transportProperties", r"nu \[0 2 -1 0 0 0 0\] [\d.e+-]+;",
        "nu [0 2 -1 0 0 0 0] 1e-12;")
    sub(d / "0.orig/U", r"type noSlip;", "type slip;")
    print("inviscid:", case)


if __name__ == "__main__":
    main(sys.argv[1])

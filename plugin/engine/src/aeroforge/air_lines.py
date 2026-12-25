"""One air line of the wind tunnel page (plan 4 T1): fewer points, its sharpest turn, and the points
it is checked at."""

import itertools

import numpy as np

CHECK_M = 0.0015  # a line is checked against the aircraft at least this often


def tidy(line: np.ndarray, tol: float = 0.0004, speed_tol: float = 0.012) -> np.ndarray | None:
    """Smooth a line a little, then drop points a straight piece can stand in for."""
    if len(line) < 12:
        return None
    pad = np.pad(line, ((2, 2), (0, 0)), mode="edge")
    smooth = np.zeros_like(line)
    for i, w in enumerate((0.1, 0.2, 0.4, 0.2, 0.1)):
        smooth += w * pad[i : i + len(line)]
    smooth[[0, -1]] = line[[0, -1]]
    q = smooth * [1, 1, 1, tol / speed_tol]
    keep, stack = np.zeros(len(q), bool), [(0, len(q) - 1)]
    keep[[0, -1]] = True
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        d = q[j] - q[i]
        t = np.clip(((q[i + 1 : j] - q[i]) @ d) / max(d @ d, 1e-18), 0, 1)
        gap = np.linalg.norm(q[i + 1 : j] - q[i] - t[:, None] * d, axis=1)
        k = int(gap.argmax())
        if gap[k] > tol or j - i > 14:
            k = k + i + 1 if gap[k] > tol else (i + j) // 2
            keep[k] = True
            stack += [(i, k), (k, j)]
    return smooth[keep]


def sharpest(line: np.ndarray) -> float:
    """Largest turn between two pieces of a line [deg]."""
    d = np.diff(line[:, :3], axis=0)
    n = np.linalg.norm(d, axis=1)
    d = d[n > 1e-7] / n[n > 1e-7][:, None]
    return float(np.degrees(np.arccos(np.clip((d[:-1] * d[1:]).sum(1), -1, 1))).max())


def between(line: np.ndarray, gap: float = CHECK_M) -> np.ndarray:
    """Points of the drawn line (straight between its points), at most `gap` apart."""
    p = line[:, :3]
    out = [p[-1:]]
    for a, b in itertools.pairwise(p):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / gap)))
        out.append(a + (b - a) * np.linspace(0, 1, n, endpoint=False)[:, None])
    return np.vstack(out)

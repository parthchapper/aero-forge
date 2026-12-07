"""Exact, faster stand-ins for np.cross on (..., 3) arrays and np.roll(a, -1, axis=0).

Same floating-point operations in the same order as numpy's, so results are bit-identical;
numpy's general versions spend most of their time normalising axes, and a decode calls them
millions of times."""

import numpy as np


def cross3(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Cross product of (..., 3) arrays (a1 b2 - a2 b1, a2 b0 - a0 b2, a0 b1 - a1 b0)."""
    a, b = np.asarray(a), np.asarray(b)
    out = np.empty(np.broadcast_shapes(a.shape, b.shape), dtype=np.result_type(a, b))
    out[..., 0] = a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1]
    out[..., 1] = a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2]
    out[..., 2] = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
    return out


def next_row(a: np.ndarray) -> np.ndarray:
    """The rows of a moved up one place, the first at the end (np.roll(a, -1, axis=0))."""
    return np.concatenate((a[1:], a[:1]))

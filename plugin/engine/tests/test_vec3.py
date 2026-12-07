"""vec3: the faster cross product and row roll are bit-identical to numpy's (speed step)."""

import numpy as np
import pytest

from aeroforge.vec3 import cross3, next_row


@pytest.mark.parametrize("shape", [(3,), (1, 3), (17, 3), (4, 5, 3)])
def test_cross3_is_bit_identical_to_np_cross(shape: tuple[int, ...]) -> None:
    rng = np.random.default_rng(3)
    a, b = rng.normal(size=shape) * 1e3, rng.normal(size=shape) * 1e-3
    assert np.array_equal(cross3(a, b), np.cross(a, b))


def test_cross3_broadcasts_like_np_cross() -> None:
    rng = np.random.default_rng(4)
    a, b = rng.normal(size=(9, 3)), rng.normal(size=3)
    assert np.array_equal(cross3(a, b), np.cross(a, b))


def test_next_row_is_np_roll_by_minus_one() -> None:
    a = np.random.default_rng(5).normal(size=(11, 2))
    assert np.array_equal(next_row(a), np.roll(a, -1, axis=0))
    assert np.array_equal(next_row(a[:1]), np.roll(a[:1], -1, axis=0))

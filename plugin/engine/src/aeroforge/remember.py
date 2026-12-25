"""Results a check asks for more than once (plan 4 T3). One check decodes and samples the same
design again and again while it balances it. A few results are kept, keyed on every input that goes
in: the answer is the object the first call made, so no result changes by a bit."""

from collections import OrderedDict
from collections.abc import Callable, Hashable
from threading import Lock
from typing import Generic, TypeVar

T = TypeVar("T")
_ALL: list["Recent"] = []


class Recent(Generic[T]):
    """The last `size` results by key. Safe when a timed-out check still runs in its thread."""

    def __init__(self, size: int) -> None:
        self.size, self.kept, self.lock = size, OrderedDict[Hashable, T](), Lock()
        self.hits = self.misses = 0
        _ALL.append(self)

    def get(self, key: Hashable, make: Callable[[], T]) -> T:
        """The kept result of key, else make() (a call that raises keeps nothing)."""
        with self.lock:
            if key in self.kept:
                self.kept.move_to_end(key)
                self.hits += 1
                return self.kept[key]
            self.misses += 1
        value = make()
        with self.lock:
            self.kept[key] = value
            while len(self.kept) > self.size:
                self.kept.popitem(last=False)
        return value


def forget_all() -> None:
    """Drop everything kept (tests that change a constant)."""
    for r in _ALL:
        with r.lock:
            r.kept.clear()

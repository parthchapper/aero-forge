"""aero-forge engine: brief in, checked fixed-wing UAV concept out."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("aeroforge")
except PackageNotFoundError:  # run from a source tree that was never installed
    __version__ = "0.0.0"

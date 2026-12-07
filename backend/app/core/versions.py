"""Versions of the libraries that affect numerical results."""

from functools import lru_cache
from importlib.metadata import version

TRACKED_PACKAGES = ("numpy", "scipy", "pandas", "scikit-learn", "umap-learn", "numba")


@lru_cache
def library_versions() -> dict[str, str]:
    return {name: version(name) for name in TRACKED_PACKAGES}

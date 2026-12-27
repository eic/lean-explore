"""The registry option that indexes only the part of a package that others use.

How the modules are found is in :mod:`lean_explore.extract.source.usage`.
"""

from dataclasses import dataclass

MAX_USING_PACKAGES = 16
"""Packages one ``used_by`` may name."""


@dataclass(frozen=True)
class UsedBy:
    """Which modules of a package the packages that use it make it index.

    Attributes:
        packages: Registry names of the packages whose imports are followed.
        min_importers: How many of the modules they import themselves must
            import a further module for it to be taken.
        transitive: Count an import through other modules of the package as
            well as one that a module states itself.
    """

    packages: tuple[str, ...]
    min_importers: int = 1
    transitive: bool = True

"""Record the declaration names that more than one package declares.

A declaration name is stored once, for the curated package read first that
declares it. The other package's declaration is then not in the index, and
a search cannot say so. The list written here does: for each such name, the
module whose declaration was left out and the module whose was kept. Two
modules that declare one name can also not be imported together, so the
list names pairs of modules to keep apart, and copies of one library that
another carries.

Only curated packages are listed. Which of two found packages has a name
depends on earlier runs (see :mod:`lean_explore.extract.ownership`).
"""

import json
import logging
from collections.abc import Iterable, MutableMapping
from dataclasses import asdict, dataclass
from pathlib import Path

from lean_explore.extract.types import Declaration

logger = logging.getLogger(__name__)

CLASHES_FILENAME = "name_clashes.json"
"""File of the list, next to the database of an extraction."""


@dataclass(frozen=True, order=True)
class NameClash:
    """A declaration that was left out because its name was taken.

    Attributes:
        name: The declaration name both packages have.
        package: Registry name of the package whose declaration was left out.
        module: The module of that declaration.
        kept_package: Registry name of the package whose declaration is stored.
        kept_module: The module of the stored declaration.
    """

    name: str
    package: str
    module: str
    kept_package: str
    kept_module: str


def note_clashes(
    package: str,
    declarations: Iterable[Declaration],
    owners: MutableMapping[str, tuple[str, str]],
) -> list[NameClash]:
    """Find the names of a package that an earlier package has, and add the rest.

    Args:
        package: Registry name of the package just read.
        declarations: Its declarations.
        owners: The package and module that has each name so far; the names
            that are new with this package are added.

    Returns:
        One entry for each declaration whose name another package has.
    """
    clashes = []
    for declaration in declarations:
        kept = owners.setdefault(declaration.name, (package, declaration.module))
        if kept[0] != package:
            clashes.append(
                NameClash(declaration.name, package, declaration.module, *kept)
            )
    return clashes


def write_clashes(directory: Path, clashes: Iterable[NameClash]) -> Path:
    """Write the list next to an extraction's database, sorted by name.

    The file is written when there is nothing to list too, so that a reader
    can tell "none" from a builder that does not write it.

    Args:
        directory: Directory of the extraction.
        clashes: The declarations that were left out.

    Returns:
        The file written.
    """
    listed = sorted(clashes)
    path = directory / CLASHES_FILENAME
    document = {"version": 1, "clashes": [asdict(clash) for clash in listed]}
    path.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    logger.info(
        "Listed %d declarations left out for their name in %s", len(listed), path
    )
    return path

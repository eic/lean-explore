"""Find the modules of a package that other packages use.

A library can be far larger than the part of it that a project builds on.
A registry entry with ``used_by`` indexes only that part: the modules that
the named packages import, and the modules those import in turn. It is
worked out from the ``import`` lines of the sources, so nothing is built.

With ``D`` the modules of the library that a file of the named packages
imports itself, the modules taken are ``D`` and every module that at least
``min_importers`` modules of ``D`` import: through other modules of the
library too if ``transitive`` is set, and themselves otherwise.
"""

import logging
import re
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping
from pathlib import Path

from lean_explore.extract.packages.used_by import UsedBy
from lean_explore.extract.source.files import lean_files

logger = logging.getLogger(__name__)

_IMPORT = re.compile(
    r"^(?:(?:public|private|meta)\s+)*import\s+(?:all\s+)?([^\s]+)", re.MULTILINE
)


def imported_modules(text: str) -> set[str]:
    """The modules that the ``import`` lines of a Lean file name.

    A line of a comment that reads as an import is taken as one too, which
    can only add a module.
    """
    return set(_IMPORT.findall(text))


def module_name(path: Path, source_root: Path) -> str:
    """The module that a file below the directory modules are counted from is."""
    return ".".join(path.relative_to(source_root).with_suffix("").parts)


def read_imports(paths: Iterable[Path], source_root: Path) -> dict[str, set[str]]:
    """Read what each of a package's files imports, by module name."""
    return {
        module_name(path, source_root): imported_modules(
            path.read_text(encoding="utf-8", errors="replace")
        )
        for path in paths
    }


def _reachable(start: str, imports: Mapping[str, Collection[str]]) -> set[str]:
    """The modules of the package that a module imports, itself included."""
    seen: set[str] = set()
    waiting = [start]
    while waiting:
        module = waiting.pop()
        if module in seen or module not in imports:
            continue
        seen.add(module)
        waiting.extend(imports[module])
    return seen


def used_modules(
    imports: Mapping[str, Collection[str]],
    imported_by_users: Collection[str],
    min_importers: int = 1,
    transitive: bool = True,
) -> frozenset[str]:
    """Select the modules of a package that its users build on.

    Args:
        imports: What each module of the package imports.
        imported_by_users: Modules that a file of a using package imports.
        min_importers: How many directly used modules must import a further
            module for it to be selected.
        transitive: Follow imports through other modules of the package.

    Returns:
        The directly used modules of the package, and the further ones that
        enough of them import.
    """
    direct = {module for module in imported_by_users if module in imports}
    importers: Counter[str] = Counter()
    for module in direct:
        if transitive:
            reached = _reachable(module, imports) - {module}
        else:
            reached = {name for name in imports[module] if name in imports}
        importers.update(reached)
    further = {module for module, count in importers.items() if count >= min_importers}
    return frozenset(direct | further)


def restricted_to_used(
    include_file: Callable[[str, str], bool],
    used_by: UsedBy,
    source_root: Path,
    repository_root: Path,
    user_files: Iterable[Path],
) -> Callable[[str, str], bool]:
    """Narrow a package's file predicate to the modules its users build on.

    Args:
        include_file: Predicate selecting the package's files.
        used_by: Whose imports are followed, and how far.
        source_root: Directory that the package's modules are counted from.
        repository_root: The package's checkout, which its files must be in.
        user_files: The Lean files of the packages that use it.

    Returns:
        A predicate that also requires the module to be a used one.
    """
    own = [
        path
        for path in lean_files(source_root, repository_root)
        if include_file(
            module_name(path, source_root), path.relative_to(source_root).as_posix()
        )
    ]
    imports = read_imports(own, source_root)
    wanted: set[str] = set()
    for path in user_files:
        wanted |= imported_modules(path.read_text(encoding="utf-8", errors="replace"))
    used = used_modules(imports, wanted, used_by.min_importers, used_by.transitive)
    logger.info(
        "%d of %d modules are used by %s",
        len(used),
        len(imports),
        ", ".join(used_by.packages),
    )
    return lambda module, path: module in used and include_file(module, path)

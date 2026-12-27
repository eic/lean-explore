"""Tests for restricting a package to the modules that other packages use."""

import pytest

from lean_explore.extract.packages.registry_entry import RegistryError, parse_package
from lean_explore.extract.packages.registry_file import to_package_config
from lean_explore.extract.packages.used_by import UsedBy
from lean_explore.extract.source.files import lean_files
from lean_explore.extract.source.usage import (
    imported_modules,
    restricted_to_used,
    used_modules,
)

# A, B and C are imported from outside. A -> E -> F, B -> E, B -> G, C -> F.
IMPORTS = {
    "L.A": {"L.E", "Mathlib.X"},
    "L.B": {"L.E", "L.G"},
    "L.C": {"L.F"},
    "L.E": {"L.F"},
    "L.F": set(),
    "L.G": set(),
    "L.Unused": {"L.A"},
}
DIRECT = {"L.A", "L.B", "L.C", "Other.Module"}


def test_import_lines_of_every_form_are_read():
    """Modifiers and `all` are skipped; other lines are not imports."""
    text = (
        "module\n\npublic import L.A\nimport all L.B\npublic meta import L.C\n"
        "import L.D -- why\n\n/-- important L.No -/\ndef x := 1\n  import L.Indented\n"
    )
    assert imported_modules(text) == {"L.A", "L.B", "L.C", "L.D"}


@pytest.mark.parametrize(
    ("min_importers", "transitive", "further"),
    [
        (1, True, {"L.E", "L.F", "L.G"}),
        (2, True, {"L.E", "L.F"}),
        (3, True, {"L.F"}),
        (4, True, set()),
        (1, False, {"L.E", "L.F", "L.G"}),
        (2, False, {"L.E"}),
    ],
)
def test_modules_that_enough_directly_used_modules_import_are_taken(
    min_importers, transitive, further
):
    """The directly used modules always are; a module nobody uses never is."""
    used = used_modules(IMPORTS, DIRECT, min_importers, transitive)
    assert used == {"L.A", "L.B", "L.C"} | further


def test_a_cycle_of_imports_ends():
    """Sources are not checked to compile, so a cycle must not hang the walk."""
    imports = {"L.A": {"L.B"}, "L.B": {"L.A"}}
    assert used_modules(imports, {"L.A"}) == {"L.A", "L.B"}


def test_the_file_predicate_is_narrowed_to_the_used_modules(tmp_path):
    """A used module is still subject to the package's own predicate."""
    library, user = tmp_path / "library", tmp_path / "user"
    for module, imports in IMPORTS.items():
        path = library / (module.replace(".", "/") + ".lean")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(f"import {name}\n" for name in sorted(imports)))
    (user / "P").mkdir(parents=True)
    (user / "P" / "Main.lean").write_text("import L.A\nimport Mathlib.Y\n")
    (user / "P" / "Other.lean").write_text("public import L.G\n")

    include = restricted_to_used(
        lambda module, path: module != "L.F",
        UsedBy(("p",)),
        library,
        library,
        lean_files(user),
    )
    taken = {module for module in IMPORTS if include(module, "")}
    assert taken == {"L.A", "L.E", "L.G"}


def _entry(**fields):
    return {"name": "lib", "repo": "https://github.com/a/b", "ref": "HEAD"} | {
        "licence": "MIT",
        **fields,
    }


def test_the_registry_option_is_read_with_its_defaults():
    """Only the packages have to be named."""
    package = parse_package(_entry(used_by={"packages": ["project"]}))
    assert package.used_by == UsedBy(("project",), 1, True)
    assert to_package_config(package).used_by == package.used_by
    assert parse_package(_entry()).used_by is None
    chosen = {"packages": ["a", "b"], "min_importers": 3, "transitive": False}
    assert parse_package(_entry(used_by=chosen)).used_by == UsedBy(("a", "b"), 3, False)


@pytest.mark.parametrize(
    "used_by",
    [
        "project",
        {},
        {"packages": []},
        {"packages": ["Not A Name"]},
        {"packages": ["p"], "min_importers": 0},
        {"packages": ["p"], "min_importers": True},
        {"packages": ["p"], "transitive": "yes"},
        {"packages": ["p"], "depth": 2},
    ],
)
def test_a_malformed_registry_option_is_refused(used_by):
    """A restriction that cannot be read must not become no restriction."""
    with pytest.raises(RegistryError):
        parse_package(_entry(used_by=used_by))

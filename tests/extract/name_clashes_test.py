"""Tests for listing the names that more than one package declares."""

import json

from lean_explore.extract.name_clashes import (
    CLASHES_FILENAME,
    NameClash,
    note_clashes,
    write_clashes,
)
from lean_explore.extract.types import Declaration


def _declaration(name, module):
    return Declaration(
        name=name,
        module=module,
        docstring=None,
        source_text="",
        source_link="",
        dependencies=None,
    )


def test_a_name_belongs_to_the_package_read_first():
    """A later package's declaration is listed with the one that was kept."""
    owners: dict[str, tuple[str, str]] = {}
    first = [_declaration("A.x", "First.A"), _declaration("A.y", "First.A")]
    assert note_clashes("first", first, owners) == []

    second = [_declaration("A.x", "Second.Copy"), _declaration("B.z", "Second.B")]
    assert note_clashes("second", second, owners) == [
        NameClash("A.x", "second", "Second.Copy", "first", "First.A")
    ]
    assert owners["B.z"] == ("second", "Second.B")
    third = [_declaration("B.z", "Third.B"), _declaration("A.x", "Third.A")]
    assert note_clashes("third", third, owners) == [
        NameClash("B.z", "third", "Third.B", "second", "Second.B"),
        NameClash("A.x", "third", "Third.A", "first", "First.A"),
    ]


def test_a_name_a_package_declares_twice_is_not_a_clash_of_packages():
    """Only another package's name is listed."""
    twice = [_declaration("A.x", "P.One"), _declaration("A.x", "P.Two")]
    assert note_clashes("p", twice, {}) == []


def test_the_list_is_written_sorted_and_also_when_empty(tmp_path):
    """An empty list is a statement, so the file is always there."""
    clashes = [
        NameClash("B.z", "third", "Third.B", "second", "Second.B"),
        NameClash("A.x", "second", "Second.Copy", "first", "First.A"),
    ]
    path = write_clashes(tmp_path, clashes)
    assert path == tmp_path / CLASHES_FILENAME
    document = json.loads(path.read_text())
    assert document["version"] == 1
    assert [clash["name"] for clash in document["clashes"]] == ["A.x", "B.z"]
    assert document["clashes"][0] == {
        "name": "A.x",
        "package": "second",
        "module": "Second.Copy",
        "kept_package": "first",
        "kept_module": "First.A",
    }
    assert json.loads(write_clashes(tmp_path, []).read_text())["clashes"] == []

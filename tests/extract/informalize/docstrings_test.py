"""Tests for describing declarations with their own docstrings."""

from lean_explore.extract.informalize import pipeline
from lean_explore.extract.informalize.docstrings import (
    docstring_fingerprint,
    is_docstring_fingerprint,
)
from lean_explore.extract.informalize.pipeline import informalize_declarations
from lean_explore.extract.update import update_declarations
from lean_explore.models import InformalizationInput
from tests.extract.builders import (
    FakeTextGenerator,
    create_database,
    describe,
    load_by_name,
    make_declaration,
)
from tests.extract.update_builders import parsed, stored, stored_names


def _no_model(monkeypatch) -> None:
    def fail(*arguments):
        raise AssertionError("no model should be created")

    monkeypatch.setattr(pipeline, "create_text_generator", fail)


async def test_docstring_becomes_the_description_without_a_model(
    tmp_path, previous_runs, monkeypatch
):
    """A documented declaration is described by its docstring; no model runs."""
    _no_model(monkeypatch)
    rows = [
        make_declaration("Documented", docstring="  The first one.\n"),
        make_declaration("Bare"),
        make_declaration("Blank", docstring="  \n"),
    ]
    engine = await create_database(tmp_path / "run" / "lean_explore.db", rows)

    await informalize_declarations(engine, provider="docstring")

    after = await load_by_name(engine)
    assert after["Documented"].informalization == "The first one."
    assert after["Bare"].informalization is None
    assert after["Blank"].informalization is None
    assert await stored_names(engine, InformalizationInput) == {"Documented"}
    await engine.dispose()


async def test_a_description_that_is_there_is_kept(tmp_path, previous_runs):
    """The provider fills in what is missing and replaces nothing."""
    rows = [make_declaration("A", docstring="Short.", informalization="By a model.")]
    engine = await create_database(tmp_path / "run" / "lean_explore.db", rows)

    await informalize_declarations(engine, provider="docstring")

    assert (await load_by_name(engine))["A"].informalization == "By a model."
    await engine.dispose()


async def test_a_model_describes_what_has_no_docstring(tmp_path, previous_runs):
    """A model provider run afterwards describes the rest and keeps the copies."""
    rows = [make_declaration("Documented", docstring="Said."), make_declaration("Bare")]
    engine = await create_database(tmp_path / "run" / "lean_explore.db", rows)
    await informalize_declarations(engine, provider="docstring")

    await informalize_declarations(engine, generator=FakeTextGenerator())

    after = await load_by_name(engine)
    assert after["Documented"].informalization == "Said."
    assert after["Bare"].informalization == describe("Bare")
    await engine.dispose()


async def test_update_keeps_a_copy_until_the_docstring_changes(
    tmp_path, previous_runs, sources
):
    """Only another docstring clears the copy; another proof or statement does not."""
    rows = [
        stored("Same", docstring="Kept.", embedding=[1.0, 2.0]),
        stored("Reworded", docstring="Before.", embedding=[3.0, 4.0]),
        stored("Restated", docstring="Stays.", embedding=[5.0, 6.0]),
    ]
    engine = await create_database(tmp_path / "run" / "lean_explore.db", rows)
    await informalize_declarations(engine, provider="docstring")
    sources["declarations"] = [
        parsed("Same", docstring="Kept."),
        parsed("Reworded", docstring="After."),
        parsed("Restated", docstring="Stays.", source_text="def Restated := 1"),
    ]

    await update_declarations(engine)

    after = await load_by_name(engine)
    assert after["Same"].informalization == "Kept."
    assert after["Same"].informalization_embedding == [1.0, 2.0]
    assert after["Reworded"].informalization is None
    assert after["Reworded"].informalization_embedding is None
    assert after["Restated"].informalization == "Stays."
    assert after["Restated"].informalization_embedding == [5.0, 6.0]
    assert await stored_names(engine, InformalizationInput) == {"Same", "Restated"}
    await engine.dispose()


def test_fingerprint_is_marked_and_ignores_surrounding_space():
    """The mark tells a copy from a prompt; trimming does not change the digest."""
    assert is_docstring_fingerprint(docstring_fingerprint("Text."))
    assert not is_docstring_fingerprint("0" * 64)
    assert docstring_fingerprint(" Text.\n") == docstring_fingerprint("Text.")
    assert docstring_fingerprint("Text.") != docstring_fingerprint("Other.")

"""Describe declarations with their own docstrings, without a model.

A package whose declarations are documented can be indexed without asking a
language model for descriptions: the docstring is the description. This is
the ``docstring`` provider of the informalize step. It sends nothing anywhere
and costs nothing, so it suits a build that runs unattended, such as one in
continuous integration.

A declaration without a docstring gets no description. It is still found by
name, and a later run with a model provider describes it, as that step fills
in whatever has no description.

The fingerprint stored with such a description is a digest of the docstring,
marked so that it is told apart from the fingerprint of a prompt. An update
clears the description when the docstring is no longer the one it was copied
from, and only then.
"""

import hashlib
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from lean_explore.extract.informalize.generation import (
    InformalizationResult,
    store_informalizations,
)
from lean_explore.extract.informalize.targets import DeclarationRow

logger = logging.getLogger(__name__)

PROVIDER = "docstring"
"""Name of the provider that copies docstrings."""

_MARK = "docstring:"


def description_of(docstring: str | None) -> str | None:
    """The description a docstring gives, or None when it says nothing."""
    text = (docstring or "").strip()
    return text or None


def docstring_fingerprint(docstring: str | None) -> str:
    """Fingerprint of a description that was copied from a docstring.

    Args:
        docstring: The docstring the description was copied from.

    Returns:
        A digest of the description the docstring gives, with a mark that no
        fingerprint of a prompt carries.
    """
    text = description_of(docstring) or ""
    return _MARK + hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_docstring_fingerprint(fingerprint: str) -> bool:
    """Whether a stored fingerprint is that of a copied docstring."""
    return fingerprint.startswith(_MARK)


async def describe_from_docstrings(
    session: AsyncSession, rows: list[DeclarationRow], commit_batch_size: int
) -> int:
    """Give each declaration that has a docstring that docstring as description.

    Args:
        session: Async database session for the search database.
        rows: Declarations without a description.
        commit_batch_size: Number of updates to batch before committing.

    Returns:
        Number of declarations described.
    """
    results = [
        InformalizationResult(
            declaration_id=row[0],
            declaration_name=row[1],
            informalization=description,
            fingerprint=docstring_fingerprint(row[4]),
        )
        for row in rows
        if (description := description_of(row[4])) is not None
    ]
    for start in range(0, len(results), commit_batch_size):
        await store_informalizations(
            session, results[start : start + commit_batch_size]
        )
    logger.info(
        "Described %d declarations with their docstrings; %d have none",
        len(results),
        len(rows) - len(results),
    )
    return len(results)

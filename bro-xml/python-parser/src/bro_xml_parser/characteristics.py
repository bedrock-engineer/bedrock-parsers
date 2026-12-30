"""BRO's answer to a search: the characteristics of each BRO entry that it found."""

from __future__ import annotations

from functools import cache

from lxml import etree

from .bro_registration_type import find_bro_registration_type
from .files import characteristics_schema
from .parser import (
    Parsed,
    Parser,
    UnreadableFile,
    dispatch_document,
    read_xml,
)

RESPONSE = "dispatchCharacteristicsResponse"


def characteristics(xml: bytes) -> list[Parsed]:
    """The characteristics of each BRO entry in BRO's answer to a search, such as the
    `characteristics/searches` of its REST services: each as an object, with its warnings,
    in the order of the answer. The BRO registration type is that of the answer.

    An answer that BRO rejected, such as for an area with too many entries, raises
    `RejectedRequest`, with its reason. An answer without entries gives none.

    An entry without a value that the XSD requires is still there, with None for that
    value and a warning: BRO leaves out a value that the entry has as nil, such as the
    `predrilledDepth` of a CPT that has none."""
    root = read_xml(xml)
    if root.xpath("normalize-space(*[local-name()='responseType'])") == "rejection":
        dispatch_document(root)  # raises RejectedRequest, with BRO's reason
    if etree.QName(root).localname != RESPONSE:
        raise UnreadableFile(
            f"The file is no {RESPONSE}, but {etree.QName(root).localname}"
        )
    documents = root.xpath("//*[local-name()='dispatchDocument']")
    if not documents:
        return []
    bro_registration_type = find_bro_registration_type(documents[0])
    try:
        schema = schema_of(bro_registration_type)
    except ValueError as error:
        raise UnreadableFile(
            f"The answer is for a {bro_registration_type}, which has no characteristics"
        ) from error
    # a parser of its own, because a parser keeps the entry that it reads
    entries = Parser(schema)
    return [
        entries.entry(entry, required=False) for entry in entries.entries(documents[0])
    ]


@cache
def schema_of(bro_registration_type: str) -> dict:
    """The characteristics schema, read once: parsers only read it, so threads can share
    it."""
    return characteristics_schema(bro_registration_type)

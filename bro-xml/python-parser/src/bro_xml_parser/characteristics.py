"""BRO's response to a search: the characteristics of each BRO entry that it found."""

from __future__ import annotations

import warnings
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

DEREGISTERED = "BRO_DO"
"""The element of an entry that was taken out of registration, which holds only its BRO-ID."""


def characteristics(xml: bytes) -> list[Parsed]:
    """The characteristics of each BRO entry in BRO's response to a search, such as the
    `characteristics/searches` of its REST services: each as an object, with its warnings,
    in the order of the response. The BRO registration type is that of the response.

    A search that BRO rejected, such as for an area with too many entries, raises
    `RejectedRequest`, with its reason. A response without entries gives none.

    An entry without a value that the XSD requires is still there, with None for that
    value and a warning: BRO leaves out a value that the entry has as nil, such as the
    `predrilledDepth` of a CPT that has none.

    An entry that was taken out of registration, a `BRO_DO`, has no characteristics. It is
    left out, and one Python warning names the BRO-IDs of those left out."""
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
            f"The response is for a {bro_registration_type}, which has no characteristics"
        ) from error
    # a parser of its own, because a parser keeps the entry that it reads
    entries = Parser(schema)
    found, deregistered = [], []
    for entry in entries.entries(documents[0]):
        if etree.QName(entry).localname == DEREGISTERED:
            deregistered.append(entry.xpath("normalize-space(*[local-name()='broId'])"))
        else:
            found.append(entries.entry(entry, required=False))
    if deregistered:
        warnings.warn(
            f"{len(deregistered)} entries of the response were taken out of registration "
            f"and are left out: {', '.join(deregistered)}",
            stacklevel=2,
        )
    return found


@cache
def schema_of(bro_registration_type: str) -> dict:
    """The characteristics schema, read once: parsers only read it, so threads can share
    it."""
    return characteristics_schema(bro_registration_type)

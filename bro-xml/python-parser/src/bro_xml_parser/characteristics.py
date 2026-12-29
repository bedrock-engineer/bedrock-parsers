"""BRO's answer to a search: the characteristics of each BRO entry that it found."""

from __future__ import annotations

from functools import cache

from lxml import etree

from .bro_type import find_bro_type
from .files import characteristics_schema
from .parser import (
    Parsed,
    Parser,
    UnreadableFile,
    dispatch_document,
)

RESPONSE = "dispatchCharacteristicsResponse"


@cache
def parser(bro_type: str) -> Parser:
    return Parser(characteristics_schema(bro_type))


def characteristics(xml: bytes) -> list[Parsed]:
    """The characteristics of each BRO entry in BRO's answer to a search, such as the
    `characteristics/searches` of its REST services: each as an object, with its warnings,
    in the order of the answer. The BRO type is that of the answer.

    An answer that BRO rejected, such as for an area with too many entries, raises
    `RejectedRequest`, with its reason. An answer without entries gives none.

    An entry without a value that the XSD requires is still there, with None for that
    value and a warning: BRO leaves out a value that the entry has as nil, such as the
    `predrilledDepth` of a CPT that has none."""
    try:
        root = etree.fromstring(xml)
    except etree.XMLSyntaxError as error:
        raise UnreadableFile(f"The file is not XML: {error}") from error
    if root.xpath("normalize-space(*[local-name()='responseType'])") == "rejection":
        dispatch_document(xml)  # raises RejectedRequest, with BRO's reason
    if etree.QName(root).localname != RESPONSE:
        raise UnreadableFile(
            f"The file is no {RESPONSE}, but {etree.QName(root).localname}"
        )
    if not root.xpath("//*[local-name()='dispatchDocument']"):
        return []
    entries = parser(find_bro_type(xml))
    return [entries.entry(entry, required=False) for entry in entries.entries(xml)]

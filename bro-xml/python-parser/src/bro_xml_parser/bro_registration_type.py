"""Which BRO registration type a BRO-XML file has."""

from __future__ import annotations

from functools import cache

from lxml import etree

from .files import object_schema, types
from .parser import UnreadableFile, dispatch_document, namespace_family


@cache
def namespace_families() -> dict[str, set[str]]:
    """The namespaces in the object schema of each BRO registration type, without their version."""
    return {
        bro_registration_type: {
            namespace_family(uri)
            for uri in object_schema(bro_registration_type)[
                "bedrock:namespaces"
            ].values()
        }
        for bro_registration_type in types()
    }


def find_bro_registration_type(xml: bytes) -> str:
    """The BRO registration type of a file, such as `cpt`: the one whose object schema has the
    namespace of the element `dispatchDocument`."""
    namespace = etree.QName(dispatch_document(xml)).namespace
    family = namespace_family(namespace or "")
    for bro_registration_type, families in namespace_families().items():
        if family in families:
            return bro_registration_type
    raise UnreadableFile(
        f"None of the BRO registration types {', '.join(types())} has the namespace of "
        f"dispatchDocument: {namespace or 'none'}"
    )

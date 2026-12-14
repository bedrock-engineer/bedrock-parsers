"""BRO XSD → object schema: JSON Schema 2020-12 with `bro:` keywords.

Three stages: `walk` turns the XSD into a neutral element tree, the `rules` rewrite
the XSD idioms BRO and the OGC standards use, and `emit` writes the schema.
"""

from __future__ import annotations

from collections import Counter

import xmlschema

from .curation import Curation
from .emit import Emitter
from .rules import apply_rules
from .rules.columns import Record
from .rules.point import LATITUDE_FIRST
from .walk import Element, walk

__all__ = ["FORMAT", "Curation", "Record", "object_schema"]

FORMAT = "1.0"
"""The version of the object schema format (`bro:format`), not of BRO's schema. A
reader implements one major version and refuses another; a new minor only adds
what a reader may ignore."""

IGNORED_NAMESPACES = {
    "http://www.w3.org/2001/XMLSchema",
    "http://www.w3.org/2001/XMLSchema-instance",
    "http://www.w3.org/XML/1998/namespace",
}


def object_schema(
    xsd,
    root: str,
    *,
    curation: Curation | None = None,
) -> dict:
    """The object schema of the global element `root` (a local name in the XSD's
    target namespace). `xsd` is a loaded schema or anything xmlschema loads: a URL,
    a path, XSD text, or a list of those. `curation` says what the XSD cannot,
    the SWE record of each CSV block among it."""
    schema = (
        xsd if isinstance(xsd, xmlschema.XMLSchemaBase) else xmlschema.XMLSchema(xsd)
    )
    prefixes = namespace_prefixes(schema)
    namespaces = {prefix: uri for uri, prefix in prefixes.items()}

    def element(qname: str) -> Element:
        prefix, _, local = qname.partition(":")
        found = schema.maps.elements.get(f"{{{namespaces.get(prefix)}}}{local}")
        if found is None:
            raise ValueError(f"No global element {qname} in the XSD")
        return walk(found)

    tree = apply_rules(walk(schema.elements[root]), curation, element)
    document = Emitter(prefixes).document(tree)
    located = "Location" in document.get("$defs", {})
    return {
        "$schema": document.pop("$schema"),
        "title": root,
        "bro:format": FORMAT,
        "bro:namespaces": namespaces,
        **({"bro:latitudeFirst": LATITUDE_FIRST} if located else {}),
        **document,
    }


def namespace_prefixes(schema: xmlschema.XMLSchema) -> dict[str, str]:
    """A unique prefix for each namespace the loaded XSDs define (uri → prefix): the
    prefix those XSDs use most for it."""
    defined = set(schema.maps.namespaces) - IGNORED_NAMESPACES
    votes: dict[str, Counter] = {uri: Counter() for uri in defined}
    for uri, schemas in schema.maps.namespaces.items():
        if uri in IGNORED_NAMESPACES:
            continue
        for document in schemas:
            for prefix, declared in document.namespaces.items():
                if prefix and declared in defined:
                    votes[declared][prefix] += 1
    for uri, counter in votes.items():
        if not counter:
            counter[uri.rstrip("/").rsplit("/", 1)[-1] or "ns"] += 1
    prefixes: dict[str, str] = {}
    for uri in sorted(votes, key=lambda u: (-sum(votes[u].values()), u)):
        prefix = votes[uri].most_common(1)[0][0]
        unique, n = prefix, 1
        while unique in prefixes.values():
            n += 1
            unique = f"{prefix}{n}"
        prefixes[uri] = unique
    return prefixes

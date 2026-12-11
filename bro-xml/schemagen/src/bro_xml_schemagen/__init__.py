"""BRO XSD → object schema: JSON Schema 2020-12 with `bro:` keywords.

Three stages: `walk` turns the XSD into a neutral element tree, the `rules` rewrite
the XSD idioms BRO and the OGC standards use, and `emit` writes the schema.
"""

from __future__ import annotations

from collections import Counter

import xmlschema

from .emit import Emitter
from .rules import Record, apply_rules
from .rules.point import LATITUDE_FIRST

__all__ = ["Record", "object_schema"]
from .walk import walk

IGNORED_NAMESPACES = {
    "http://www.w3.org/2001/XMLSchema",
    "http://www.w3.org/2001/XMLSchema-instance",
    "http://www.w3.org/XML/1998/namespace",
}


def object_schema(xsd, root: str, *, records: dict[str, Record] | None = None) -> dict:
    """The object schema of the global element `root` (a local name in the XSD's
    target namespace). `xsd` is a loaded schema or anything xmlschema loads: a URL,
    a path, XSD text, or a list of those. `records` gives the SWE record of each
    DataArray type, by the type's local name."""
    schema = (
        xsd if isinstance(xsd, xmlschema.XMLSchemaBase) else xmlschema.XMLSchema(xsd)
    )
    tree = apply_rules(walk(schema.elements[root]), records)
    prefixes = namespace_prefixes(schema)
    document = Emitter(prefixes).document(tree)
    located = "Location" in document.get("$defs", {})
    return {
        "$schema": document.pop("$schema"),
        "title": root,
        "bro:namespaces": {prefix: uri for uri, prefix in prefixes.items()},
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

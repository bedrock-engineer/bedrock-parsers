"""The generator: BRO XSD → object schema, JSON Schema 2020-12 with `bedrock:` and `bro:` keywords.
It reads no files and opens no connections: what BRO publishes beside the XSD
comes in as arguments.

Three stages: `walk` turns the XSD into a neutral element tree, the `rules` rewrite
the XSD idioms BRO and the OGC standards use, and `emit` turns the tree into the
schema, a dict. `schemas` writes it to a file.
"""

from __future__ import annotations

from collections import Counter

import xmlschema

from .emit import Emitter
from .rules import apply_rules
from .rules.columns import Record
from .supplement import Supplement
from .walk import Element, walk

__all__ = ["FORMAT", "Record", "Supplement", "object_schema"]

FORMAT = "3.0"
"""The version of the object schema format (`bedrock:format`), not of BRO's schema. A
parser implements one major version and refuses another; a new minor only adds
what a parser may ignore."""

IGNORED_NAMESPACES = {
    "http://www.w3.org/2001/XMLSchema",
    "http://www.w3.org/2001/XMLSchema-instance",
    "http://www.w3.org/XML/1998/namespace",
}


def object_schema(
    xsd,
    root: str,
    *,
    supplement: Supplement | None = None,
    crs: dict[str, dict] | None = None,
) -> dict:
    """The object schema of the global element `root` (a local name in the XSD's
    target namespace). `xsd` is a loaded schema or anything xmlschema loads: a URL,
    a path, XSD text, or a list of those. `supplement` is what BRO publishes
    beside the XSD, the SWE record of each CSV block among it. `crs` is the CRSs a
    location can be in, by EPSG code, each with what its `gml:pos` values are
    (`{"EPSG:28992": {"name": "RD", "pos": ["easting", "northing"]}}`); a schema
    with a location needs it."""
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

    tree = apply_rules(walk(schema.elements[root]), supplement, element)
    document = Emitter(prefixes).document(tree)
    location = document.get("$defs", {}).get("Location")
    if location is not None:
        if not crs:
            raise ValueError("A schema with a location needs the CRSs it can be in")
        epsg = {"enum": list(crs)}
        document["$defs"]["Location"] = {
            **location,
            "properties": {**location["properties"], "epsg": epsg},
        }
    return {
        "$schema": document.pop("$schema"),
        "title": root,
        "bedrock:format": FORMAT,
        "bedrock:namespaces": namespaces,
        **({"bedrock:crs": crs} if location is not None else {}),
        **document,
    }


def namespace_prefixes(schema: xmlschema.XMLSchemaBase) -> dict[str, str]:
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

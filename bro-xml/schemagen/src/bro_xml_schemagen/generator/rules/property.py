"""GML property: GML wraps each object in an element named for its role
(`om:resultTime` holds a `gml:TimeInstant`). The element is read as the object it
wraps: the role's name, the wrapped object's properties, at `./om:resultTime/gml:TimeInstant`.

A GML property is recognized by GML's association attributes (`xlink:href`,
`nilReason`) and a single object inside, so a BRO element that merely holds one
child keeps its own level. BRO's WaterML profile drops those attributes
(`wml2:point`, `wml2:metadata`), so an element without attributes of its own whose
only content is one global object, included by `ref` as GML's encoding rule has a
property hold its object, is a GML property too.
"""

from __future__ import annotations

from ..walk import Element
from .gml import has_association_attributes


def rule(element: Element) -> Element:
    if (
        element.simple is not None
        or element.decode is not None
        or len(element.children) != 1
    ):
        return element
    inner = element.children[0]
    if inner.repeats or not (
        has_association_attributes(element) or holds_an_object(element, inner)
    ):
        return element
    return unwrap(element, inner)


def holds_an_object(element: Element, inner: Element) -> bool:
    return not element.attributes and inner.global_ and bool(inner.children)


def unwrap(element: Element, inner: Element) -> Element:
    """Read `element` as the object `inner` it wraps."""
    element.step += f"/{inner.clark}{inner.step}"
    element.children = inner.children
    element.attributes = inner.attributes
    element.simple = inner.simple
    element.enumeration = inner.enumeration
    element.union = inner.union
    element.choice = inner.choice
    element.wildcard = inner.wildcard
    element.recursive = inner.recursive
    element.decode = inner.decode
    element.keywords = {**element.keywords, **inner.keywords}
    element.defs = {**element.defs, **inner.defs}
    element.type_name = inner.type_name
    element.type_ancestry = inner.type_ancestry
    return element

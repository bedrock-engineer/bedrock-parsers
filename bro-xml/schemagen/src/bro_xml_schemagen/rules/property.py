"""Property element: GML wraps each object in an element named for its role
(`om:resultTime` holds a `gml:TimeInstant`). The property is read as the object it
wraps: the role's name, the object's fields, at `./om:resultTime/gml:TimeInstant`.

A property is recognised by GML's association attributes (`xlink:href`,
`nilReason`) and a single object inside, so a BRO element that merely holds one
child keeps its own level.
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
    if inner.repeats or not has_association_attributes(element):
        return element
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

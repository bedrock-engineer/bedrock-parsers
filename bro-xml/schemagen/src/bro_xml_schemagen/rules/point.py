"""GML point: an element whose only field is `gml:pos` is a location
(`{x, y, epsg}`). So is an element whose only field is a `gml:Point`: a property
holding a `gml:Point`, which BRO's GML profile declares without the association
attributes the property rule looks for (`gml:PointPropertyType`). Either is read
from the element itself: the parser finds `srsName` on it or on a nested
`gml:Point`, and the first `gml:pos` below it.
"""

from __future__ import annotations

from ..walk import Element
from .gml import GML

POS = f"{{{GML}}}pos"
POINT = f"{{{GML}}}Point"
POINT_STEP = f"/{POINT}"

# CRSs whose `gml:pos` gives latitude first. BRO's `standardizedLocation` is EPSG:4258.
LATITUDE_FIRST = ["EPSG:4258", "EPSG:4326", "EPSG:4289"]


def is_point(element: Element) -> bool:
    return [c.clark for c in element.children] == [POS]


def rule(element: Element) -> Element:
    # A `gml:Point` itself, not any field shaped like one: a BRO object whose only
    # field is a location stays an object.
    holds_a_point = (
        len(element.children) == 1
        and element.children[0].clark == POINT
        and not element.children[0].repeats
        and is_point(element.children[0])
    )
    if not (is_point(element) or holds_a_point):
        return element
    element.children = []
    element.decode = "gmlLocation"
    element.step = element.step.removesuffix(POINT_STEP)
    return element

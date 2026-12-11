"""GML point: an element whose only field is `gml:pos` is a location
(`{x, y, epsg}`). It is read from the element itself, whether that is the point or
a property holding a `gml:Point`: the parser finds `srsName` on either.
"""

from __future__ import annotations

from ..walk import Element
from .gml import GML

POS = f"{{{GML}}}pos"
POINT_STEP = f"/{{{GML}}}Point"

# CRSs whose `gml:pos` gives latitude first. BRO's `standardizedLocation` is EPSG:4258.
LATITUDE_FIRST = ["EPSG:4258", "EPSG:4326", "EPSG:4289"]


def rule(element: Element) -> Element:
    if [c.clark for c in element.children] != [POS]:
        return element
    element.children = []
    element.decode = "gmlLocation"
    element.step = element.step.removesuffix(POINT_STEP)
    return element

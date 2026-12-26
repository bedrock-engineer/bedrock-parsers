"""Reference: an element that can only carry a link is read as its `xlink:href`.

That is `gml:ReferenceType` (empty content), a GML property of `gml:AbstractFeature`
(which any feature type may stand in for, so its content cannot be described),
and a link to open content (`xs:any`, like O&M's `procedure`).
"""

from __future__ import annotations

from ..walk import Element
from .gml import GML, HREF


def rule(element: Element) -> Element:
    if (
        element.simple is not None
        or element.decode is not None
        or HREF not in element.attributes
    ):
        return element
    only_a_feature = [c.clark for c in element.children] == [
        f"{{{GML}}}AbstractFeature"
    ]
    if element.children and not only_a_feature:
        return element
    element.children = []
    element.decode = "text"
    element.step += f"/@{HREF}"
    return element

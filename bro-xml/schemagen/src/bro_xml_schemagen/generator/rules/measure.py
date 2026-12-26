"""Measure: a number with a `uom` attribute, as GML's `MeasureType`.

BRO fixes the `uom` of every measure in its own XSDs, so the value is a bare
number in that unit (`quantity`, with `bedrock:unit`). Where the unit is open, the
value carries it (`measure`: `{value, uom}`).
"""

from __future__ import annotations

from ..walk import Element


def rule(element: Element) -> Element:
    uom = next((a for a in element.attributes.values() if a.name == "uom"), None)
    if element.simple is None or uom is None:
        return element
    if uom.fixed:
        element.decode = "quantity"
        element.keywords["bedrock:unit"] = uom.fixed
    else:
        element.decode = "measure"
    return element

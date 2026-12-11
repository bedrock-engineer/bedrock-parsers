"""Yes/no: BRO's `IndicationYesNo` enumerations (`ja`, `nee`) are booleans.

The variants that also allow `onbekend` stay text: a boolean cannot say "unknown".
"""

from __future__ import annotations

from ..walk import Element


def rule(element: Element) -> Element:
    if element.decode is None and set(element.enumeration) == {"ja", "nee"}:
        element.decode = "boolean"
    return element

"""Open content: an element whose content the schema cannot describe as object properties is
read as its text. That is `xs:any` (like O&M's `result`, typed `xs:anyType`), an
abstract element nothing in the loaded XSDs stands in for, and an element of a
type it is itself nested in (the walk stops there rather than recurse forever).
"""

from __future__ import annotations

from ..walk import Element


def rule(element: Element) -> Element:
    if element.decode is not None or element.simple is not None or element.children:
        return element
    if element.wildcard or element.recursive:
        element.decode = "text"
    return element

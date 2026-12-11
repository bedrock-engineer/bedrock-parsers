"""Code: text with a `codeSpace` attribute, as GML's `CodeWithAuthorityType`.

BRO fixes the `codeSpace` of each coded element to its codelist's URN, which
becomes `bro:domain`.
"""

from __future__ import annotations

from ..walk import Element


def rule(element: Element) -> Element:
    code_space = next(
        (a for a in element.attributes.values() if a.name == "codeSpace"), None
    )
    if element.simple is None or code_space is None:
        return element
    element.decode = "code"
    if code_space.fixed:
        element.keywords["bro:domain"] = code_space.fixed
    return element

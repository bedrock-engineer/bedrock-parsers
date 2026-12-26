"""Code: text with a `codeSpace` attribute, as GML's `CodeWithAuthorityType`.

BRO fixes the `codeSpace` of each coded element to its code list's URN, which
the schema states as a `const` codeSpace. ISO 19139's code list values (`gmd:CI_RoleCode`, with
`codeList` and `codeListValue`) are not codes in this sense and stay text.
"""

from __future__ import annotations

from ..walk import Element


def rule(element: Element) -> Element:
    code_space = next(
        (a for a in element.attributes.values() if a.name == "codeSpace"), None
    )
    iso = any(a.name == "codeList" for a in element.attributes.values())
    if element.simple is None or code_space is None or iso:
        return element
    element.decode = "code"
    if code_space.fixed:
        element.keywords["bedrock:domain"] = code_space.fixed
    return element

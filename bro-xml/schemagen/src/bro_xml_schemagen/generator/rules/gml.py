"""Names from GML and XLink that the rules recognise."""

from __future__ import annotations

from ..walk import Element

GML = "http://www.opengis.net/gml/3.2"
XLINK = "http://www.w3.org/1999/xlink"

HREF = f"{{{XLINK}}}href"


def has_association_attributes(element: Element) -> bool:
    """GML's property elements carry `xlink:href` (by reference) or `nilReason`."""
    return any(
        name == HREF or a.name == "nilReason" for name, a in element.attributes.items()
    )

"""Substitution groups: an abstract element never occurs itself; each element that
may stand in for it does. Each becomes an object property of its own, read from its own
element name, and optional when there is more than one.
"""

from __future__ import annotations

from ..walk import Element


def rule(element: Element) -> Element:
    if not any(child.abstract for child in element.children):
        return element
    children = []
    for child in element.children:
        if not child.abstract:
            children.append(child)
            continue
        members = child.members() if child.members else []
        if not members:
            # Nothing in the loaded XSDs may stand in for it: content no schema describes.
            element.wildcard = True
        for member in members:
            member.min_occurs = child.min_occurs if len(members) == 1 else 0
            member.max_occurs = child.max_occurs
        children.extend(members)
    element.children = children
    return element

"""The idiom rules: each rewrites one XSD idiom of BRO or the OGC standards in the
element tree, between the walk and the emit. One module per rule.

A rule takes one element and returns it, rewritten or not. The rules run on each
element in this order, from the root down, so a rule sees its element's children
as the walk made them and its parent as the rules left it.

The curation patches a field before the rules run on it (the element in an open
slot, the decode of an untyped leaf, the record of a CSV block) and after (its
`gml:id`).

An element that can hold nothing is not a field: BRO's ISO 19139 profile comments
out the content of `gmd:identificationInfo`, leaving only its `gco:nilReason`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from ..emit import field_name
from ..walk import Element
from . import (
    code,
    columns,
    measure,
    open_content,
    partial_date,
    point,
    property,
    reference,
    substitution,
    yes_no,
)

if TYPE_CHECKING:
    from ..curation import Curation

RULES = [
    columns.rule,
    reference.rule,
    substitution.rule,
    property.rule,
    point.rule,
    code.rule,
    measure.rule,
    yes_no.rule,
    partial_date.rule,
    open_content.rule,
]


def apply_rules(
    root: Element,
    curation: Curation | None = None,
    elements: Callable[[str], Element] | None = None,
) -> Element:
    """The rules, and the curation if any, over the tree. `elements` walks a global
    element by its `prefix:Name`, for the curation's `element` patches."""

    def apply(element: Element, path: str) -> Element:
        if curation is not None and path:
            element = curation.before_rules(element, path, elements)
        for rule in RULES:
            element = rule(element)
        if curation is not None and path:
            element = curation.after_rules(element, path)
        if element.decode is None and element.decoder is None:
            children = []
            for child in element.children:
                child_path = (
                    f"{path}.{field_name(child)}" if path else field_name(child)
                )
                if curation is None or curation.is_used(child_path):
                    child = apply(child, child_path)
                    if not holds_nothing(child):
                        children.append(child)
            element.children = children
        return element

    tree = apply(root, "")
    if curation is not None:
        curation.check()
    return tree


def holds_nothing(element: Element) -> bool:
    return (
        element.simple is None
        and element.decode is None
        and element.decoder is None
        and not element.children
    )

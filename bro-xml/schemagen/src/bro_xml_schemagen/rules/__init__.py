"""The idiom rules: each rewrites one XSD idiom of BRO or the OGC standards in the
element tree, between the walk and the emit. One module per rule.

A rule takes one element and returns it, rewritten or not. The rules run on each
element in this order, from the root down, so a rule sees its element's children
as the walk made them and its parent as the rules left it.
"""

from __future__ import annotations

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
from .columns import Record

RULES = [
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


def apply_rules(root: Element, records: dict[str, Record] | None = None) -> Element:
    rules = [columns.rule_for(records or {}), *RULES]

    def apply(element: Element) -> Element:
        for rule in rules:
            element = rule(element)
        if element.decode is None and element.decoder is None:
            element.children = [apply(child) for child in element.children]
        return element

    return apply(root)

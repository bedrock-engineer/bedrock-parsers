"""Partial date: BRO's `PartialDateType`, a choice of a date, a year-month, a year,
or the reason the date is unknown (`<brocom:voidReason>onbekend</brocom:voidReason>`).

It is one date leaf: the date as given, or `{voidReason}`.
"""

from __future__ import annotations

from ..walk import Element

DATE_TYPES = {"date", "dateTime", "gYear", "gYearMonth"}


def rule(element: Element) -> Element:
    reasons = [c for c in element.children if c.name == "voidReason" and c.enumeration]
    dates = [c for c in element.children if c.simple in DATE_TYPES]
    if (
        not element.choice
        or len(reasons) != 1
        or not dates
        or len(dates) + 1 != len(element.children)
    ):
        return element
    reason = reasons[0]
    element.decode = "date"
    element.keywords["bro:voidReason"] = f"./{reason.clark}"
    element.defs["VoidReason"] = {
        "title": "VoidReason",
        "type": "object",
        "properties": {"voidReason": {"enum": list(reason.enumeration)}},
        "required": ["voidReason"],
        "additionalProperties": False,
    }
    return element

"""Does every value the reader produces land in exactly one cell?

For one parsed document, every non-null leaf is counted by its field path (list
indices collapsed to `[]`), and every non-null cell by the field path its column
reads. A location or a code is one value and one cell. The two counts must be
equal path by path; a path the layout leaves out (`omitted`) must hold nothing.
"""

from __future__ import annotations

import re
from collections import Counter

from .layout import Layout
from .profile import values


def collapse(path: str) -> str:
    return re.sub(r"\[\]", "", path)


def produced(parsed: dict) -> Counter:
    counts: Counter = Counter()
    for path, value, length in values(
        {k: v for k, v in parsed.items() if k != "warnings"}
    ):
        if length is None and value is not None:
            counts[collapse(path)] += 1
    return counts


def stored(layout: Layout, rows: dict[str, list[dict]]) -> Counter:
    counts: Counter = Counter()
    for table in layout.tables:
        for row in rows.get(table.name, []):
            for column in table.columns:
                if row.get(column.name) is not None:
                    counts[f"{table.at}.{column.field}".strip(".")] += 1
    return counts


def differences(
    layout: Layout, parsed: dict, rows: dict[str, list[dict]]
) -> dict[str, tuple]:
    """Paths whose produced and stored counts differ, as (produced, stored)."""
    have, put = produced(parsed), stored(layout, rows)
    return {
        path: (have.get(path, 0), put.get(path, 0))
        for path in sorted(set(have) | set(put))
        if have.get(path, 0) != put.get(path, 0)
    }

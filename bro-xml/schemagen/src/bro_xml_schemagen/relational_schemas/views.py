"""The views that put BRO types together: `bro_location` and `bro_registration_history`.

A view has the columns that the main tables of the BRO types have for some objects at
the top of the object, such as `deliveredLocation`. Which objects, and which of their
fields it leaves out, is in `schemagen/input/bro-table-decisions.json`. A column that a BRO type
does not have is null in its rows.
"""

from __future__ import annotations

from dataclasses import dataclass

from .bro_types import not_in_view, view_decisions
from .model import OBJECT_HASH, Column, Point, RelationalSchema

BRO_ID = "bro_id"


@dataclass
class View:
    name: str
    columns: list[Column]
    """The columns of all BRO types together, after `object_hash`, `bro_id` and `bro_type`."""
    points: list[Point]
    has: dict[str, set[str]]
    """The names of the columns that the main table of each BRO type has."""


def views(schemas: list[RelationalSchema]) -> list[View]:
    """The views of these BRO types."""
    return [
        view(name, decision, schemas) for name, decision in view_decisions().items()
    ]


def view(name: str, decision: dict, schemas: list[RelationalSchema]) -> View:
    found: dict[str, list[Column]] = {}
    points: dict[str, Point] = {}
    left_out = set(decision.get("notInView", {}))
    for schema in schemas:
        main = schema.tables[0]
        skipped = left_out | not_in_view(schema.name)
        columns = [
            column
            for column in main.columns
            if is_at(column, decision["objects"]) and not is_at(column, skipped)
        ]
        if columns:
            found[schema.name] = columns
            names = {column.name for column in columns}
            points |= {point.name: point for point in main.points if point.x in names}
    return View(
        name,
        together(name, list(found.values())),
        list(points.values()),
        {bro_type: {c.name for c in columns} for bro_type, columns in found.items()},
    )


def is_at(column: Column, paths) -> bool:
    """The value of a column is at one of these paths of the object, or below it."""
    path = f"{column.object_path or ''}/"
    return any(path.startswith(f"/{one}/") for one in paths)


def together(name: str, tables: list[list[Column]]) -> list[Column]:
    """The columns of all `tables`, each once and in their order."""
    shared: list[Column] = []
    for columns in tables:
        at = 0
        for column in columns:
            same = next((c for c in shared if c.name == column.name), None)
            if same is None:
                shared.insert(at, column)
                same = column
            if (same.type, same.unit) != (column.type, column.unit):
                raise ValueError(f"{name}.{column.name} differs between the BRO types")
            at = shared.index(same) + 1
    return shared


__all__ = ["BRO_ID", "OBJECT_HASH", "View", "together", "views"]

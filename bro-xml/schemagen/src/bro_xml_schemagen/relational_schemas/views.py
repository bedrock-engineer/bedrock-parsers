"""The views that put BRO types together: `bro_location` and `bro_registration_history`.

A view has the columns that the main tables of the BRO types have for some objects at
the top of the object, such as `deliveredLocation`. Which objects, and which of their
fields mean the same in every BRO type, is in `schemagen/input/bro-table-decisions.json`. A column that a BRO type
does not have is null in its rows.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .bro_types import view_decisions
from .model import OBJECT_HASH, Column, Point, RelationalSchema, Table

BRO_ID = "bro_id"


@dataclass
class View:
    name: str
    columns: list[Column]
    """The columns of all BRO types together, after `object_hash`, `bro_id` and `bro_type`."""
    points: list[Point]
    sources: dict[str, dict[str, str]]
    """For each BRO type, the column of its main table that each column of the view takes."""


def views(schemas: list[RelationalSchema]) -> list[View]:
    """The views of these BRO types."""
    return [
        view(name, decision, schemas) for name, decision in view_decisions().items()
    ]


def view(name: str, decision: dict, schemas: list[RelationalSchema]) -> View:
    """One view. A decision has the `objects` whose columns it takes, the fields that are
    `notInView`, and in `columns` the names under which it takes the first of some fields that
    a BRO type has."""
    check_paths(name, decision, schemas)
    tables: list[list[Column]] = []
    points: dict[str, Point] = {}
    sources: dict[str, dict[str, str]] = {}
    for schema in schemas:
        main = schema.tables[0]
        skipped = set(decision.get("notInView", {}))
        renamed: dict[str, str] = {}
        for new_name, paths in decision.get("columns", {}).items():
            first, *others = [p for p in paths if columns_at(main, [p])] or [None]
            skipped |= set(others)
            if first:
                # a date also has a column with the reason why it is missing
                names = [column.name for column in columns_at(main, [first])]
                renamed |= {n: n.replace(names[0], new_name, 1) for n in names}
        columns = [
            column
            for column in columns_at(main, decision["objects"])
            if not is_at(column, skipped)
        ]
        if not columns:
            continue
        sources[schema.name] = {renamed.get(c.name, c.name): c.name for c in columns}
        tables.append([replace(c, name=renamed.get(c.name, c.name)) for c in columns])
        names = {column.name for column in columns}
        points |= {point.name: point for point in main.points if point.x in names}
    return View(name, together(name, tables), list(points.values()), sources)


def check_paths(name: str, decision: dict, schemas: list[RelationalSchema]) -> None:
    """Every path in a decision is a field of some BRO type."""
    paths = [*decision["objects"], *decision.get("notInView", {})]
    paths += [path for one in decision.get("columns", {}).values() for path in one]
    for path in paths:
        if not any(columns_at(schema.tables[0], [path]) for schema in schemas):
            raise ValueError(f"{name}: a decision matches no field: {path}")


def columns_at(table: Table, paths) -> list[Column]:
    return [column for column in table.columns if is_at(column, paths)]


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

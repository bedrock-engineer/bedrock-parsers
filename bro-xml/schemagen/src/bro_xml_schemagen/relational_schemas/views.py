"""The views that put BRO registration types together: `bro_location` and
`bro_registration_history`.

A view has the columns that the main tables of the BRO registration types have for some object
object properties, such as `deliveredLocation/location`. Which ones, and which of them mean the
same in different BRO registration types, is in `schemagen/input/bro-table-decisions.json`. A column
that a BRO registration type does not have is null in its rows.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .bro_registration_types import view_decisions
from .model import OBJECT_HASH, Column, RelationalSchema, Table

BRO_ID = "bro_id"


@dataclass
class View:
    name: str
    columns: list[Column]
    """The columns of all BRO registration types together, after `object_hash`, `bro_id` and
    `bro_registration_type`."""
    sources: dict[str, dict[str, str]]
    """For each BRO registration type, the column of its main table that each column of the view
    takes."""


def views(schemas: list[RelationalSchema]) -> list[View]:
    """The views of these BRO registration types."""
    return [
        view(name, decision, schemas) for name, decision in view_decisions().items()
    ]


def view(name: str, decision: dict, schemas: list[RelationalSchema]) -> View:
    """One view. A decision has the `objectProperties` whose columns it takes, and in `columns` the
    names under which it takes the first of some object properties that a BRO registration type
    has."""
    check_paths(name, decision, schemas)
    tables: list[list[Column]] = []
    sources: dict[str, dict[str, str]] = {}
    for schema in schemas:
        main = schema.tables[0]
        properties = list(decision["objectProperties"])
        renamed: dict[str, str] = {}
        for new_name, paths in decision.get("columns", {}).items():
            first = next((path for path in paths if columns_at(main, [path])), None)
            if first:
                (column,) = columns_at(main, [first])
                properties.append(first)
                renamed[column.name] = new_name
        columns = columns_at(main, properties)
        if not columns:
            continue
        sources[schema.name] = {renamed.get(c.name, c.name): c.name for c in columns}
        tables.append([replace(c, name=renamed.get(c.name, c.name)) for c in columns])
    return View(name, together(name, tables), sources)


def check_paths(name: str, decision: dict, schemas: list[RelationalSchema]) -> None:
    """Every path in a decision is an object property of some BRO registration type."""
    paths = list(decision["objectProperties"])
    paths += [path for one in decision.get("columns", {}).values() for path in one]
    for path in paths:
        if not any(columns_at(schema.tables[0], [path]) for schema in schemas):
            raise ValueError(f"{name}: a decision matches no object property: {path}")


def columns_at(table: Table, paths) -> list[Column]:
    """The columns whose value is at one of these paths of the object, or below it."""
    return [
        column
        for column in table.columns
        if any(f"{column.object_path or ''}/".startswith(f"/{path}/") for path in paths)
    ]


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
                raise ValueError(
                    f"{name}.{column.name} differs between the BRO registration types"
                )
            at = shared.index(same) + 1
    return shared


__all__ = ["BRO_ID", "OBJECT_HASH", "View", "together", "views"]

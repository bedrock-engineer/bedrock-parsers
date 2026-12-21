"""The tables that all BRO types share: `bro_registration_history` and `bro_location`.

They are written by hand, in `schemagen/input/bro-relational-schema.json`, with the object path that
fills each column. The relational schema of a BRO type has the same tables, with its own
object paths and code lists. A choice of the BRO type (`shared`) gives the field for a column
that is filled from another one: GMW has a `groundLevelPosition`. Null: no field fills it.
"""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace

from ..paths import INPUT, RELATIONAL_SCHEMA_SUFFIX
from .model import RelationalSchema, Table

BRO = "bro"
"""The relational schema of the shared tables."""
BRO_ID = "/broId"
"""Is in the main table of a BRO type too."""


def written_by_hand() -> RelationalSchema:
    path = INPUT / f"{BRO}{RELATIONAL_SCHEMA_SUFFIX}"
    return RelationalSchema.from_json(json.loads(path.read_text(encoding="utf-8")))


def without_object_paths() -> RelationalSchema:
    """The shared tables of no BRO type in particular: each has its own object paths."""
    schema = written_by_hand()
    for table in schema.tables:
        table.columns = [replace(c, object_path=None) for c in table.columns]
    return schema


def points(tables: list[Table]) -> dict[str, str]:
    """The CRS that is fixed for each point, by the object path of its x."""
    return {
        column.object_path: point.crs
        for table in tables
        for point in table.points
        for column in table.columns
        if column.name == point.x
    }


class SharedTables:
    """The shared tables for one BRO type."""

    def __init__(self, bro_type: str, choices: dict[str, dict[str, str | None]]):
        self.bro_type = bro_type
        self.tables = deepcopy(written_by_hand().tables)
        for name, fields in choices.items():
            table = next(t for t in self.tables if t.name == name)
            columns = {c.name: c for c in table.columns}
            for column, path in fields.items():
                columns[column].object_path = f"/{path}" if path else None
        self.paths = {
            column.object_path
            for table in self.tables
            for column in table.value_columns
            if column.object_path != BRO_ID
        }

    def holds(self, path: str) -> bool:
        """A shared table has the value at `path`: a location is there as its x, y and
        epsg."""
        return path in self.paths or f"{path}/x" in self.paths

    def filled(self, values: Table, main: Table) -> list[Table]:
        """The shared tables that this BRO type has values for. `values` has a column for
        each of them, as the object schema gives it."""
        given = {c.object_path: c for c in values.columns}
        bro_id = [c for c in main.columns if c.object_path == BRO_ID]
        tables = []
        for table in self.tables:
            if not any(c.object_path in given for c in table.value_columns):
                continue
            for column in table.columns:
                if column.name == "bro_type":
                    column.const = self.bro_type
                if column.object_path is None:
                    continue
                found = given.pop(column.object_path, None)
                if column.object_path == BRO_ID:
                    (found,) = bro_id
                self.check(table, column, found)
                if found is None:
                    column.object_path = None
                else:
                    column.code_list = found.code_list
            tables.append(table)
        if given:
            raise ValueError(f"{self.bro_type}: no shared column for {sorted(given)}")
        if points(tables) != points([values]):
            raise ValueError(f"{self.bro_type}: a shared point has another CRS")
        return tables

    def check(self, table: Table, column, found) -> None:
        """The column of the shared table fits what the object schema gives for it."""
        where = f"{self.bro_type}: {table.name}.{column.name}"
        if found is None:
            if not column.nullable:
                raise ValueError(f"{where} is not nullable, but has no field")
            return
        if (found.type, found.unit) != (column.type, column.unit):
            raise ValueError(f"{where} is a {found.type} in [{found.unit}]")
        if found.nullable and not column.nullable:
            raise ValueError(f"{where} is not nullable, but its field is")
        if column.code_list and found.code_list != column.code_list:
            raise ValueError(f"{where} has the code list {found.code_list}")

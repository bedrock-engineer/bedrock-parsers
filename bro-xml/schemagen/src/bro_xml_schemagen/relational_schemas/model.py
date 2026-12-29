"""The relational schema as data: what `generator.py` writes to
`schemagen/output/relational-schemas/<bro registration type>-relational-schema.json`, and what a
loader reads from there (`RelationalSchema.from_json`). Its format is
`schemagen/relational-schema.schema.json`. The keys in the file are these names in
camelCase, and a key with its default is left out.

An `object_path` says where something is in the object: the names of the object properties
from the object down, each after a `/`
(`/conePenetrometerSurvey/trajectory/finalDepth`). It is a JSON Pointer, except that
it says nothing about the items of a list.
"""

from __future__ import annotations

import json
import re
from dataclasses import MISSING, dataclass, field, fields

OBJECT_HASH = "object_hash"
"""The first column of every key."""


@dataclass
class Column:
    name: str
    type: str
    nullable: bool = True
    min_length: int | None = None
    max_length: int | None = None
    unit: str = ""
    """The unit the schema fixes for every value (`bedrock:unit`)."""
    code_list: str = ""
    """The code list the schema fixes for every code (its `codeSpace`)."""
    default: str = ""
    """What the database fills in, in SQL. The parser leaves such a column out."""
    object_path: str | None = None
    """The path of the value below the object of the table. None for a column that
    is only part of a key."""
    description: str = ""


@dataclass
class References:
    table: str
    columns: list[str]


@dataclass
class ForeignKey:
    """The columns that point to the row of the parent: the table of the object
    that a row's object lies in."""

    columns: list[str]
    references: References
    object_path: str | None = None
    """In a table in several places, where its objects are below the object of this parent."""


@dataclass
class Choice:
    """Columns that hold alternatives of one value, such as a date or the reason it
    is missing: at most one is set, or exactly one when the value is not nullable."""

    columns: list[str]
    nullable: bool = True


@dataclass
class Point:
    """Columns that together are one location: a database with geometry can make
    a point `name` of them, in the CRS of its `epsg` (`EPSG:28992`)."""

    name: str
    x: str
    y: str
    epsg: str
    crs: str = ""
    """The CRS that every row has, if the object schema fixes it."""


@dataclass
class Table:
    name: str
    object_path: str | None = None
    """Where the table's objects are below the object of its parent. None for the
    first table, and for a shared table: each of its foreign keys says it."""
    description: str = ""
    columns: list[Column] = field(default_factory=list)
    primary_key: list[str] = field(default_factory=list)
    """`object_hash`, then the index of each list the table lies in, outermost first:
    a row of an electrode is (object_hash, monitoring_tube_index, geo_ohm_cable_index,
    electrode_index). A table of an object held once per row of its parent has
    its parent's key."""
    foreign_keys: list[ForeignKey] = field(default_factory=list)
    choice: list[Choice] = field(default_factory=list)
    points: list[Point] = field(default_factory=list)

    @property
    def shared(self) -> bool:
        """The same object in several places: each row points to one of them."""
        return any(k.object_path is not None for k in self.foreign_keys)

    @property
    def whole_object(self) -> bool:
        """One row for the whole object: the main table."""
        return self.object_path is None and not self.shared

    @property
    def index(self) -> str | None:
        """The table's own index: its position in the list it is, counting from 1 in
        each row of its parent; for a shared table, in the document. None for an
        object held once per row of its parent."""
        if not self.foreign_keys:
            return None
        last = self.primary_key[-1]
        if self.shared or last not in self.foreign_keys[0].columns:
            return last
        return None

    @property
    def value_columns(self) -> list[Column]:
        """The columns that hold a value of the object."""
        return [c for c in self.columns if c.object_path is not None]

    @property
    def parent_columns(self) -> list[str]:
        """The columns of a shared table that point to its parents' rows, each
        once; null where they do not apply."""
        return list(
            dict.fromkeys(
                name
                for foreign_key in self.foreign_keys
                for name in foreign_key.columns
                if name not in self.primary_key
            )
        )

    def object_path_in(self, foreign_key: ForeignKey) -> str:
        """Where the table's objects are below the object of one of its parents."""
        path = foreign_key.object_path if self.shared else self.object_path
        if path is None:
            raise ValueError(
                f"{self.name}: no object path below {foreign_key.references.table}"
            )
        return path

    def points_to_condition(self, foreign_key: ForeignKey) -> str:
        """SQL that holds when a row of a shared table points to this one parent: the
        columns of this foreign key are set and the others are null."""
        own = [n for n in foreign_key.columns if n not in self.primary_key]
        others = [n for n in self.parent_columns if n not in own]
        return " and ".join(
            [f"{n} is not null" for n in own] + [f"{n} is null" for n in others]
        )


@dataclass
class RelationalSchema:
    name: str
    tables: list[Table]
    source: dict = field(default_factory=dict)
    """What the object schema was generated from: its `bedrock:source`."""
    omitted: dict[str, str] = field(default_factory=dict)
    """The object path of each value that is in no table, with the reason."""

    def to_json(self) -> dict:
        omitted = [
            {"objectPath": path, "reason": reason}
            for path, reason in self.omitted.items()
        ]
        return {
            "name": self.name,
            **({"source": self.source} if self.source else {}),
            "tables": [written(table) for table in self.tables],
            **({"omitted": omitted} if omitted else {}),
        }

    @classmethod
    def from_json(cls, data: dict) -> RelationalSchema:
        """The relational schema that `to_json` gave `data`."""
        return cls(
            name=data["name"],
            tables=[read_as(Table, table) for table in data["tables"]],
            source=data.get("source", {}),
            omitted={o["objectPath"]: o["reason"] for o in data.get("omitted", [])},
        )

    def table(self, name: str) -> Table:
        return next(t for t in self.tables if t.name == name)

    def paths(self, table: Table) -> list[str]:
        """Every path in the document where the object of a table occurs."""
        if table.whole_object:
            return [""]
        return [
            above + table.object_path_in(foreign_key)
            for foreign_key in table.foreign_keys
            for above in self.paths(self.table(foreign_key.references.table))
        ]

    def cells(self) -> dict[str, tuple[str, str]]:
        """The one (table, column) that holds each value path of the document."""
        cells: dict[str, tuple[str, str]] = {}
        for table in self.tables:
            for path in self.paths(table):
                for column in table.columns:
                    if column.object_path is None:
                        continue
                    at = path + column.object_path
                    if at in cells:
                        raise ValueError(f"{self.name}: {at} is in two columns")
                    cells[at] = (table.name, column.name)
        return cells


PARTS = {
    "columns": Column,
    "references": References,
    "foreign_keys": ForeignKey,
    "choice": Choice,
    "points": Point,
}
"""The class of each key that holds objects."""


def default_of(f) -> object:
    if f.default_factory is not MISSING:
        return f.default_factory()
    return f.default


def written(item) -> dict:
    """An object of this module as it is in the file."""

    def json_value(value):
        if isinstance(value, list):
            return [json_value(v) for v in value]
        return written(value) if hasattr(value, "__dataclass_fields__") else value

    return {
        re.sub(r"_(\w)", lambda m: m[1].upper(), f.name): json_value(value)
        for f in fields(item)
        if (value := getattr(item, f.name)) != default_of(f)
    }


def read_as(cls: type, data: dict):
    """The object of `cls` that `written` gave `data`."""

    def value_of(name: str, value):
        part = PARTS.get(name)
        if part and isinstance(value, dict):
            return read_as(part, value)
        if part and value and isinstance(value[0], dict):
            return [read_as(part, v) for v in value]
        return value

    names = {re.sub(r"[A-Z]", lambda m: f"_{m[0].lower()}", key): key for key in data}
    return cls(**{name: value_of(name, data[key]) for name, key in names.items()})


def to_text(data: dict) -> str:
    """The file: JSON with each column, key, point and omitted path on one line."""

    def one_line(value) -> str:
        return json.dumps(value, ensure_ascii=False)

    def members(item: dict, indent: str) -> str:
        lines = []
        for key, value in item.items():
            if key == "tables":
                tables = [f"    {{\n{members(t, ' ' * 6)}\n    }}" for t in value]
                text = "[\n" + ",\n".join(tables) + f"\n{indent}]"
            elif isinstance(value, list) and value and isinstance(value[0], dict):
                items = [f"{indent}  {one_line(v)}" for v in value]
                text = "[\n" + ",\n".join(items) + f"\n{indent}]"
            else:
                text = one_line(value)
            lines.append(f"{indent}{one_line(key)}: {text}")
        return ",\n".join(lines)

    return "{\n" + members(data, "  ") + "\n}\n"

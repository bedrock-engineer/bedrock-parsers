"""The table layout of a BRO type, read from its object schema alone.

- Every object of the schema is a table: the registration object, each object it
  holds (once or in a list) and each CSV block. BRO's own model has the same
  tables: its entities and data groups, which PDOK's GeoPackages follow too.
- An object that only wraps one value (GML's `phenomenonTime/timePosition`) is
  that value: a column named after the object.
- Every table is keyed by the document's `bro_id`, plus `seq`, the row's position
  in document order, when it can repeat within one document. A table under a
  repeating table refers to its row by `<parent>_seq`.
- A column is named after its field in snake_case.
- Its type follows the field's decode: text, codes and BRO's partial dates and
  times are text (so `onbekend` and `2004` keep their meaning), numbers are double
  precision, locations are PostGIS points.
- A field whose schema does not allow null is `not null`; an object that is
  absent has no row, so its table needs no exception.
  The schema's description and unit become the column's comment.

The choices (`tables/input/choices/<type>.json`) are ours, what the schema cannot
decide: the root table, tables and columns to rename, and fields to leave out with
the reason. A location column has no fixed SRID: each value keeps the CRS its
document gives.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field

from .paths import CHOICES, object_schema

LEAF_DEFS = {"Coded", "Location", "VoidReason", "Measure"}
TYPES = {
    "text": "text",
    "code": "text",
    "date": "text",
    "boolean": "boolean",
    "quantity": "double precision",
    "number": "double precision",
    "integer": "integer",
    "gmlLocation": "geometry",
}
CSV_TYPES = {"number": "double precision", "integer": "integer"}


@dataclass
class Column:
    name: str
    type: str
    field: str
    description: str = ""
    unit: str = ""
    nullable: bool = True


@dataclass
class Table:
    name: str
    at: str
    repeats: bool
    key: list[str]
    description: str = ""
    parent: str | None = None
    parent_key: list[str] = field(default_factory=list)
    columns: list[Column] = field(default_factory=list)


@dataclass
class Layout:
    type: str
    schema: str
    source: dict
    tables: list[Table]
    omitted: dict[str, str]

    def to_json(self) -> dict:
        return asdict(self)

    def table(self, name: str) -> Table:
        return next(t for t in self.tables if t.name == name)


# Words Postgres does not take as a bare column or table name (pg_get_keywords(),
# categories R and T, PostgreSQL 18).
RESERVED = {
    "all",
    "analyse",
    "analyze",
    "and",
    "any",
    "array",
    "as",
    "asc",
    "asymmetric",
    "authorization",
    "binary",
    "both",
    "case",
    "cast",
    "check",
    "collate",
    "collation",
    "column",
    "concurrently",
    "constraint",
    "create",
    "cross",
    "current_catalog",
    "current_date",
    "current_role",
    "current_schema",
    "current_time",
    "current_timestamp",
    "current_user",
    "default",
    "deferrable",
    "desc",
    "distinct",
    "do",
    "else",
    "end",
    "except",
    "false",
    "fetch",
    "for",
    "foreign",
    "freeze",
    "from",
    "full",
    "grant",
    "group",
    "having",
    "ilike",
    "in",
    "initially",
    "inner",
    "intersect",
    "into",
    "is",
    "isnull",
    "join",
    "lateral",
    "leading",
    "left",
    "like",
    "limit",
    "localtime",
    "localtimestamp",
    "natural",
    "not",
    "notnull",
    "null",
    "offset",
    "on",
    "only",
    "or",
    "order",
    "outer",
    "overlaps",
    "placing",
    "primary",
    "references",
    "returning",
    "right",
    "select",
    "session_user",
    "similar",
    "some",
    "symmetric",
    "system_user",
    "table",
    "tablesample",
    "then",
    "to",
    "trailing",
    "true",
    "union",
    "unique",
    "user",
    "using",
    "variadic",
    "verbose",
    "when",
    "where",
    "window",
    "with",
}
MAX_NAME = 63


def snake(name: str) -> str:
    """`porePressureU1Before` → `pore_pressure_u1_before`, `inclinationEW` →
    `inclination_ew`: split before a capital, never before a digit."""
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)
    return re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()


def check_name(name: str, where: str) -> None:
    if name in RESERVED:
        raise ValueError(
            f"{where}: {name} is reserved in Postgres; rename it in the choices"
        )
    if len(name) > MAX_NAME:
        raise ValueError(
            f"{where}: {name} is longer than Postgres's {MAX_NAME} characters"
        )


class Walk:
    """The object schema walked into tables."""

    def __init__(self, name: str, schema: dict, choices: dict):
        self.name = name
        self.defs = schema.get("$defs", {})
        self.choices = choices
        self.omit: dict[str, str] = choices.get("omit", {})
        self.tables: list[Table] = []
        self.omitted: dict[str, str] = {}

    def resolve(self, node: dict) -> dict:
        while "$ref" in node:
            ref = node["$ref"].rsplit("/", 1)[-1]
            if ref in LEAF_DEFS:
                return {"leaf": ref}
            node = self.defs[ref]
        for alternative in node.get("anyOf", []):
            resolved = self.resolve(alternative)
            if "properties" in resolved or "items" in resolved:
                return resolved
        return node

    def kind(self, raw: dict) -> tuple[str, dict]:
        """`csv`, `list` (of objects), `values` (a list of values), `object` or
        `leaf`, with the resolved schema."""
        if "bro:decoder" in raw:
            return "csv", raw
        resolved = self.resolve(raw)
        if isinstance(resolved.get("items"), dict):
            item = self.resolve(resolved["items"])
            return ("list", item) if "properties" in item else ("values", item)
        if "properties" in resolved:
            return "object", resolved
        return "leaf", raw

    def wrapped(self, node: dict) -> tuple[str, dict] | None:
        """The one value an object wraps, if that is all it holds."""
        properties = list(node["properties"].items())
        if len(properties) == 1 and self.kind(properties[0][1])[0] == "leaf":
            return properties[0]
        return None

    def table(
        self, at: str, repeats: bool, parent: Table | None, description: str
    ) -> Table:
        names = self.choices.get("tables", {})
        name = names.get(at) or (
            self.choices["root"] if not at else snake(at.rsplit(".", 1)[-1])
        )
        check_name(name, self.name)
        if any(t.name == name for t in self.tables):
            raise ValueError(
                f"{self.name}: two tables named {name}; rename one in the choices"
            )
        table = Table(
            name=name,
            at=at,
            repeats=repeats,
            key=["bro_id", "seq"] if repeats else ["bro_id"],
            description=description,
        )
        if parent is not None:
            table.parent = parent.name
            table.parent_key = ["bro_id"] + (
                [f"{parent.name}_seq"] if parent.repeats else []
            )
        self.tables.append(table)
        return table

    def column(
        self, table: Table, path: str, name: str, leaf: dict, required: bool
    ) -> None:
        name = self.choices.get("columns", {}).get(path, name)
        check_name(name, f"{self.name}: {table.name}")
        if any(c.name == name for c in table.columns):
            raise ValueError(f"{self.name}: two columns {table.name}.{name}")
        if "csv" in leaf:
            cell = leaf["csv"]
            types = cell["type"] if isinstance(cell["type"], list) else [cell["type"]]
            kind = CSV_TYPES.get(next(t for t in types if t != "null"), "text")
            unit, description = cell.get("bro:unit", ""), cell.get("description", "")
        else:
            kind = TYPES[leaf.get("bro:decode", "text")]
            unit = leaf.get("bro:unit", "")
            description = leaf.get("description", "")
        table.columns.append(
            Column(
                name=name,
                type=kind,
                field=path.removeprefix(table.at).strip(".") if table.at else path,
                description=description,
                unit=unit,
                nullable=not required,
            )
        )

    def walk(self, node: dict, at: str, table: Table) -> None:
        for name, raw in node["properties"].items():
            path = f"{at}.{name}".strip(".")
            if path in self.omit:
                self.omitted[path] = self.omit[path]
                continue
            kind, resolved = self.kind(raw)
            if kind == "csv":
                rows = self.table(path, True, table, raw.get("description", ""))
                cells = self.resolve(raw["items"])["properties"]
                for column in raw["bro:decoder"]["columns"]:
                    self.column(
                        rows,
                        f"{path}.{column}",
                        snake(column),
                        {"csv": cells[column]},
                        required=not nullable(cells[column]),
                    )
            elif kind == "list":
                self.walk(
                    resolved,
                    path,
                    self.table(path, True, table, raw.get("description", "")),
                )
            elif kind == "values":
                raise NotImplementedError(f"{self.name}: {path} is a list of values")
            elif kind == "object" and (inner := self.wrapped(resolved)):
                leaf_name, leaf = inner
                self.column(
                    table,
                    f"{path}.{leaf_name}",
                    snake(name),
                    leaf,
                    not nullable(raw) and not nullable(leaf),
                )
            elif kind == "object":
                child = self.table(
                    path, table.repeats, table, raw.get("description", "")
                )
                self.walk(resolved, path, child)
            else:
                self.column(table, path, snake(name), raw, not nullable(raw))


def nullable(raw: dict) -> bool:
    """The field's schema allows null."""
    types = raw.get("type")
    if types == "null" or (isinstance(types, list) and "null" in types):
        return True
    return any(nullable(alternative) for alternative in raw.get("anyOf", []))


def build(name: str) -> Layout:
    choices = json.loads((CHOICES / f"{name}.json").read_text(encoding="utf-8"))
    schema = object_schema(name)
    walk = Walk(name, schema, choices)
    walk.walk(schema, "", walk.table("", False, None, schema.get("description", "")))
    stale = set(walk.omit) - set(walk.omitted)
    known = {t.at for t in walk.tables} | {
        f"{t.at}.{c.field}".strip(".") for t in walk.tables for c in t.columns
    }
    stale |= {
        p
        for p in [
            *choices.get("tables", {}),
            *choices.get("columns", {}),
        ]
        if p not in known
    }
    if stale:
        raise ValueError(f"{name}: a choice matches no field: {sorted(stale)}")
    return Layout(
        type=name,
        schema=choices.get("schema", name),
        source={"objectSchema": schema.get("bro:source", {})},
        tables=walk.tables,
        omitted=walk.omitted,
    )

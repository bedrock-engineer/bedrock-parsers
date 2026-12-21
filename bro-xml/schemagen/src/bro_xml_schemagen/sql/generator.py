"""The SQL that creates the tables of a relational schema, for each database we test:

- `duckdb` and `postgres` have plain columns only.
- `duckdb-spatial` and `postgis` also have a point for each location, which the
  database makes from its `_x`, `_y` and `_epsg` columns. They need the spatial extension
  or PostGIS.

The tables of a type are in a database schema with its name (`cpt`). `source_file`, which
all types share, is in the default one. Every statement can run again: what is already
there stays.

A database checks the keys and `nullable`. The other rules of the relational schema (a
choice, a length, a code list) are not in the SQL.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..relational_schemas.model import Column, Point, RelationalSchema, Table

SOURCE_FILE = "source-file"
"""The relational schema of the table that all types share."""


@dataclass
class Database:
    types: dict[str, str]
    """The database's type for each type of the relational schema."""
    on_delete: str = ""
    """What happens to a row when the row it points to is deleted."""
    indexes: bool = False
    """The columns of a foreign key and the points need an index of their own.
    DuckDB makes one for each foreign key, and cannot index a point that it makes
    from other columns."""


DUCKDB = Database(
    types={
        "string": "text",
        "bool": "boolean",
        "int32": "integer",
        "float64": "double",
        "binary": "blob",
        "list<string>": "text[]",
        "timestamp[us, tz=UTC]": "timestamptz",
    }
)
POSTGRES = Database(
    types={
        "string": "text",
        "bool": "boolean",
        "int32": "integer",
        "float64": "double precision",
        "binary": "bytea",
        "list<string>": "text[]",
        "timestamp[us, tz=UTC]": "timestamptz",
    },
    on_delete=" on delete cascade",
    indexes=True,
)


def duckdb_point(point: Point) -> str:
    """The geometry of a point. DuckDB keeps a CRS in the type of a column, so only a
    point with a fixed CRS has one."""
    made = f"st_point({point.x}, {point.y})"
    kind = "geometry"
    if point.crs:
        kind = f"geometry('{point.crs}')"
        made = f"st_setcrs({made}, '{point.crs}')"
    return f"{point.name} {kind} generated always as ({made}) virtual"


def postgis_point(point: Point) -> str:
    """The geometry of a point. PostGIS keeps the CRS of each value: its number in
    `EPSG:28992`."""
    srid = f"split_part({point.epsg}, ':', 2)::integer"
    kind = "geometry(Point)"
    if point.crs:
        kind = f"geometry(Point, {point.crs.removeprefix('EPSG:')})"
    made = f"st_setsrid(st_makepoint({point.x}, {point.y}), {srid})"
    return f"{point.name} {kind} generated always as ({made}) stored"


FLAVORS = {
    "duckdb": (DUCKDB, None),
    "duckdb-spatial": (DUCKDB, duckdb_point),
    "postgres": (POSTGRES, None),
    "postgis": (POSTGRES, postgis_point),
}
"""The database of each flavor, and how it makes a point."""


def quoted(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def column_sql(column: Column, database: Database) -> str:
    not_null = "" if column.nullable else " not null"
    default = f" default {column.default}" if column.default else ""
    return f"{column.name} {database.types[column.type]}{not_null}{default}"


def comment(column: Column) -> str:
    """What a column holds: its unit or code list, and the description."""
    unit = f"[{column.unit}]" if column.unit else ""
    code_list = f"[{column.code_list}]" if column.code_list else ""
    return " ".join(p for p in (unit, code_list, column.description) if p)


def table_sql(table: Table, schema: str, flavor: str) -> list[str]:
    """The statements for one table, whose name gets `schema` in front (`cpt.`)."""
    database, point_sql = FLAVORS[flavor]
    points = table.points if point_sql else []
    name = f"{schema}{table.name}"
    lines = [column_sql(column, database) for column in table.columns]
    lines += [point_sql(point) for point in points]
    lines.append(f"primary key ({', '.join(table.primary_key)})")
    for foreign_key in table.foreign_keys:
        parent = foreign_key.references
        lines.append(
            f"foreign key ({', '.join(foreign_key.columns)}) references "
            f"{schema}{parent.table} ({', '.join(parent.columns)}){database.on_delete}"
        )
    body = ",\n  ".join(lines)
    statements = [f"create table if not exists {name} (\n  {body}\n);"]
    if table.description:
        statements.append(f"comment on table {name} is {quoted(table.description)};")
    statements += [
        f"comment on column {name}.{column.name} is {quoted(comment(column))};"
        for column in table.columns
        if comment(column)
    ]
    if database.indexes:
        statements += [
            f"create index if not exists {table.name}_parent_{number} "
            f"on {name} ({', '.join(foreign_key.columns)});"
            for number, foreign_key in enumerate(table.foreign_keys, 1)
            # the index of the primary key serves a foreign key that it starts with
            if foreign_key.columns != table.primary_key[: len(foreign_key.columns)]
        ]
        statements += [
            f"create index if not exists {table.name}_{point.name} "
            f"on {name} using gist ({point.name});"
            for point in points
        ]
    return statements


def sql(relational_schema: RelationalSchema, flavor: str) -> str:
    """The SQL that creates every table of a relational schema."""
    shared = relational_schema.name == SOURCE_FILE
    schema = "" if shared else f"{relational_schema.name}."
    statements = [
        f"-- GENERATED by schemagen from {relational_schema.name}-relational-schema.json. Do not edit.",
        *([] if shared else [f"create schema if not exists {relational_schema.name};"]),
    ]
    for table in relational_schema.tables:
        statements.append("\n".join(table_sql(table, schema, flavor)))
    return "\n\n".join(statements) + "\n"

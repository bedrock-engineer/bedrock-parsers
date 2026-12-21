"""The SQL that creates the tables of a relational schema, for DuckDB and Postgres alike.

Only points differ per database, so a BRO type with a location has three files:

- `cpt.sql` has the `_x`, `_y` and `_epsg` columns only.
- `cpt-duckdb-spatial.sql` and `cpt-postgis.sql` also have a point for each location, which the
  database makes from those columns. They need the spatial extension or PostGIS.

A view puts the main tables of BRO types together, and a table has to be there before a view can
use it. So each BRO type has a file with its part of a view, and a parser puts `union all` between those
of the BRO types that it is asked for. `cpt-points.sql` has the points too.

No name has a database schema in front, so the tables go into the default one. Every
statement can run again: what is already there stays.

A database checks the keys and `nullable`. The other rules of the relational schema (a
choice, a length, a code list) are not in the SQL.
"""

from __future__ import annotations

from collections.abc import Callable

from ..relational_schemas.model import (
    OBJECT_HASH,
    Column,
    Point,
    RelationalSchema,
    Table,
)
from ..relational_schemas.views import BRO_ID, View

TYPES = {
    "string": "text",
    "bool": "boolean",
    "int32": "integer",
    "float64": "double precision",
    "binary": "bytea",
    "list<string>": "text[]",
    "timestamp[us, tz=UTC]": "timestamptz",
}
"""The type in DuckDB and Postgres for each type of the relational schema."""


def duckdb_point(table: Table, point: Point) -> tuple[str, list[str]]:
    """The column of a point, and no index: DuckDB cannot index a point that it makes
    from other columns. It keeps a CRS in the type of a column, so only a point with a
    fixed CRS has one."""
    made = f"st_point({point.x}, {point.y})"
    kind = "geometry"
    if point.crs:
        kind = f"geometry('{point.crs}')"
        made = f"st_setcrs({made}, '{point.crs}')"
    return f"{point.name} {kind} generated always as ({made}) virtual", []


def postgis_point(table: Table, point: Point) -> tuple[str, list[str]]:
    """The column of a point, and its index. PostGIS keeps the CRS of each value: its
    number in `EPSG:28992`."""
    srid = f"split_part({point.epsg}, ':', 2)::integer"
    kind = "geometry(Point)"
    if point.crs:
        kind = f"geometry(Point, {point.crs.removeprefix('EPSG:')})"
    made = f"st_setsrid(st_makepoint({point.x}, {point.y}), {srid})"
    index = (
        f"create index if not exists {table.name}_{point.name} "
        f"on {table.name} using gist ({point.name});"
    )
    return f"{point.name} {kind} generated always as ({made}) stored", [index]


def no_point(table: Table, point: Point) -> None:
    return None


PointSql = Callable[[Table, Point], tuple[str, list[str]] | None]
POINTS: dict[str, PointSql] = {
    "": no_point,
    "-duckdb-spatial": duckdb_point,
    "-postgis": postgis_point,
}
"""How to make a point, by what comes after the name of the BRO type in the name of the file."""


def quoted(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def column_sql(column: Column) -> str:
    not_null = "" if column.nullable else " not null"
    default = f" default {column.default}" if column.default else ""
    return f"{column.name} {TYPES[column.type]}{not_null}{default}"


def comment(column: Column) -> str:
    """What a column holds: its unit or code list, and the description."""
    unit = f"[{column.unit}]" if column.unit else ""
    code_list = f"[{column.code_list}]" if column.code_list else ""
    return " ".join(p for p in (unit, code_list, column.description) if p)


def table_sql(table: Table, point_sql: PointSql = no_point) -> str:
    """The statements for one table."""
    points = [made for point in table.points if (made := point_sql(table, point))]
    lines = [column_sql(column) for column in table.columns]
    lines += [column for column, _ in points]
    lines.append(f"primary key ({', '.join(table.primary_key)})")
    lines += [
        f"foreign key ({', '.join(foreign_key.columns)}) references "
        f"{foreign_key.references.table} ({', '.join(foreign_key.references.columns)})"
        for foreign_key in table.foreign_keys
    ]
    body = ",\n  ".join(lines)
    statements = [f"create table if not exists {table.name} (\n  {body}\n);"]
    if table.description:
        statements.append(
            f"comment on table {table.name} is {quoted(table.description)};"
        )
    statements += [
        f"comment on column {table.name}.{column.name} is {quoted(comment(column))};"
        for column in table.columns
        if comment(column)
    ]
    statements += [
        f"create index if not exists {table.name}_parent_{number} "
        f"on {table.name} ({', '.join(foreign_key.columns)});"
        for number, foreign_key in enumerate(table.foreign_keys, 1)
        # the index of the primary key serves a foreign key that it starts with
        if foreign_key.columns != table.primary_key[: len(foreign_key.columns)]
    ]
    statements += [index for _, indexes in points for index in indexes]
    return "\n".join(statements)


def header(source: str) -> str:
    return f"-- GENERATED by schemagen from {source}. Do not edit."


def table_files(schema: RelationalSchema) -> dict[str, str]:
    """The SQL files of a relational schema, by their path."""
    first = header(f"{schema.name}-relational-schema.json")
    located = any(table.points for table in schema.tables)
    return {
        f"{schema.name}{suffix}.sql": "\n\n".join(
            [first, *(table_sql(table, point_sql) for table in schema.tables)]
        )
        + "\n"
        for suffix, point_sql in POINTS.items()
        if located or not suffix
    }


def part_sql(view: View, bro_type: str, *, points: bool) -> str:
    """The part of a view with the rows of one BRO type."""
    sources = view.sources[bro_type]

    def taken(column: Column) -> str:
        source = sources.get(column.name, f"cast(null as {TYPES[column.type]})")
        return column.name if source == column.name else f"{source} as {column.name}"

    columns = [
        OBJECT_HASH,
        BRO_ID,
        f"{quoted(bro_type)} as bro_type",
        *(taken(column) for column in view.columns),
        *(point.name for point in view.points if points),
    ]
    return "select\n  " + ",\n  ".join(columns) + f"\nfrom {bro_type}\n"


def view_files(views: list[View]) -> dict[str, str]:
    """The SQL files of the views, by their path."""
    first = header("bro-table-decisions.json and the relational schemas")
    return {
        f"views/{view.name}/{bro_type}{suffix}.sql": f"{first}\n"
        + part_sql(view, bro_type, points=bool(suffix))
        for view in views
        for bro_type in view.sources
        for suffix in ("", "-points")
        if view.points or not suffix
    }

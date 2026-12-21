"""The SQL that creates the tables of a relational schema, for DuckDB and Postgres alike.

Only `bro_location` has points, so only its SQL differs per database:

- `plain` has the `_x`, `_y` and `_epsg` columns only.
- `duckdb-spatial` and `postgis` also have a point for each location, which the
  database makes from those columns. They need the spatial extension or PostGIS.

No name has a database schema in front, so the tables go into the default one. Every
statement can run again: what is already there stays.

A database checks the keys and `nullable`. The other rules of the relational schema (a
choice, a length, a code list) are not in the SQL.
"""

from __future__ import annotations

from collections.abc import Callable

from ..relational_schemas.model import Column, Point, RelationalSchema, Table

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
    "plain": no_point,
    "duckdb-spatial": duckdb_point,
    "postgis": postgis_point,
}
"""How each version of `bro_location` makes a point."""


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


def sql_files(schema: RelationalSchema, shared: set[str]) -> dict[str, str]:
    """The SQL files of a relational schema, by their path. The tables in `shared` are
    in the SQL of `bro`, not in that of each BRO type."""
    own = [t for t in schema.tables if schema.name == "bro" or t.name not in shared]
    located = [t for t in own if t.points]
    if located and schema.name != "bro":
        raise ValueError(f"{schema.name}: {located[0].name} has a point of its own")
    source = f"{schema.name}-relational-schema.json"
    if schema.name == "bro":
        source = "bro-table-decisions.json and the object schemas"
    header = f"-- GENERATED by schemagen from {source}. Do not edit."

    def text(tables: list[Table], point_sql: PointSql = no_point) -> str:
        return "\n\n".join([header, *(table_sql(t, point_sql) for t in tables)]) + "\n"

    files = {f"{schema.name}.sql": text([t for t in own if not t.points])}
    if located:
        files |= {
            f"location/{name}.sql": text(located, point_sql)
            for name, point_sql in POINTS.items()
        }
    return files

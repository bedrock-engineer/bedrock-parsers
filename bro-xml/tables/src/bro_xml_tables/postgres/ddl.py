"""Postgres/PostGIS DDL for a relational schema.

`public.source_file` keeps every loaded file itself, for every type: the tables are
read from it, so they can always be rebuilt from it. That is how a new relational
schema is migrated (see `load.py`). Each BRO type gets its own Postgres schema,
named after the type (`cpt`), holding:

- `relational_schema`: which relational schema its tables follow.
- one table per table of the relational schema, keyed by `object_hash` and its
  indexes, referring to its parent `on delete cascade`. The main table has no
  foreign key to `source_file`: files with the same data have the same object.
  Each point of a table (`_x`, `_y`, `_epsg`) is also a PostGIS geometry that
  Postgres makes from those columns, with a spatial index.
"""

from __future__ import annotations

import hashlib
import json

from ..relational_schema import (
    OBJECT_HASH,
    OBJECT_HASH_TYPE,
    Column,
    Point,
    RelationalSchema,
    Table,
)


def sql_text(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


POSTGRES_TYPES = {
    "text": "text",
    "boolean": "boolean",
    "float": "double precision",
    "integer": "integer",
}


def postgres_type(kind: str) -> str:
    """A type of the relational schema in Postgres: `char(64)` is the same in both."""
    return kind if kind.startswith("char(") else POSTGRES_TYPES[kind]


def column_sql(column: Column) -> str:
    kind = postgres_type(column.type)
    return f"{column.name} {kind}{'' if column.nullable else ' not null'}"


def point_sql(point: Point) -> str:
    """The geometry of a point, made from its columns. No fixed SRID: each keeps
    the CRS its document gives (`EPSG:28992` is SRID 28992)."""
    srid = f"split_part({point.epsg}, ':', -1)::integer"
    return (
        f"{point.name} geometry(Point) generated always as "
        f"(ST_SetSRID(ST_MakePoint({point.x}, {point.y}), {srid})) stored"
    )


def comment(column: Column) -> str:
    """The schema's description of the field, with its unit or code list."""
    unit = f"[{column.unit}]" if column.unit else ""
    code_list = f"[{column.code_list}]" if column.code_list else ""
    return " ".join(p for p in (unit, code_list, column.description) if p)


def relational_schema_hash(relational_schema: RelationalSchema) -> str:
    return hashlib.sha256(
        json.dumps(relational_schema.to_json(), sort_keys=True).encode()
    ).hexdigest()


def key_columns(relational_schema: RelationalSchema, table: Table) -> list[str]:
    """The columns a table has before its own: its key and, for a shared table,
    the columns that point to its parents, which may be null."""
    index = postgres_type(relational_schema.index_type)
    columns = [
        f"{OBJECT_HASH} {postgres_type(relational_schema.object_hash_type)} not null"
    ]
    columns += [f"{name} {index} not null" for name in table.key[1:]]
    columns += [f"{name} {index}" for name in table.parent_columns]
    return columns


SOURCE_FILE = "public.source_file"


def source_file_ddl() -> str:
    sha256 = postgres_type(OBJECT_HASH_TYPE)
    return f"""create table if not exists {SOURCE_FILE} (
  file_hash {sha256} primary key,
  type text not null,
  object_hash {sha256},
  file_name text not null,
  content bytea not null,
  warnings text[] not null,
  loaded_at timestamptz not null default now()
);
create index if not exists source_file_type on {SOURCE_FILE} (type);
create index if not exists source_file_object_hash on {SOURCE_FILE} (object_hash);
comment on table {SOURCE_FILE} is 'Every loaded file itself, for every type, also the ones the parser refused. The tables are read from it and can be rebuilt from it. Leave it out to share the tables without the files.';
comment on column {SOURCE_FILE}.file_hash is 'SHA-256 of the file; loading a file whose hash is here already does nothing.';
comment on column {SOURCE_FILE}.type is 'The type the file was loaded as, such as cpt: the Postgres schema of its tables.';
comment on column {SOURCE_FILE}.object_hash is 'The object the parser made from the file: join on it to find the rows. Several files can have the same one. Null when the parser made none, as for a BRO entry taken out of registration (BRO_DO).';
comment on column {SOURCE_FILE}.content is 'The file itself, byte for byte.';
comment on column {SOURCE_FILE}.warnings is 'What the parser could not read in the file.';
"""


def schema_ddl(postgres_schema: str) -> str:
    return f"""create schema if not exists {postgres_schema};

create table if not exists {postgres_schema}.relational_schema (
  sha256 text not null,
  object_schema text not null,
  created_at timestamptz not null default now()
);
comment on table {postgres_schema}.relational_schema is 'The relational schema the tables of this Postgres schema follow. A different relational schema means rebuilding them from source_file.';
"""


def tables_ddl(relational_schema: RelationalSchema) -> str:
    postgres_schema = relational_schema.type
    statements = []
    for table in relational_schema.tables:
        name = f"{postgres_schema}.{table.name}"
        lines = key_columns(relational_schema, table) + [
            column_sql(c) for c in table.columns
        ]
        lines += [point_sql(p) for p in table.points]
        lines.append(f"primary key ({', '.join(table.key)})")
        for place in table.places:
            if place.parent is None:
                continue
            parent = relational_schema.table(place.parent)
            lines.append(
                f"foreign key ({', '.join(place.parent_key)}) references "
                f"{postgres_schema}.{parent.name} ({', '.join(parent.key)}) on delete cascade"
            )
        for one_of in table.one_of:
            lines.append(
                f"check (num_nonnulls({', '.join(one_of.columns)}) "
                f"{'=' if one_of.required else '<='} 1)"
            )
        if table.shared:
            # a row lies in exactly one of its places
            lies_in = " + ".join(
                f"({table.place_condition(place)})::int" for place in table.places
            )
            lines.append(f"check ({lies_in} = 1)")
        body = ",\n  ".join(lines)
        statements.append(f"create table {name} (\n  {body}\n);")
        if table.description:
            statements.append(
                f"comment on table {name} is {sql_text(table.description)};"
            )
        for column in table.columns:
            if text := comment(column):
                statements.append(
                    f"comment on column {name}.{column.name} is {sql_text(text)};"
                )
        for point in table.points:
            text = f"The point {point.x}, {point.y} in the CRS {point.epsg}, made by Postgres from those columns."
            statements.append(
                f"comment on column {name}.{point.name} is {sql_text(text)};"
            )
        for place in table.places:
            if place.parent_key != table.key[: len(place.parent_key)]:
                statements.append(
                    f"create index on {name} ({', '.join(place.parent_key)});"
                )
        for point in table.points:
            statements.append(f"create index on {name} using gist ({point.name});")
    statements.append(
        f"insert into {postgres_schema}.relational_schema (sha256, object_schema) values "
        f"({sql_text(relational_schema_hash(relational_schema))}, "
        f"{sql_text(json.dumps(relational_schema.source['objectSchema'], sort_keys=True))});"
    )
    return "\n\n".join(statements) + "\n"


def drop_tables_ddl(table_names: list[str], postgres_schema: str) -> str:
    return "".join(
        f"drop table if exists {postgres_schema}.{t} cascade;\n"
        for t in reversed(table_names)
    )


def ddl(relational_schema: RelationalSchema) -> str:
    header = (
        f"-- GENERATED by bro_xml_tables from bro-xml/schemagen/output/schemas/{relational_schema.type}-object.schema.json\n"
        f"-- and bro-xml/tables/input/choices/{relational_schema.type}.json. Do not edit.\n\n"
    )
    return (
        header
        + source_file_ddl()
        + "\n"
        + schema_ddl(relational_schema.type)
        + "\n"
        + tables_ddl(relational_schema)
    )

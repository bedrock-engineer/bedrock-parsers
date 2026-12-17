"""Postgres/PostGIS DDL for a relational schema.

Each BRO type gets its own Postgres schema (`cpt`), holding:

- `document`: every loaded document as delivered, zstd-compressed, with its SHA-256,
  the XSD namespace it declares and where it came from. A deregistered object is a
  document without data. The other tables are derived from it, so they can always
  be rebuilt from it: that is how a new relational schema is migrated (see `load.py`).
- `relational_schema`: which relational schema the derived tables follow.
- one table per table of the relational schema, keyed by `bro_id` and its indexes,
  referring to its parent and, at the top, to `document`, all `on delete cascade`,
  so deleting a document removes everything read from it.
"""

from __future__ import annotations

import hashlib
import json

from ..relational_schema import Column, RelationalSchema, Table


def sql_text(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


# No fixed SRID for a point: each keeps the CRS its document gives.
POSTGRES_TYPES = {
    "text": "text",
    "boolean": "boolean",
    "float": "double precision",
    "integer": "integer",
    "point": "geometry(Point)",
}


def column_sql(column: Column) -> str:
    kind = POSTGRES_TYPES[column.item_type] + ("[]" if column.is_list else "")
    return f"{column.name} {kind}{'' if column.nullable else ' not null'}"


def comment(column: Column) -> str:
    """The schema's description of the field, with its unit or code list."""
    unit = f"[{column.unit}]" if column.unit else ""
    code_list = f"[{column.code_list}]" if column.code_list else ""
    return " ".join(p for p in (unit, code_list, column.description) if p)


def relational_schema_hash(relational_schema: RelationalSchema) -> str:
    return hashlib.sha256(
        json.dumps(relational_schema.to_json(), sort_keys=True).encode()
    ).hexdigest()


def key_columns(table: Table, root: Table) -> list[str]:
    """The columns a table has before its own: its key and, for a shared table,
    the columns that point to its parents, which may be null."""
    columns = []
    if table is not root:
        columns.append("bro_id text not null")
    columns += [f"{name} integer not null" for name in table.key[1:]]
    columns += [f"{name} integer" for name in table.parent_columns]
    return columns


def document_ddl(postgres_schema: str) -> str:
    return f"""create schema if not exists {postgres_schema};

create table if not exists {postgres_schema}.document (
  bro_id text primary key,
  registration_object text not null,
  deregistered boolean not null,
  deregistration_time text,
  namespace text not null,
  xml bytea not null,
  sha256 text not null,
  size integer not null,
  source text,
  loaded_at timestamptz not null default now()
);
comment on table {postgres_schema}.document is 'Every loaded document as delivered. The other tables are read from it and can be rebuilt from it.';
comment on column {postgres_schema}.document.registration_object is 'The element the document holds: the registration object, or BRO_DO for an object BRO took out of registration, which holds no data.';
comment on column {postgres_schema}.document.namespace is 'The namespace of the registration object, which names the XSD release it follows.';
comment on column {postgres_schema}.document.xml is 'The document as delivered, compressed with zstd.';
comment on column {postgres_schema}.document.sha256 is 'SHA-256 of the uncompressed document; a reload skips a document whose hash is unchanged.';

create table if not exists {postgres_schema}.relational_schema (
  sha256 text not null,
  object_schema text not null,
  created_at timestamptz not null default now()
);
comment on table {postgres_schema}.relational_schema is 'The relational schema the tables of this Postgres schema follow. A different relational schema means rebuilding them from document.';
"""


def tables_ddl(relational_schema: RelationalSchema) -> str:
    postgres_schema = relational_schema.postgres_schema
    root = relational_schema.tables[0]
    statements = []
    for table in relational_schema.tables:
        name = f"{postgres_schema}.{table.name}"
        lines = key_columns(table, root) + [column_sql(c) for c in table.columns]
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
        if table is root:
            lines.append(
                f"foreign key (bro_id) references {postgres_schema}.document (bro_id) on delete cascade"
            )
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
        for place in table.places:
            if place.parent_key != table.key[: len(place.parent_key)]:
                statements.append(
                    f"create index on {name} ({', '.join(place.parent_key)});"
                )
        for column in table.columns:
            if column.type == "point":
                statements.append(f"create index on {name} using gist ({column.name});")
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
        + document_ddl(relational_schema.postgres_schema)
        + "\n"
        + tables_ddl(relational_schema)
    )

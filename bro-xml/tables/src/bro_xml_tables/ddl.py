"""Postgres/PostGIS DDL for a table layout.

Each BRO type gets its own Postgres schema (`cpt`), holding:

- `document`: every loaded document as delivered, zstd-compressed, with its SHA-256,
  the XSD namespace it declares and where it came from. A deregistered object is a
  document without data. The other tables are derived from it, so they can always
  be rebuilt from it: that is how a new layout is migrated (see LOADING.md).
- `layout`: which layout the derived tables follow.
- one table per table of the layout, keyed by `bro_id` (and `seq`), referring to
  its parent and, at the top, to `document`, all `on delete cascade`, so deleting
  a document removes everything read from it.
"""

from __future__ import annotations

import hashlib
import json

from .layout import Column, Layout, Table


def sql_text(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def column_sql(column: Column) -> str:
    kind = column.type
    if kind == "geometry":
        # No fixed SRID: each point keeps the CRS its document gives.
        kind = "geometry(Point)"
    return f"{column.name} {kind}{'' if column.nullable else ' not null'}"


def comment(column: Column) -> str:
    """The schema's description of the field, with its unit."""
    unit = f"[{column.unit}]" if column.unit else ""
    return " ".join(p for p in (unit, column.description) if p)


def layout_hash(layout: Layout) -> str:
    return hashlib.sha256(
        json.dumps(layout.to_json(), sort_keys=True).encode()
    ).hexdigest()


def key_columns(table: Table, root: Table) -> list[str]:
    """The columns a table has before its own: its key and its parent's."""
    columns = []
    if table is not root:
        columns.append("bro_id text not null")
    if table.repeats:
        columns.append("seq integer not null")
    for name in table.parent_key:
        if name != "bro_id":
            columns.append(f"{name} integer not null")
    return columns


def document_ddl(schema: str) -> str:
    return f"""create schema if not exists {schema};

create table if not exists {schema}.document (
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
comment on table {schema}.document is 'Every loaded document as delivered. The other tables are read from it and can be rebuilt from it.';
comment on column {schema}.document.registration_object is 'The element the document holds: the registration object, or BRO_DO for an object BRO took out of registration, which holds no data.';
comment on column {schema}.document.namespace is 'The namespace of the registration object, which names the XSD release it follows.';
comment on column {schema}.document.xml is 'The document as delivered, compressed with zstd.';
comment on column {schema}.document.sha256 is 'SHA-256 of the uncompressed document; a reload skips a document whose hash is unchanged.';

create table if not exists {schema}.layout (
  sha256 text not null,
  object_schema text not null,
  created_at timestamptz not null default now()
);
comment on table {schema}.layout is 'The layout the tables of this schema follow. A different layout means rebuilding them from document.';
"""


def tables_ddl(layout: Layout) -> str:
    schema = layout.schema
    root = layout.tables[0]
    statements = []
    for table in layout.tables:
        name = f"{schema}.{table.name}"
        lines = key_columns(table, root) + [column_sql(c) for c in table.columns]
        lines.append(f"primary key ({', '.join(table.key)})")
        if table.parent:
            parent = layout.table(table.parent)
            lines.append(
                f"foreign key ({', '.join(table.parent_key)}) references "
                f"{schema}.{parent.name} ({', '.join(parent.key)}) on delete cascade"
            )
        else:
            lines.append(
                f"foreign key (bro_id) references {schema}.document (bro_id) on delete cascade"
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
        if table.parent_key != table.key[: len(table.parent_key)]:
            statements.append(
                f"create index on {name} ({', '.join(table.parent_key)});"
            )
        for column in table.columns:
            if column.type == "geometry":
                statements.append(f"create index on {name} using gist ({column.name});")
    statements.append(
        f"insert into {schema}.layout (sha256, object_schema) values "
        f"({sql_text(layout_hash(layout))}, "
        f"{sql_text(json.dumps(layout.source['objectSchema'], sort_keys=True))});"
    )
    return "\n\n".join(statements) + "\n"


def drop_tables_ddl(layout_tables: list[str], schema: str) -> str:
    return "".join(
        f"drop table if exists {schema}.{t} cascade;\n" for t in reversed(layout_tables)
    )


def ddl(layout: Layout) -> str:
    header = (
        f"-- GENERATED by bro_xml_tables from bro-xml/schemagen/output/schemas/{layout.type}.schema.json\n"
        f"-- and bro-xml/tables/input/choices/{layout.type}.json. Do not edit.\n\n"
    )
    return header + document_ddl(layout.schema) + "\n" + tables_ddl(layout)

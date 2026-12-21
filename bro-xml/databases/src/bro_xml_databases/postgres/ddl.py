"""Postgres/PostGIS DDL for a relational schema: its tables (`tables.metadata`) in
the Postgres dialect, with what only Postgres has.

`public.source_file` keeps every loaded file itself, for every type: the tables are
read from it, so they can always be rebuilt from it. That is how a new relational
schema is migrated (see `load.py`). Each BRO type gets its own Postgres schema,
named after the type (`cpt`), holding:

- `relational_schema`: which relational schema its tables follow.
- the tables of the relational schema. The main table has no foreign key to
  `source_file`: files with the same data have the same object. Each point of a
  table (`_x`, `_y`, `_epsg`) is also a PostGIS geometry that Postgres makes from
  those columns, with a spatial index.
"""

from __future__ import annotations

import hashlib
import json

from bro_xml_schemagen.relational.model import OBJECT_HASH_TYPE, RelationalSchema
from sqlalchemy import (
    TIMESTAMP,
    Column,
    Computed,
    Index,
    Integer,
    MetaData,
    Table,
    Text,
    cast,
    func,
    insert,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import (
    CreateIndex,
    CreateSchema,
    CreateTable,
    DropSchema,
    SetColumnComment,
    SetTableComment,
)
from sqlalchemy.types import UserDefinedType

from ..tables import metadata, sql_type

DIALECT = postgresql.dialect()


class Point(UserDefinedType):
    """A PostGIS point. No fixed SRID: each keeps the CRS its document gives
    (`EPSG:28992` is SRID 28992)."""

    cache_ok = True

    def get_col_spec(self, **kw) -> str:
        return "geometry(Point)"


def sql(element) -> str:
    """One statement in the Postgres dialect, values written out."""
    text = str(element.compile(dialect=DIALECT, compile_kwargs={"literal_binds": True}))
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


def relational_schema_hash(relational_schema: RelationalSchema) -> str:
    return hashlib.sha256(
        json.dumps(relational_schema.to_json(), sort_keys=True).encode()
    ).hexdigest()


SOURCE_FILE_TABLE = Table(
    "source_file",
    MetaData(schema="public"),
    Column("file_hash", sql_type(OBJECT_HASH_TYPE), primary_key=True, comment="SHA-256 of the file; loading a file whose hash is here already does nothing."),
    Column("type", Text, nullable=False, comment="The type the file was loaded as, such as cpt: the Postgres schema of its tables."),
    Column("object_hash", sql_type(OBJECT_HASH_TYPE), comment="The object the parser made from the file: join on it to find the rows. Several files can have the same one. Null when the parser made none, as for a BRO entry taken out of registration (BRO_DO)."),
    Column("file_name", Text, nullable=False),
    Column("content", postgresql.BYTEA, nullable=False, comment="The file itself, byte for byte."),
    Column("warnings", postgresql.ARRAY(Text), nullable=False, comment="What the parser could not read in the file."),
    Column("loaded_at", TIMESTAMP(timezone=True), nullable=False, server_default=func.now()),
    Index("source_file_type", "type"),
    Index("source_file_object_hash", "object_hash"),
    comment="Every loaded file itself, for every type, also the ones the parser refused. The tables are read from it and can be rebuilt from it. Leave it out to share the tables without the files.",
)  # fmt: skip
SOURCE_FILE = SOURCE_FILE_TABLE.fullname


def relational_schema_table(postgres_schema: str) -> Table:
    return Table(
        "relational_schema",
        MetaData(schema=postgres_schema),
        Column("sha256", Text, nullable=False),
        Column("object_schema", Text, nullable=False),
        Column(
            "created_at",
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=func.now(),
        ),
        comment="The relational schema the tables of this Postgres schema follow. A different relational schema means rebuilding them from source_file.",
    )


def created(table: Table, *, if_not_exists: bool = False) -> list[str]:
    """A table, its comments and its indexes."""
    statements = [sql(CreateTable(table, if_not_exists=if_not_exists))]
    if table.comment:
        statements.append(sql(SetTableComment(table)))
    statements += [sql(SetColumnComment(c)) for c in table.columns if c.comment]
    statements += [
        sql(CreateIndex(index, if_not_exists=if_not_exists))
        for index in sorted(table.indexes, key=lambda i: i.name)
    ]
    return statements


def bookkeeping(postgres_schema: str) -> list[str]:
    """`source_file`, and the Postgres schema of a type with its `relational_schema`,
    when they are not there yet."""
    return [
        *created(SOURCE_FILE_TABLE, if_not_exists=True),
        sql(CreateSchema(postgres_schema, if_not_exists=True)),
        *created(relational_schema_table(postgres_schema), if_not_exists=True),
    ]


def with_points(relational_schema: RelationalSchema) -> MetaData:
    """The tables in their Postgres schema, each point also a geometry."""
    meta = metadata(relational_schema, schema=relational_schema.type)
    for table in relational_schema.tables:
        sql_table = meta.tables[f"{relational_schema.type}.{table.name}"]
        for point in table.points:
            c = sql_table.c
            geometry = Column(
                point.name,
                Point(),
                Computed(
                    func.ST_SetSRID(
                        func.ST_MakePoint(c[point.x], c[point.y]),
                        cast(func.split_part(c[point.epsg], ":", -1), Integer),
                    ),
                    persisted=True,
                ),
                comment=f"The point {point.x}, {point.y} in the CRS {point.epsg}, made by Postgres from those columns.",
            )
            sql_table.append_column(geometry)
            Index(None, geometry, postgresql_using="gist")
    return meta


def tables(relational_schema: RelationalSchema) -> list[str]:
    """The tables of a relational schema, and the row that says which it is."""
    meta = with_points(relational_schema)
    statements = [
        s
        for table in relational_schema.tables
        for s in created(meta.tables[f"{relational_schema.type}.{table.name}"])
    ]
    statements.append(
        sql(
            insert(relational_schema_table(relational_schema.type)).values(
                sha256=relational_schema_hash(relational_schema),
                object_schema=json.dumps(
                    relational_schema.source["objectSchema"], sort_keys=True
                ),
            )
        )
    )
    return statements


def dropped(postgres_schema: str) -> list[str]:
    """The Postgres schema of a type, gone with all its tables."""
    return [sql(DropSchema(postgres_schema, cascade=True, if_exists=True))]


def ddl(relational_schema: RelationalSchema) -> str:
    header = f"-- GENERATED by bro_xml_databases from bro-xml/schemagen/output/relational_schemas/{relational_schema.type}-relational-schema.json. Do not edit.\n\n"
    statements = bookkeeping(relational_schema.type) + tables(relational_schema)
    return header + "".join(f"{s};\n\n" for s in statements).rstrip("\n") + "\n"

"""Postgres/PostGIS DDL for a relational schema: its tables (`tables.metadata`) in
the Postgres dialect, with what only Postgres has.

`public.source_file` and `public.source_file_warning` keep every loaded file, for
every type. Each BRO type gets its own Postgres schema, named after the type (`cpt`),
holding its `relational_schema` and the tables of the relational schema. The main
table has no foreign key to `source_file`: files with the same data have the same
object. Each point of a table (`_x`, `_y`, `_epsg`) is also a PostGIS geometry that
Postgres makes from those columns, with a spatial index.
"""

from __future__ import annotations

from bro_xml_schemagen.relational_schemas.model import RelationalSchema
from sqlalchemy import (
    Column,
    Computed,
    Index,
    Integer,
    MetaData,
    Table,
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

from ..tables import (
    metadata,
    relational_schema_row,
    relational_schema_table,
    source_file_tables,
)

DIALECT = postgresql.dialect()


class Point(UserDefinedType):
    """A PostGIS point. Each keeps the CRS its document gives (`EPSG:28992` is SRID
    28992); when every row has the same one, the column has that SRID."""

    cache_ok = True

    def __init__(self, crs: str = "") -> None:
        self.crs = crs

    def get_col_spec(self, **kw) -> str:
        if self.crs:
            return f"geometry(Point, {self.crs.removeprefix('EPSG:')})"
        return "geometry(Point)"


def sql(element) -> str:
    """One statement in the Postgres dialect, values written out."""
    text = str(element.compile(dialect=DIALECT, compile_kwargs={"literal_binds": True}))
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


SOURCE_FILE_TABLE, SOURCE_FILE_WARNING_TABLE = source_file_tables(
    MetaData(schema="public")
)
SOURCE_FILE = SOURCE_FILE_TABLE.fullname
SOURCE_FILE_WARNING = SOURCE_FILE_WARNING_TABLE.fullname


def type_table(postgres_schema: str) -> Table:
    """The `relational_schema` of a type, in its Postgres schema."""
    return relational_schema_table(MetaData(schema=postgres_schema))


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


def bookkeeping(postgres_schema: str, keeps_files: bool = True) -> list[str]:
    """`source_file` and `source_file_warning` (unless `keeps_files` is false), and
    the Postgres schema of a type with its `relational_schema`, when they are not
    there yet."""
    files = [SOURCE_FILE_TABLE, SOURCE_FILE_WARNING_TABLE] if keeps_files else []
    return [
        *(s for table in files for s in created(table, if_not_exists=True)),
        sql(CreateSchema(postgres_schema, if_not_exists=True)),
        *created(type_table(postgres_schema), if_not_exists=True),
    ]


def with_points(relational_schema: RelationalSchema) -> MetaData:
    """The tables in their Postgres schema, each point also a geometry."""
    meta = metadata(relational_schema, schema=relational_schema.name)
    for table in relational_schema.tables:
        sql_table = meta.tables[f"{relational_schema.name}.{table.name}"]
        for point in table.points:
            c = sql_table.c
            geometry = Column(
                point.name,
                Point(point.crs),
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
        for s in created(meta.tables[f"{relational_schema.name}.{table.name}"])
    ]
    statements.append(
        sql(
            insert(type_table(relational_schema.name)).values(
                relational_schema_row(relational_schema)
            )
        )
    )
    return statements


def dropped(postgres_schema: str) -> list[str]:
    """The Postgres schema of a type, gone with all its tables."""
    return [sql(DropSchema(postgres_schema, cascade=True, if_exists=True))]


def ddl(relational_schema: RelationalSchema) -> str:
    header = f"-- GENERATED by bro_xml_databases from bro-xml/schemagen/output/relational-schemas/{relational_schema.name}-relational-schema.json. Do not edit.\n\n"
    statements = bookkeeping(relational_schema.name) + tables(relational_schema)
    return header + "".join(f"{s};\n\n" for s in statements).rstrip("\n") + "\n"

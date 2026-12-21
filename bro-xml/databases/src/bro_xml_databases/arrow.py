"""Rows of a relational schema's tables (`bro_xml_parser.project`) as Arrow tables,
which ADBC loads into a database."""

from __future__ import annotations

import pyarrow as pa
from bro_xml_schemagen.relational_schemas.model import (
    OBJECT_HASH,
    Column,
    RelationalSchema,
    Table,
)

ARROW = {
    "text": pa.string(),
    "boolean": pa.bool_(),
    "float": pa.float64(),
    "integer": pa.int32(),
}


def arrow_of(kind: str) -> pa.DataType:
    """A type of the relational schema in Arrow: `char(64)` is a string."""
    return pa.string() if kind.startswith("char(") else ARROW[kind]


def arrow_type(column: Column) -> pa.DataType:
    return arrow_of(column.type)


def arrow_schema(relational_schema: RelationalSchema, table: Table) -> pa.Schema:
    index = arrow_of(relational_schema.index_type)
    fields = [
        pa.field(
            OBJECT_HASH, arrow_of(relational_schema.object_hash_type), nullable=False
        )
    ]
    fields += [pa.field(name, index, nullable=False) for name in table.key[1:]]
    # a shared table's row points to one of its parents
    fields += [pa.field(name, index) for name in table.parent_columns]
    fields += [
        pa.field(c.name, arrow_type(c), nullable=c.nullable) for c in table.columns
    ]
    return pa.schema(fields)


def arrow(
    relational_schema: RelationalSchema, rows: dict[str, list[dict]]
) -> dict[str, pa.Table]:
    """Rows per table (of one or many documents) as Arrow tables."""
    return {
        table.name: pa.Table.from_pylist(
            rows.get(table.name, []), schema=arrow_schema(relational_schema, table)
        )
        for table in relational_schema.tables
    }

"""Rows of a relational schema's tables (`bro_xml_parser.project`) as Arrow tables,
which ADBC loads into a database."""

from __future__ import annotations

import pyarrow as pa
from bro_xml_schemagen.relational_schemas.model import RelationalSchema, Table

ARROW = {
    "string": pa.string(),
    "bool": pa.bool_(),
    "int32": pa.int32(),
    "float64": pa.float64(),
}


def arrow_schema(table: Table) -> pa.Schema:
    return pa.schema(
        [pa.field(c.name, ARROW[c.type], nullable=c.nullable) for c in table.columns]
    )


def arrow(
    relational_schema: RelationalSchema, rows: dict[str, list[dict]]
) -> dict[str, pa.Table]:
    """Rows per table (of one or many documents) as Arrow tables."""
    return {
        table.name: pa.Table.from_pylist(
            rows.get(table.name, []), schema=arrow_schema(table)
        )
        for table in relational_schema.tables
    }

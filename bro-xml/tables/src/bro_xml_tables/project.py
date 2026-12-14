"""A parsed document as rows of its type's tables, in Arrow.

The projection needs nothing but the layout: each table reads the instances at its
object path (one, or one per list item or CSV row), numbers them in document order
(`seq`), finds its parent's instance among their ancestors, and reads each column
from its field. A code is read as its code; a location as a PostGIS point (EWKB,
which PostGIS reads from a bytea in binary COPY).
"""

from __future__ import annotations

import struct
from collections.abc import Iterator

import pyarrow as pa

from .layout import Column, Layout, Table

ARROW = {
    "text": pa.string(),
    "boolean": pa.bool_(),
    "double precision": pa.float64(),
    "integer": pa.int32(),
    "geometry": pa.binary(),
}


def ewkb_point(location: dict) -> bytes:
    """A point as little-endian EWKB with its SRID: type 1 with the SRID flag."""
    srid = int(location["epsg"].rsplit(":", 1)[-1])
    return struct.pack("<BIidd", 1, 0x20000001, srid, location["x"], location["y"])


def instances(
    node, path: list[str], lineage: tuple = ()
) -> Iterator[tuple[dict, tuple]]:
    """The objects at `path` below `node`, in document order, each with the objects
    it lies in (its lineage), outermost first."""
    if node is None:
        return
    if isinstance(node, list):
        for item in node:
            yield from instances(item, path, lineage)
        return
    if not path:
        yield node, lineage
        return
    yield from instances(node.get(path[0]), path[1:], (*lineage, node))


def value(instance: dict, column: Column):
    node = instance
    for name in column.field.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(name)
    if node is None:
        return None
    if column.type == "geometry":
        return ewkb_point(node)
    if isinstance(node, dict):
        if "code" in node:
            return node["code"]
        if "voidReason" in node:
            return node["voidReason"]
        raise ValueError(
            f"{column.field}: a {sorted(node)} object for a {column.type} column"
        )
    if column.type == "text":
        return str(node)
    return node


def path(table: Table) -> list[str]:
    return [p for p in table.at.split(".") if p]


def project(layout: Layout, parsed: dict, bro_id: str) -> dict[str, list[dict]]:
    """The rows of every table for one parsed document."""
    rows: dict[str, list[dict]] = {}
    seqs: dict[str, dict[int, int]] = {}
    for table in layout.tables:
        table_rows = []
        seqs[table.name] = {}
        parent = layout.table(table.parent) if table.parent else None
        for seq, (instance, lineage) in enumerate(instances(parsed, path(table)), 1):
            seqs[table.name][id(instance)] = seq
            row = {"bro_id": bro_id}
            if table.repeats:
                row["seq"] = seq
            if parent is not None and parent.repeats:
                owner = next(o for o in lineage if id(o) in seqs[parent.name])
                row[f"{parent.name}_seq"] = seqs[parent.name][id(owner)]
            for column in table.columns:
                row[column.name] = value(instance, column)
            if not table.at:
                row["bro_id"] = bro_id
            table_rows.append(row)
        rows[table.name] = table_rows
    return rows


def schema(layout: Layout, table: Table) -> pa.Schema:
    fields = [pa.field("bro_id", pa.string(), nullable=False)]
    if table.repeats:
        fields.append(pa.field("seq", pa.int32(), nullable=False))
    for name in table.parent_key[1:]:
        fields.append(pa.field(name, pa.int32(), nullable=False))
    fields += [
        pa.field(c.name, ARROW[c.type], nullable=c.nullable)
        for c in table.columns
        if c.name != "bro_id"
    ]
    return pa.schema(fields)


def arrow(layout: Layout, rows: dict[str, list[dict]]) -> dict[str, pa.Table]:
    """Rows per table (of one or many documents) as Arrow tables."""
    return {
        table.name: pa.Table.from_pylist(
            rows.get(table.name, []), schema=schema(layout, table)
        )
        for table in layout.tables
    }

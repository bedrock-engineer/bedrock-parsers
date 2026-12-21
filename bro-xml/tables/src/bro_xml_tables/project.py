"""A parsed document as rows of its type's tables, in Arrow.

The projection needs nothing but the relational schema: each table reads the instances of its
object below each row of its parent, at each of its places (one, or one per list
item or CSV row), keys each by its parent's key and its position in the list it
is (a shared table: in the document, pointing to the row it was found in), and
reads each column from its field. A code is read as its code, a list of values as a list; a location
as a PostGIS point (EWKB, which PostGIS reads from a bytea in binary COPY).
"""

from __future__ import annotations

import struct
from collections.abc import Iterator

import pyarrow as pa

from .relational_schema import OBJECT_HASH, Column, RelationalSchema, Table

ARROW = {
    "text": pa.string(),
    "boolean": pa.bool_(),
    "float": pa.float64(),
    "integer": pa.int32(),
    "point": pa.binary(),
}


def arrow_of(kind: str) -> pa.DataType:
    """A type of the relational schema in Arrow: `char(64)` is a string."""
    return pa.string() if kind.startswith("char(") else ARROW[kind]


def arrow_type(column: Column) -> pa.DataType:
    item = arrow_of(column.item_type)
    return pa.list_(item) if column.is_list else item


def ewkb_point(location: dict) -> bytes:
    """A point as little-endian EWKB with its SRID: type 1 with the SRID flag."""
    srid = int(location["epsg"].rsplit(":", 1)[-1])
    return struct.pack("<BIidd", 1, 0x20000001, srid, location["x"], location["y"])


def instances(node, path: list[str]) -> Iterator[dict]:
    """The objects at `path` below `node`, in document order."""
    if node is None:
        return
    if isinstance(node, list):
        for item in node:
            yield from instances(item, path)
        return
    if not path:
        yield node
        return
    yield from instances(node.get(path[0]), path[1:])


def document_order(node, order: dict[int, int] | None = None) -> dict[int, int]:
    """The position of every object of a parsed document, depth first."""
    order = {} if order is None else order
    if isinstance(node, dict):
        order[id(node)] = len(order)
        for child in node.values():
            document_order(child, order)
    elif isinstance(node, list):
        for item in node:
            document_order(item, order)
    return order


def value(instance: dict, column: Column):
    node = instance
    for name in column.field.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(name)
    if node is None:
        return None
    if column.is_list:
        # an empty list is NULL, like an absent value
        return [
            item["code"] if isinstance(item, dict) else item for item in node
        ] or None
    if column.type == "point":
        return ewkb_point(node)
    if isinstance(node, dict):
        if "code" in node:
            return node["code"]
        if set(node) == {"voidReason"}:
            # a void date: its reason has a column of its own
            return None
        raise ValueError(
            f"{column.field}: a {sorted(node)} object for a {column.type} column"
        )
    if column.type == "text":
        return str(node)
    return node


def project(
    relational_schema: RelationalSchema, parsed: dict, object_hash: str
) -> dict[str, list[dict]]:
    """The rows of every table for one parsed object, whose hash is `object_hash`."""
    order = document_order(parsed)
    rows: dict[str, list[dict]] = {}
    found: dict[str, list[dict]] = {}  # per table: the object of each row
    keys: dict[
        str, dict[int, tuple]
    ] = {}  # per table: object id → key after object_hash
    for table in relational_schema.tables:
        objects = []  # (object, its place, the object of the row it lies in)
        for place in table.places:
            if place.parent is None:
                objects.append((parsed, place, None))
                continue
            at = [p for p in place.at.split(".") if p]
            for owner in found[place.parent]:
                objects += [(o, place, owner) for o in instances(owner, at)]
        objects.sort(key=lambda found_object: order[id(found_object[0])])
        found[table.name] = [o for o, _, _ in objects]
        keys[table.name] = {}
        positions: dict[int, int] = {}  # per row of the parent: items so far
        table_rows = []
        for number, (instance, place, owner) in enumerate(objects, 1):
            above = keys[place.parent][id(owner)] if place.parent else ()
            if table.shared:
                key = (number,)
            elif table.index:
                positions[id(owner)] = positions.get(id(owner), 0) + 1
                key = (*above, positions[id(owner)])
            else:
                key = above
            keys[table.name][id(instance)] = key
            row = {
                OBJECT_HASH: object_hash,
                **dict(zip(table.key[1:], key, strict=True)),
            }
            for name in table.parent_columns:
                row[name] = None
            if table.shared:
                row.update(zip(place.parent_key[1:], above, strict=True))
            for column in table.columns:
                row[column.name] = value(instance, column)
            table_rows.append(row)
        rows[table.name] = table_rows
    return rows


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

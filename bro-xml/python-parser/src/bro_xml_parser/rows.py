"""A parsed object as the rows of its type's tables.

The projection needs nothing but the relational schema, as
`bro_xml_schemagen.relational_schemas.read` gives it: each table reads the instances of its
object below each row of its parent, at its object path (one, or one per list
item or CSV row), keys each by its parent's key and its position in the list it
is (a shared table: in the document, pointing to the row it was found in), and
reads each column from its object path. A code is read as its code. A table of a list of
values has a row per value, whose column reads the value itself (object path "").
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # only its shape: the parser does not need schemagen to run
    from bro_xml_schemagen.relational_schemas.model import Column, RelationalSchema


def names(object_path: str) -> list[str]:
    """The names of the fields on the way to `object_path`."""
    return [name for name in object_path.split("/") if name]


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
    for name in names(column.object_path):
        if not isinstance(node, dict):
            return None
        node = node.get(name)
    if node is None:
        return None
    if isinstance(node, dict):
        if "code" in node:
            return node["code"]
        if set(node) == {"voidReason"}:
            # a void date: its reason has a column of its own
            return None
        raise ValueError(
            f"{column.object_path}: a {sorted(node)} object for a {column.type} column"
        )
    if column.type == "string":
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
        # (object, the foreign key to its parent, the object of the row it lies in)
        objects = [] if table.foreign_keys else [(parsed, None, None)]
        for foreign_key in table.foreign_keys:
            path = names(table.object_path_in(foreign_key))
            for owner in found[foreign_key.references.table]:
                objects += [(o, foreign_key, owner) for o in instances(owner, path)]
        # a text in a list of values is no object: it takes its owner's place,
        # and the stable sort keeps it in its list's order
        objects.sort(
            key=lambda found: order[
                id(found[0] if isinstance(found[0], dict) else found[2])
            ]
        )
        found[table.name] = [o for o, _, _ in objects]
        keys[table.name] = {}
        positions: dict[int, int] = {}  # per row of the parent: items so far
        table_rows = []
        for number, (instance, foreign_key, owner) in enumerate(objects, 1):
            above = keys[foreign_key.references.table][id(owner)] if foreign_key else ()
            if table.shared:
                key = (number,)
            elif table.index:
                positions[id(owner)] = positions.get(id(owner), 0) + 1
                key = (*above, positions[id(owner)])
            else:
                key = above
            keys[table.name][id(instance)] = key
            # the key starts with the object hash (`object_hash`)
            row = {
                table.primary_key[0]: object_hash,
                **dict(zip(table.primary_key[1:], key, strict=True)),
            }
            for name in table.parent_columns:
                row[name] = None
            if table.shared:
                row.update(zip(foreign_key.columns[1:], above, strict=True))
            for column in table.value_columns:
                row[column.name] = value(instance, column)
            table_rows.append(row)
        rows[table.name] = table_rows
    return rows

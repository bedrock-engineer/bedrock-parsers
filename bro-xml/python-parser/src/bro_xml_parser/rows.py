"""A parsed object as the rows of its type's tables.

The projection needs nothing but the parsed object and the relational schema, as it is
in the file (`relational_schema`): each table reads the instances of its object below
each row of its parent, at its object path (one, or one per list item or CSV row), keys
each by its parent's key and its position in the list it is (a shared table: in the
document, pointing to the row it was found in), and reads each column from its object
path. A code is read as its code. A table of a list of values has a row per value,
whose column reads the value itself (object path "").
"""

from __future__ import annotations

from collections.abc import Iterator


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


def value(instance: dict, column: dict):
    node = instance
    for name in names(column["objectPath"]):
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
            f"{column['objectPath']}: a {sorted(node)} object for a {column['type']} column"
        )
    if column["type"] == "string":
        return str(node)
    return node


def project(
    relational_schema: dict, parsed: dict, object_hash: str
) -> dict[str, list[dict]]:
    """The rows of every table for one parsed object, whose hash is `object_hash`."""
    order = document_order(parsed)
    rows: dict[str, list[dict]] = {}
    found: dict[str, list[dict]] = {}  # per table: the object of each row
    keys: dict[str, dict[int, tuple]] = {}  # per table: object id → key after the hash
    for table in relational_schema["tables"]:
        name = table["name"]
        hash_column, *indexes = table["primaryKey"]
        foreign_keys = table.get("foreignKeys", [])
        # the same object in several places: each row points to one of its parents
        shared = len(foreign_keys) > 1
        # (object, the foreign key to its parent, the object of the row it lies in)
        objects = [] if foreign_keys else [(parsed, None, None)]
        for foreign_key in foreign_keys:
            path = names((foreign_key if shared else table)["objectPath"])
            for owner in found[foreign_key["references"]["table"]]:
                objects += [(o, foreign_key, owner) for o in instances(owner, path)]
        # a text in a list of values is no object: it takes its owner's place,
        # and the stable sort keeps it in its list's order
        objects.sort(
            key=lambda found: order[
                id(found[0] if isinstance(found[0], dict) else found[2])
            ]
        )
        found[name] = [o for o, _, _ in objects]
        keys[name] = {}
        positions: dict[int, int] = {}  # per row of the parent: items so far
        table_rows = []
        for number, (instance, foreign_key, owner) in enumerate(objects, 1):
            above = (
                keys[foreign_key["references"]["table"]][id(owner)]
                if foreign_key
                else ()
            )
            if shared:
                key = (number,)
            elif len(indexes) > len(above):
                # an index of its own, after those of its parent
                positions[id(owner)] = positions.get(id(owner), 0) + 1
                key = (*above, positions[id(owner)])
            else:
                key = above
            keys[name][id(instance)] = key
            # the columns of the keys that are not set below point to another parent
            row = {
                column["name"]: None
                for column in table["columns"]
                if "default" not in column
            }
            row[hash_column] = object_hash
            row.update(zip(indexes, key, strict=True))
            if shared:
                row.update(zip(foreign_key["columns"][1:], above, strict=True))
            for column in table["columns"]:
                if "objectPath" in column:
                    row[column["name"]] = value(instance, column)
            table_rows.append(row)
        rows[name] = table_rows
    return rows

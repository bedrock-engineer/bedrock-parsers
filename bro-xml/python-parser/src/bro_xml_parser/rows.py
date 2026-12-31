"""A parsed object as the rows of its type's tables.

The projection needs nothing but the relational schema: each table reads the instances of its
object below each row of its parent, at its object path (one, or one per list
item or CSV row), keys each by its parent's key and its position in the list it
is (a shared table: in the document, pointing to the row it was found in), and
reads each column from its object path. A code is read as its code. A list of values is
one column with a list.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import date, datetime
from functools import cache

from .parser import Json


@cache
def names(object_path: str) -> tuple[str, ...]:
    """The names of the object properties on the way to `object_path`."""
    return tuple(name for name in object_path.split("/") if name)


def instances(node, path: tuple[str, ...]) -> Iterator[dict]:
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


def values(node, path: tuple[str, ...]) -> list | None:
    """What is at `path` in each item of the list on the way there. None when the object
    that has the list is absent."""
    if isinstance(node, list):
        items = [item[path[0]] for item in node] if path else node
        return items
    if node is None:
        return None
    return values(node.get(path[0]), path[1:])


def text(item) -> str:
    return item["code"] if isinstance(item, dict) else str(item)


def reader(column: dict) -> Callable[[dict], object]:
    """What reads the value of `column` from an instance of its table's object."""
    path = names(column["objectPath"])
    kind = column["type"]
    if kind.startswith("list<"):

        def read_list(instance: dict):
            found = values(instance, path)
            return None if found is None else [text(item) for item in found]

        return read_list
    convert: Callable[[str], object] | None
    if kind == "string":
        convert = str
    elif kind == "date32":
        convert = date.fromisoformat
    elif kind.startswith("timestamp"):
        convert = datetime.fromisoformat
    else:
        convert = None

    def read(instance: dict):
        node: Json = instance
        for name in path:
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
                f"{column['objectPath']}: a {sorted(node)} object for a {kind} column"
            )
        return node if convert is None else convert(str(node))

    return read


def has_value(node) -> bool:
    """Whether there is a value in `node`, at any level."""
    if isinstance(node, dict):
        return any(has_value(item) for item in node.values())
    if isinstance(node, list):
        return any(has_value(item) for item in node)
    return node is not None


def left_out(
    relational_schema: dict, parsed: dict, where: str = "the tables"
) -> list[str]:
    """A warning for each object property that is in no table (`omitted` in the relational
    schema), but has a value in this parsed object. `where` says what it is not in."""
    paths = [
        names(omitted["objectPath"]) for omitted in relational_schema.get("omitted", [])
    ]
    return [
        f"Not in {where}: {'/'.join(path)}"
        for path in paths
        if any(has_value(node) for node in instances(parsed, path))
    ]


def project(
    relational_schema: dict, parsed: dict, object_hash: object
) -> dict[str, list[dict]]:
    """The rows of every table for one parsed object, whose key is `object_hash`."""
    order: dict[int, int] = {}  # made only when a table has several parents
    rows: dict[str, list[dict]] = {}
    found: dict[str, list[dict]] = {}  # per table: the object of each row
    keys: dict[
        str, dict[int, tuple]
    ] = {}  # per table: object id → key after object_hash
    for table in relational_schema["tables"]:
        name = table["name"]
        hash_column, *indexes = table["primaryKey"]
        foreign_keys = table.get("foreignKeys", [])
        # the same object in several places: each row points to one of its parents
        shared = any("objectPath" in foreign_key for foreign_key in foreign_keys)
        # one row for the whole object: the main table
        whole_object = "objectPath" not in table and not shared
        # (object, the foreign key to its parent, the object of the row it lies in)
        objects: list[tuple[dict, dict | None, dict | None]] = (
            [(parsed, None, None)] if whole_object else []
        )
        for to_parent in [] if whole_object else foreign_keys:
            path = names((to_parent if shared else table)["objectPath"])
            for parent in found[to_parent["references"]["table"]]:
                objects += [(o, to_parent, parent) for o in instances(parent, path)]
        if len(foreign_keys) > 1:
            # from several parents: put them back in document order. From one, they
            # already are, as the parent's rows are
            order = order or document_order(parsed)
            objects.sort(key=lambda found: order[id(found[0])])
        found[name] = [o for o, _, _ in objects]
        keys[name] = {}
        positions: dict[int, int] = {}  # per row of the parent: items so far
        readers = [
            (column["name"], reader(column))
            for column in table["columns"]
            if "objectPath" in column
        ]
        table_rows = []
        for number, (instance, foreign_key, owner) in enumerate(objects, 1):
            above: tuple[int, ...] = (
                keys[foreign_key["references"]["table"]][id(owner)]
                if foreign_key
                else ()
            )
            key: tuple[int, ...]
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
            row: dict[str, object] = {
                column["name"]: None for column in table["columns"]
            }
            row[hash_column] = object_hash
            row.update(zip(indexes, key, strict=True))
            if shared and foreign_key:
                row.update(zip(foreign_key["columns"][1:], above, strict=True))
            for column_name, read in readers:
                row[column_name] = read(instance)
            table_rows.append(row)
        rows[name] = table_rows
    return rows

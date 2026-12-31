"""Files as one Arrow table per BRO registration type, with a row for each BRO entry: for one
analysis, where nothing needs a key.

The tables come from the relational schema, so they hold what `tables` holds, of the same
types: its columns are the values, at their object paths, and its tables say where a list
(a table with an index of its own) or an object that can be absent (one without) lies in
the entry. A value that a column reads from inside another, such as the void reason of a
date, lies beside it: `researchReportDateVoidReason` beside `researchReportDate`. The unit,
code list and description of a column are in the metadata of its field.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import cache

import pyarrow as pa

from .arrow import ARROW, SHOWN, File, contents
from .bro_registration_type import find_bro_registration_type
from .files import object_schema, relational_schema, types
from .parser import Parser, UnreadableFile, dispatch_document, read_xml
from .rows import left_out, names, reader

SOURCE = "source"
"""The field of each row with the name of its file and what could not be read in it."""

SOURCE_TYPE = pa.struct(
    [pa.field("fileName", pa.string()), pa.field("warnings", pa.list_(pa.string()))]
)

METADATA = ("unit", "codeList", "description")
"""What of a column goes into the metadata of its field."""


@dataclass
class Leaf:
    """A value: one column."""

    column: dict
    read: Callable[[dict], object]


@dataclass
class Group:
    """An object inside the instance of a table, at `path` below it, or the instance itself."""

    path: tuple[str, ...]
    fields: dict[str, Leaf | Group | Nested] = field(default_factory=dict)


@dataclass
class Nested:
    """The instances of the child table `table` at `path` below the instance of its parent: a
    list of them, or one that can be absent."""

    table: str
    path: tuple[str, ...]
    shape: Group
    many: bool


def entries(files: File | Iterable[File]) -> dict[str, pa.Table]:
    """The BRO entries of BRO-XML files, as a table for each BRO registration type among them,
    such as `cpt`, with one row for each file. A row is the BRO entry: what lies in a list is
    a list, what can be absent a struct that can be null, with the names of the object schema.
    The field `source` has the name of the file and the warnings, what could not be read in it.

    A file that can't be read is left out, and one Python warning names the files that are left
    out, or as many as fit, with their reasons. Each file gives a row: the same file twice
    gives two."""
    parsers: dict[str, Parser] = {}
    rows: dict[str, list[dict]] = {}
    dropped: list[tuple[str, str]] = []
    for file_name, data in contents(files):
        try:
            document = dispatch_document(read_xml(data))
            bro_registration_type = find_bro_registration_type(document)
            if bro_registration_type not in parsers:
                parsers[bro_registration_type] = Parser(
                    object_schema(bro_registration_type)
                )
            parsed = parsers[bro_registration_type].parse_document(document)
        except UnreadableFile as error:
            dropped.append((file_name, str(error)))
            continue
        problems = parsed.warnings + left_out(
            relational_schema(bro_registration_type), parsed.object, "the entries"
        )
        row = value(shape(bro_registration_type), parsed.object)
        rows.setdefault(bro_registration_type, []).append(
            {SOURCE: {"fileName": file_name, "warnings": problems}, **row}
        )
    if dropped:
        warnings.warn(left_out_files(dropped), stacklevel=2)
    return {
        name: pa.Table.from_pylist(rows[name], schema=arrow_schema(name))
        for name in types()
        if name in rows
    }


def left_out_files(dropped: list[tuple[str, str]]) -> str:
    """The warning for the files that could not be read, with their reasons."""
    shown = [f"{name}: {reason}" for name, reason in dropped[:SHOWN]]
    more = len(dropped) - len(shown)
    many = f"{len(dropped)} files are" if len(dropped) > 1 else "1 file is"
    return f"{many} left out of the entries. {'; '.join(shown)}" + (
        f"; and {more} more" if more else ""
    )


@cache
def arrow_schema(bro_registration_type: str) -> pa.Schema:
    """The Arrow schema of the entries of a BRO registration type."""
    root = shape(bro_registration_type)
    return pa.schema([pa.field(SOURCE, SOURCE_TYPE), *fields(root)])


def fields(group: Group) -> list[pa.Field]:
    return [
        pa.field(name, arrow_type(node), **meta(node))
        for name, node in group.fields.items()
    ]


def arrow_type(node: Leaf | Group | Nested) -> pa.DataType:
    if isinstance(node, Leaf):
        return ARROW[node.column["type"]]
    if isinstance(node, Group):
        return pa.struct(fields(node))
    inner = pa.struct(fields(node.shape))
    return pa.list_(inner) if node.many else inner


def meta(node: Leaf | Group | Nested) -> dict:
    if not isinstance(node, Leaf):
        return {}
    found = {key: str(node.column[key]) for key in METADATA if key in node.column}
    return {"metadata": found} if found else {}


def value(group: Group, instance: dict) -> dict:
    """The row of an instance of a table, or of the object at `group.path` in it."""
    out: dict[str, object] = {}
    for name, node in group.fields.items():
        if isinstance(node, Leaf):
            out[name] = node.read(instance)
        elif isinstance(node, Group):
            out[name] = (
                None if at(instance, node.path) is None else value(node, instance)
            )
        else:
            found = at(instance, node.path)
            if found is None:
                out[name] = None
            elif node.many:
                out[name] = [value(node.shape, item) for item in found]
            else:
                out[name] = value(node.shape, found)
    return out


def at(instance: dict, path: tuple[str, ...]):
    """What is at `path` in `instance`, or None."""
    node: object = instance
    for name in path:
        if not isinstance(node, dict):
            return None
        node = node.get(name)
    return node


@cache
def shape(bro_registration_type: str) -> Group:
    """What the entries of a BRO registration type hold, from its relational schema."""
    schema = relational_schema(bro_registration_type)
    tables = schema["tables"]
    children: dict[str, list[tuple[dict, str]]] = {}
    for table in tables[1:]:
        for foreign_key in table.get("foreignKeys", []):
            # a shared table names its place under each parent on the foreign key
            path = foreign_key.get("objectPath", table.get("objectPath"))
            children.setdefault(foreign_key["references"]["table"], []).append(
                (table, path)
            )
    by_name = {table["name"]: table for table in tables}
    lists = object_lists(bro_registration_type)

    def table_shape(table: dict, absolute: str) -> Group:
        root = Group(())
        paths = [
            names(column["objectPath"])
            for column in table["columns"]
            if "objectPath" in column
        ]
        for column in table["columns"]:
            if "objectPath" in column:
                place(
                    root,
                    beside(names(column["objectPath"]), paths),
                    Leaf(column, reader(column)),
                )
        for child, path in children.get(table["name"], []):
            inner = names(path)
            below = f"{absolute}/{'/'.join(inner)}"
            many = (
                below in lists
                if any("objectPath" in fk for fk in child.get("foreignKeys", []))
                else own_index(child, by_name)
            )
            nested = Nested(child["name"], inner, table_shape(child, below), many)
            place(root, inner, nested)
        return root

    return table_shape(tables[0], "")


def beside(path: tuple[str, ...], paths: list[tuple[str, ...]]) -> tuple[str, ...]:
    """Where the value at `path` lies: beside the value of another column that its path goes
    through, under their two names in one, such as `researchReportDateVoidReason`."""
    for other in paths:
        if len(other) < len(path) and path[: len(other)] == other:
            rest = "".join(name[:1].upper() + name[1:] for name in path[len(other) :])
            return (*other[:-1], other[-1] + rest)
    return path


def place(root: Group, path: tuple[str, ...], node: Leaf | Nested) -> None:
    """Put `node` at `path` in `root`, with a group for each object on the way."""
    group = root
    for depth, name in enumerate(path[:-1], 1):
        found = group.fields.setdefault(name, Group(path[:depth]))
        if isinstance(found, Group):
            group = found
            continue
        raise ValueError(f"{'/'.join(path)} goes through a value")
    if path[-1] in group.fields:
        raise ValueError(f"{'/'.join(path)} is there twice")
    group.fields[path[-1]] = node


def own_index(table: dict, by_name: dict[str, dict]) -> bool:
    """Whether a table has an index of its own after its parent's key: then it is a list."""
    (to_parent,) = table["foreignKeys"]
    parent = by_name[to_parent["references"]["table"]]
    return len(table["primaryKey"]) > len(parent["primaryKey"])


@cache
def object_lists(bro_registration_type: str) -> frozenset[str]:
    """The object paths at which the object schema has a list. The relational schema doesn't
    say it for a shared table, whose index counts its rows under all its parents."""
    schema = object_schema(bro_registration_type)
    definitions = schema.get("$defs", {})
    found: set[str] = set()

    def walk(node: dict, path: str) -> None:
        node = definitions[node["$ref"].rsplit("/", 1)[-1]] if "$ref" in node else node
        for member in node.get("anyOf", []):
            walk(member, path)
        kind = node.get("type")
        if kind == "array" or (isinstance(kind, list) and "array" in kind):
            found.add(path)
            walk(node["items"], path)
        for name, child in (node.get("properties") or {}).items():
            walk(child, f"{path}/{name}")

    walk(schema, "")
    return frozenset(found)

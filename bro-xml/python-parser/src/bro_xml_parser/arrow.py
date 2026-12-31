"""Files as Arrow tables: the tables of the relational schema, which any database or
dataframe library can read."""

from __future__ import annotations

import hashlib
import warnings
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import cast

import pyarrow as pa

from .bro_registration_type import find_bro_registration_type
from .files import (
    SOURCE_FILE,
    object_schema,
    relational_schema,
    types,
    with_parents,
)
from .names import TableName
from .object_hash import object_hash
from .parser import Parser, UnreadableFile, dispatch_document, read_xml
from .rows import left_out, project

ARROW = {
    "string": pa.string(),
    "bool": pa.bool_(),
    "int32": pa.int32(),
    "float64": pa.float64(),
    "binary": pa.binary(),
    "date32": pa.date32(),
    "list<string>": pa.list_(pa.string()),
    "timestamp[us, tz=UTC]": pa.timestamp("us", tz="UTC"),
}

File = str | Path | tuple[str, bytes]
"""The path of a file, or its name and content."""

Tables = TableName | Sequence[TableName]
"""The names of tables. A type checker knows them."""

OBJECT_HASH = "object_hash"
"""The column of the object hash, the start of the key of every table."""

HASH = pa.dictionary(pa.int32(), pa.string())
"""The type of `object_hash` in every table: each hash once, and a number in each row that has
it. Every table has it, because polars joins no key of this type with one that is text."""


def tables(
    files: File | Iterable[File], tables: Tables | None = None
) -> dict[str, pa.Table]:
    """The tables of BRO-XML files, by their name in the database: `source_file`, `cpt`,
    `cpt_dissipation_test` and so on. The files can be of different BRO registration types: you get
    every table of each BRO registration type that is among them. Each table comes after the ones it
    points to, so they can be loaded in this order.

    `source_file` has every file once, with its content. When two files have the same data,
    they have the same `object_hash`, and the other tables have that data once. A file that
    can't be read, or that misses a required value, is only in `source_file`, with the reason
    in `warnings`. One Python warning names the files that are left out, or as many as fit,
    with their reasons. For a file that is in the tables, `warnings` says what could not be
    read, and which values are in no table.

    `tables` are the tables you want, when you don't want all of them, such as
    `["cpt", "cpt_dissipation_test"]`. You also get the tables that they lie in, which
    their foreign keys point to, and always `source_file`. You get each of them, also when
    none of the files has rows for it. `tables_sql` with the same names creates these tables,
    and a table you add later is filled by loading the files again with it."""
    asked = wanted(tables)
    parsers: dict[str, Parser] = {}
    schemas: dict[str, dict] = {}
    source_files: dict[str, dict] = {}
    # the tables of each object, by its BRO registration type and object hash
    parts: dict[str, dict[str, dict[str, pa.Table]]] = {}
    # the files left out of the tables: the name of each, with the reason
    dropped: list[tuple[str, str]] = []
    for file_name, data in contents(files):
        file_hash = hashlib.sha256(data).hexdigest()
        if file_hash in source_files:
            continue
        bro_registration_type, hash_of_object, problems = None, None, []
        try:
            document = dispatch_document(read_xml(data))
            bro_registration_type = find_bro_registration_type(document)
            if bro_registration_type not in parsers:
                parsers[bro_registration_type] = Parser(
                    object_schema(bro_registration_type)
                )
                schemas[bro_registration_type] = chosen(
                    relational_schema(bro_registration_type), asked
                )
                parts[bro_registration_type] = {}
            parsed = parsers[bro_registration_type].parse_document(document)
        except UnreadableFile as error:
            problems = [str(error), *getattr(error, "warnings", [])]
            dropped.append((file_name, str(error)))
        else:
            hash_of_object = object_hash(parsed.object)
            schema = schemas[bro_registration_type]
            problems = parsed.warnings + left_out(schema, parsed.object)
            # the same object hash is the same data, which is in the tables already
            if hash_of_object not in parts[bro_registration_type]:
                rows = project(schema, parsed.object, hash_of_object)
                parts[bro_registration_type][hash_of_object] = arrow_tables(
                    schema, rows
                )
        source_files[file_hash] = {
            "file_hash": file_hash,
            "file_name": file_name,
            "content": data,
            "bro_registration_type": bro_registration_type,
            OBJECT_HASH: hash_of_object,
            "warnings": problems,
        }
    if dropped:
        warnings.warn(left_out_files(dropped), stacklevel=2)
    result = arrow_tables(
        relational_schema(SOURCE_FILE), {"source_file": list(source_files.values())}
    )
    of_objects: Iterable[dict[str, pa.Table]]
    for bro_registration_type in types():
        if bro_registration_type in schemas:
            schema, of_objects = (
                schemas[bro_registration_type],
                parts[bro_registration_type].values(),
            )
        elif asked is not None:
            # a table asked for is there, also without rows
            schema = chosen(relational_schema(bro_registration_type), asked)
            of_objects = []
        else:
            continue
        for name, empty in arrow_tables(schema, {}).items():
            filled = [of_object[name] for of_object in of_objects]
            result[name] = pa.concat_tables([empty, *filled])
    return {name: one_dictionary(table) for name, table in result.items()}


def one_dictionary(table: pa.Table) -> pa.Table:
    """`table` with the object hashes of all its objects in one dictionary: each object's
    table has one of its own."""
    i = table.schema.get_field_index(OBJECT_HASH)
    if i < 0:
        return table
    return table.set_column(i, table.field(i), table.column(i).combine_chunks())


SHOWN = 5
"""How many of the files left out a warning names."""


def left_out_files(dropped: list[tuple[str, str]]) -> str:
    """The warning for the files left out of the tables, with their reasons."""
    if len(dropped) == 1:
        ((name, reason),) = dropped
        return f"{name} is left out of the tables. {reason}"
    shown = [f"{name}: {reason}" for name, reason in dropped[:SHOWN]]
    more = len(dropped) - len(shown)
    return (
        f"{len(dropped)} files are left out of the tables, each with the reason in the "
        f"warnings of source_file. {'; '.join(shown)}"
        + (f"; and {more} more" if more else "")
    )


def wanted(tables: Tables | None) -> set[str] | None:
    """The tables asked for and the tables they lie in. A table that isn't there is
    refused."""
    if tables is None:
        return None
    names = [tables] if isinstance(tables, str) else list(tables)
    return {name for found in with_parents(names).values() for name in found}


def chosen(relational_schema: dict, tables: set[str] | None) -> dict:
    """The relational schema with only the tables in `tables`."""
    if tables is None:
        return relational_schema
    kept = [table for table in relational_schema["tables"] if table["name"] in tables]
    return {**relational_schema, "tables": kept}


def contents(files: File | Iterable[File]) -> Iterator[tuple[str, bytes]]:
    """The name and content of each file."""
    # a tuple of two paths is several files, a name with its content is one
    one = isinstance(files, str | Path) or (
        isinstance(files, tuple) and len(files) == 2 and isinstance(files[1], bytes)
    )
    for file in cast(Iterable[File], [files] if one else files):
        if isinstance(file, tuple):
            yield file
        else:
            yield Path(file).name, Path(file).read_bytes()


def arrow_schema(table: dict) -> pa.Schema:
    """The columns of a table, without those that the database fills in."""
    return pa.schema(
        [
            pa.field(c["name"], arrow_type(c), nullable=c.get("nullable", True))
            for c in table["columns"]
            if "default" not in c
        ]
    )


def arrow_type(column: dict) -> pa.DataType:
    """The Arrow type of a column: `HASH` for the object hash, and that of the relational
    schema for the others."""
    if column["name"] == OBJECT_HASH:
        return HASH
    return ARROW[column["type"]]


def arrow_tables(
    relational_schema: dict, rows: dict[str, list[dict]]
) -> dict[str, pa.Table]:
    """The rows of each table as Arrow. A table without rows is there too."""
    return {
        table["name"]: pa.Table.from_pylist(
            rows.get(table["name"], []), schema=arrow_schema(table)
        )
        for table in relational_schema["tables"]
    }

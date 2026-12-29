"""Files as Arrow tables: the tables of the relational schema, which any database or
dataframe library can read."""

from __future__ import annotations

import hashlib
import warnings
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import cast

import pyarrow as pa

from .bro_registration_type import find_bro_registration_type
from .files import SOURCE_FILE, object_schema, relational_schema, types
from .object_hash import object_hash
from .parser import Parser, UnreadableFile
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


def to_arrow(files: File | Iterable[File]) -> dict[str, pa.Table]:
    """The tables of BRO-XML files, by their name in the database: `source_file`, `cpt`,
    `cpt_dissipation_test` and so on. The files can be of different BRO registration types: you get
    every table of each BRO registration type that is among them. Each table comes after the ones it
    points to, so they can be loaded in this order.

    `source_file` has every file once. When two files have the same data, the other
    tables have it once. A file that can't be read, or that misses a required value, is only
    in `source_file`, with the reason in `warnings`. It also gives a Python warning. For a
    file that is in the tables, `warnings` says what could not be read, and which values are
    in no table."""
    parsers: dict[str, Parser] = {}
    schemas: dict[str, dict] = {}
    source_files: dict[str, dict] = {}
    # the tables of each object, by its BRO registration type and hash
    parts: dict[str, dict[str, dict[str, pa.Table]]] = {}
    for file_name, content in contents(files):
        file_hash = hashlib.sha256(content).hexdigest()
        if file_hash in source_files:
            continue
        bro_registration_type, hash_, problems = None, None, []
        try:
            bro_registration_type = find_bro_registration_type(content)
            if bro_registration_type not in parsers:
                parsers[bro_registration_type] = Parser(
                    object_schema(bro_registration_type)
                )
                schemas[bro_registration_type] = relational_schema(
                    bro_registration_type
                )
                parts[bro_registration_type] = {}
            parsed = parsers[bro_registration_type].parse(content)
        except UnreadableFile as error:
            problems = [str(error), *getattr(error, "warnings", [])]
            warnings.warn(
                f"{file_name} is left out of the tables. {error}", stacklevel=2
            )
        else:
            hash_ = object_hash(parsed.object)
            problems = parsed.warnings + left_out(
                schemas[bro_registration_type], parsed.object
            )
            if hash_ not in parts[bro_registration_type]:
                rows = project(schemas[bro_registration_type], parsed.object, hash_)
                parts[bro_registration_type][hash_] = arrow_tables(
                    schemas[bro_registration_type], rows
                )
        source_files[file_hash] = {
            "file_hash": file_hash,
            "file_name": file_name,
            "content": content,
            "bro_registration_type": bro_registration_type,
            "object_hash": hash_,
            "warnings": problems,
        }
    result = arrow_tables(
        relational_schema(SOURCE_FILE), {"source_file": list(source_files.values())}
    )
    for bro_registration_type in types():
        if bro_registration_type in schemas:
            for name, empty in arrow_tables(schemas[bro_registration_type], {}).items():
                filled = [
                    tables[name] for tables in parts[bro_registration_type].values()
                ]
                result[name] = pa.concat_tables([empty, *filled])
    return result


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
            pa.field(c["name"], ARROW[c["type"]], nullable=c.get("nullable", True))
            for c in table["columns"]
            if "default" not in c
        ]
    )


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

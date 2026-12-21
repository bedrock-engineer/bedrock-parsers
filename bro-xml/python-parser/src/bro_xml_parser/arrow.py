"""Files as Arrow tables: the tables of the relational schema, which any database or
dataframe library can read."""

from __future__ import annotations

import hashlib
import warnings
from collections.abc import Iterable, Iterator
from pathlib import Path

import pyarrow as pa

from .files import SOURCE_FILE, object_schema, relational_schema
from .object_hash import object_hash
from .parser import Parser, UnreadableFile
from .rows import project

ARROW = {
    "string": pa.string(),
    "bool": pa.bool_(),
    "int32": pa.int32(),
    "float64": pa.float64(),
    "binary": pa.binary(),
    "list<string>": pa.list_(pa.string()),
    "timestamp[us, tz=UTC]": pa.timestamp("us", tz="UTC"),
}

File = str | Path | tuple[str, bytes]
"""The path of a file, or its name and content."""


def to_arrow(bro_type: str, files: File | Iterable[File]) -> dict[str, pa.Table]:
    """The tables of BRO-XML files of one BRO type, such as `cpt`, by their name in the
    database: `source_file`, `cpt`, `cpt_dissipation_test` and so on. Each table
    comes after the ones it points to, so they can be loaded in this order.

    `source_file` has every file once. When two files have the same data, the other
    tables have it once. A file that can't be read, or that misses a required value, is only
    in `source_file`, with the reason in `warnings`. It also gives a Python warning."""
    schema = relational_schema(bro_type)
    parser = Parser(object_schema(bro_type))
    source_files: dict[str, dict] = {}
    parts: dict[str, dict[str, pa.Table]] = {}  # the tables of each object, by its hash
    for file_name, content in contents(files):
        file_hash = hashlib.sha256(content).hexdigest()
        if file_hash in source_files:
            continue
        hash_, problems = None, []
        try:
            parsed = parser.parse(content)
        except UnreadableFile as error:
            problems = [str(error), *getattr(error, "warnings", [])]
            warnings.warn(
                f"{file_name} is left out of the tables. {error}", stacklevel=2
            )
        else:
            hash_, problems = object_hash(parsed.object), parsed.warnings
            if hash_ not in parts:
                rows = project(schema, parsed.object, hash_)
                parts[hash_] = arrow_tables(schema, rows)
        source_files[file_hash] = {
            "file_hash": file_hash,
            "file_name": file_name,
            "content": content,
            "type": bro_type,
            "object_hash": hash_,
            "warnings": problems,
        }
    empty = arrow_tables(schema, {})
    return {
        **arrow_tables(
            relational_schema(SOURCE_FILE), {"source_file": list(source_files.values())}
        ),
        **{
            name: pa.concat_tables(
                [table, *(tables[name] for tables in parts.values())]
            )
            for name, table in empty.items()
        },
    }


def contents(files: File | Iterable[File]) -> Iterator[tuple[str, bytes]]:
    """The name and content of each file."""
    if isinstance(files, str | Path):
        files = [files]
    for file in files:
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

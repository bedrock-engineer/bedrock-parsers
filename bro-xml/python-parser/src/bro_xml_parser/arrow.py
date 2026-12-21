"""Files as Arrow tables: the tables of the relational schema, which any dataframe
library or database can read."""

from __future__ import annotations

import hashlib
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
    "timestamp[us, tz=UTC]": pa.timestamp("us", tz="UTC"),
}
"""The Arrow type of each type in a relational schema."""

File = str | Path | tuple[str, bytes]
"""The path of a file, or its name and content."""


def to_arrow(bro_type: str, files: File | Iterable[File]) -> dict[str, pa.Table]:
    """The tables of BRO-XML files of one BRO type, such as `cpt`, by their name:
    `source_file` and `source_file_warning`, then those of the BRO type. Each table
    comes after the ones it points to, so they can be loaded in this order.

    `source_file` has every file once. When two files have the same data, the other
    tables have it once. A file that can't be read is only in `source_file`, with the
    reason in `source_file_warning`."""
    schema = relational_schema(bro_type)
    parser = Parser(object_schema(bro_type))
    source_files: dict[str, dict] = {}
    warnings: list[dict] = []
    rows: dict[str, list[dict]] = {}
    objects: set[str] = set()  # the hashes of the objects in the rows
    for file_name, content in contents(files):
        file_hash = hashlib.sha256(content).hexdigest()
        if file_hash in source_files:
            continue
        hash_, found = None, []
        try:
            parsed = parser.parse(content)
        except UnreadableFile as error:
            found = [str(error)]
        else:
            hash_, found = object_hash(parsed.object), parsed.warnings
            if hash_ not in objects:
                objects.add(hash_)
                for table, table_rows in project(schema, parsed.object, hash_).items():
                    rows.setdefault(table, []).extend(table_rows)
        source_files[file_hash] = {
            "file_hash": file_hash,
            "type": bro_type,
            "object_hash": hash_,
            "file_name": file_name,
            "content": content,
        }
        warnings += [
            {"file_hash": file_hash, "warning_index": i, "warning": warning}
            for i, warning in enumerate(found, 1)
        ]
    files_rows = {
        "source_file": list(source_files.values()),
        "source_file_warning": warnings,
    }
    return {
        **arrow_tables(relational_schema(SOURCE_FILE), files_rows),
        **arrow_tables(schema, rows),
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

"""Files as Arrow tables: the tables of the relational schema, which any database or
dataframe library can read."""

from __future__ import annotations

import difflib
import hashlib
import warnings
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import cast

import pyarrow as pa

from .bro_registration_type import find_bro_registration_type
from .files import (
    SOURCE_FILE,
    object_schema,
    relational_schema,
    table_type,
    types,
    with_parents,
)
from .names import Columns, TableName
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

Tables = TableName | Sequence[TableName] | Columns
"""The names of tables, or tables by their name, each with the names of the columns you
want of it, or None for all of them. A type checker knows the names."""


@dataclass(frozen=True)
class Key:
    """The key of an object: the first column of the key of every table, and of
    `source_file`. `name` and `type` are those of its column. `of` gives the key of a
    parsed object.

    For a number for each object, count them yourself, such as with
    `itertools.count(1)`: the numbers then go on when you read the next files in
    another call."""

    name: str
    type: pa.DataType
    of: Callable[[dict], object]


OBJECT_HASH = Key("object_hash", pa.string(), object_hash)
"""The key of the relational schema: the object hash. The SQL of this package is for this key."""

UPDATED = ("latestCorrectionTime", "latestAdditionTime", "registrationCompletionTime")
"""The times of the registration history at which the data of a BRO entry can change."""


def to_arrow(
    files: File | Iterable[File],
    key: Key = OBJECT_HASH,
    file_content: bool = True,
    tables: Tables | None = None,
) -> dict[str, pa.Table]:
    """The tables of BRO-XML files, by their name in the database: `source_file`, `cpt`,
    `cpt_dissipation_test` and so on. The files can be of different BRO registration types: you get
    every table of each BRO registration type that is among them. Each table comes after the ones it
    points to, so they can be loaded in this order.

    `source_file` has every file once. When two files have the same data, the other
    tables have it once. A file that can't be read, or that misses a required value, is only
    in `source_file`, with the reason in `warnings`. One Python warning names the files that
    are left out, or as many as fit, with their reasons. For a
    file that is in the tables, `warnings` says what could not be read, and which values are
    in no table.

    `key` is the key of the objects, the object hash by default. Another key, such as a
    number for each object, is for when the tables don't go into a database with the SQL of
    this package, which is for the object hash. With another key, two objects can have
    the same key: the tables then have the newest, by the last of the times in
    `UPDATED` of their registration history, or the first when neither is newer. The other
    file is only in `source_file`, with the reason in `warnings`, and gives a Python
    warning.

    `file_content=False` leaves the files themselves out: `source_file` has no column
    `content`, and the files are not kept while they are read. That too is for when the
    tables don't go into a database with the SQL of this package, which needs it.

    `tables` are the tables you want, when you don't want all of them, such as
    `["cpt", "cpt_dissipation_test"]`. You also get the tables that they lie in, which
    their foreign keys point to, and always `source_file`. You get each of them, also when
    none of the files has rows for it. `tables_sql` with the same names creates these tables,
    and a table you add later is filled by loading the files again with it.

    For tables that don't go into a database, you can also choose columns, such as
    `{"cpt_result": ["depth", "cone_resistance"]}`: `cpt_result` with those two and the
    columns of its keys, and `cpt` with all its columns. Such tables don't go into a
    database with the SQL of this package either: most of its columns are `not null`, and
    one that can be null would never be filled, because loading a file again adds nothing
    to the rows that are there."""
    check(key)
    asked = wanted(tables, key)
    parsers: dict[str, Parser] = {}
    schemas: dict[str, dict] = {}
    source_files: dict[str, dict] = {}
    # the tables of each object, by its BRO registration type and key
    parts: dict[str, dict[object, dict[str, pa.Table]]] = {}
    # the file whose object is in the tables, and when that object was updated
    holders: dict[str, dict[object, tuple[str, datetime | None]]] = {}
    # the files left out of the tables: the name of each, with the reason
    dropped: list[tuple[str, str]] = []
    for file_name, data in contents(files):
        file_hash = hashlib.sha256(data).hexdigest()
        if file_hash in source_files:
            continue
        bro_registration_type, key_value, problems = None, None, []
        try:
            document = dispatch_document(read_xml(data))
            bro_registration_type = find_bro_registration_type(document)
            if bro_registration_type not in parsers:
                parsers[bro_registration_type] = Parser(
                    object_schema(bro_registration_type)
                )
                schemas[bro_registration_type] = chosen(
                    keyed(relational_schema(bro_registration_type), key), asked
                )
                parts[bro_registration_type], holders[bro_registration_type] = {}, {}
            parsed = parsers[bro_registration_type].parse_document(document)
        except UnreadableFile as error:
            problems = [str(error), *getattr(error, "warnings", [])]
            dropped.append((file_name, str(error)))
        else:
            key_value = key.of(parsed.object)
            problems = parsed.warnings + left_out(
                schemas[bro_registration_type], parsed.object
            )
            time = updated(parsed.object)
            held = holders[bro_registration_type].get(key_value)
            if held is None:
                take = True
            elif key == OBJECT_HASH:
                take = False  # the same object hash: the same data
            else:
                held_row = source_files[held[0]]
                take = newer(time, held[1])
                if take:
                    loser = held_row
                    reason = f"{file_name} has newer data for the same key"
                elif newer(held[1], time):
                    loser = None
                    reason = f"{held_row['file_name']} has newer data for the same key"
                else:
                    loser = None
                    reason = (
                        f"{held_row['file_name']} has the same key, "
                        "and its data is not older"
                    )
                dropped.append((loser["file_name"] if loser else file_name, reason))
                (loser["warnings"] if loser else problems).append(
                    f"Left out of the tables: {reason}"
                )
            if take:
                holders[bro_registration_type][key_value] = file_hash, time
                rows = project(schemas[bro_registration_type], parsed.object, key_value)
                parts[bro_registration_type][key_value] = arrow_tables(
                    schemas[bro_registration_type], rows
                )
        source_files[file_hash] = {
            "file_hash": file_hash,
            "file_name": file_name,
            **({"content": data} if file_content else {}),
            "bro_registration_type": bro_registration_type,
            key.name: key_value,
            "warnings": problems,
        }
    if dropped:
        warnings.warn(left_out_files(dropped), stacklevel=2)
    source_schema = keyed(relational_schema(SOURCE_FILE), key)
    if not file_content:
        source_schema = without_content(source_schema)
    result = arrow_tables(source_schema, {"source_file": list(source_files.values())})
    of_objects: Iterable[dict[str, pa.Table]]
    for bro_registration_type in types():
        if bro_registration_type in schemas:
            schema, of_objects = (
                schemas[bro_registration_type],
                parts[bro_registration_type].values(),
            )
        elif asked is not None:
            # a table asked for is there, also without rows
            schema = chosen(keyed(relational_schema(bro_registration_type), key), asked)
            of_objects = []
        else:
            continue
        for name, empty in arrow_tables(schema, {}).items():
            filled = [of_object[name] for of_object in of_objects]
            result[name] = pa.concat_tables([empty, *filled])
    return result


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


def wanted(tables: Tables | None, key: Key) -> dict[str, list[str] | None] | None:
    """The tables asked for and the tables they lie in, each with its columns or None for
    all of them. A table or column that isn't there is refused."""
    if tables is None:
        return None
    # a type checker knows the columns of each table, the code only their names
    by_name = cast(
        Mapping[str, Iterable[str] | None],
        tables
        if isinstance(tables, Mapping)
        else dict.fromkeys([tables] if isinstance(tables, str) else tables),
    )
    asked: dict[str, list[str] | None] = {
        name: None if columns is None else list(columns)
        for name, columns in by_name.items()
    }
    for name, columns in asked.items():
        bro_registration_type = table_type(name)
        # the columns with the key in place of the object hash, as `chosen` gets them
        (table,) = [
            t
            for t in keyed(relational_schema(bro_registration_type), key)["tables"]
            if t["name"] == name
        ]
        there = [c["name"] for c in table["columns"]]
        for column in columns or []:
            if column not in there:
                close = difflib.get_close_matches(column, there, n=3)
                hint = (
                    f"did you mean {' or '.join(close)}?"
                    if close
                    else f"it has {', '.join(there)}"
                )
                raise ValueError(f"{name} has no column {column}: {hint}")
    for names in with_parents(asked).values():
        for name in names:
            asked.setdefault(name, None)
    return asked


def chosen(relational_schema: dict, tables: dict[str, list[str] | None] | None) -> dict:
    """The relational schema with only the tables and columns in `tables`. A table always
    has the columns of its keys."""
    if tables is None:
        return relational_schema
    kept = []
    for table in relational_schema["tables"]:
        if table["name"] not in tables:
            continue
        columns = tables[table["name"]]
        if columns is not None:
            keys = set(table["primaryKey"])
            keys.update(c for fk in table.get("foreignKeys", []) for c in fk["columns"])
            wanted = keys | set(columns)
            table = {
                **table,
                "columns": [c for c in table["columns"] if c["name"] in wanted],
            }
        kept.append(table)
    return {**relational_schema, "tables": kept}


def check(key: Key) -> None:
    """Refuse a key whose name is already that of a column."""
    if key == OBJECT_HASH:
        return
    if key.name == OBJECT_HASH.name:
        raise ValueError(
            f"{key.name} is the name of the object hash: give the key another name"
        )
    for name in [SOURCE_FILE, *types()]:
        for table in relational_schema(name)["tables"]:
            if any(column["name"] == key.name for column in table["columns"]):
                raise ValueError(
                    f"{key.name} is already a column, of {table['name']}: "
                    "give the key another name"
                )


def keyed(relational_schema: dict, key: Key) -> dict:
    """The relational schema with `key` in place of the object hash."""
    if key == OBJECT_HASH:
        return relational_schema

    def renamed(columns: list[str]) -> list[str]:
        return [key.name if c == OBJECT_HASH.name else c for c in columns]

    def column(column: dict) -> dict:
        if column["name"] != OBJECT_HASH.name:
            return column
        nullable = column.get("nullable", True)
        return {"name": key.name, "type": key.type, "nullable": nullable}

    tables = []
    for table in relational_schema["tables"]:
        table = {
            **table,
            "columns": [column(c) for c in table["columns"]],
            "primaryKey": renamed(table["primaryKey"]),
        }
        if "foreignKeys" in table:
            table["foreignKeys"] = [
                {
                    **foreign_key,
                    "columns": renamed(foreign_key["columns"]),
                    "references": {
                        **foreign_key["references"],
                        "columns": renamed(foreign_key["references"]["columns"]),
                    },
                }
                for foreign_key in table["foreignKeys"]
            ]
        tables.append(table)
    return {**relational_schema, "tables": tables}


def without_content(source_schema: dict) -> dict:
    """The relational schema of `source_file` without the column `content`."""
    tables = [
        {**t, "columns": [c for c in t["columns"] if c["name"] != "content"]}
        for t in source_schema["tables"]
    ]
    return {**source_schema, "tables": tables}


def updated(parsed: dict) -> datetime | None:
    """When the data of a BRO entry last changed, as far as its registration history says:
    the last of the times in `UPDATED` that it has."""
    history = parsed.get("registrationHistory") or {}
    times = [datetime.fromisoformat(history[n]) for n in UPDATED if history.get(n)]
    return max(times, default=None)


def newer(time: datetime | None, than: datetime | None) -> bool:
    """Whether `time` is later than `than`. A time is later than none."""
    return time is not None and (than is None or time > than)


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
            pa.field(
                c["name"],
                c["type"] if isinstance(c["type"], pa.DataType) else ARROW[c["type"]],
                nullable=c.get("nullable", True),
            )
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

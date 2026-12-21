"""Load BRO-XML files into a database, the same for every database: what differs
between them is a `Database`.

Per batch of files, in one transaction:

1. each file is hashed; one whose hash is already in `source_file` is skipped;
2. the others are parsed and stored in `source_file`, with the hash of their object,
   and the parser's warnings in `source_file_warning`. A file the parser refuses is
   stored without an object: a BRO entry taken out of registration (`BRO_DO`) holds
   no data;
3. each object whose hash is not in the tables yet is projected and appended to
   each table. Files with the same data give the same object, so it is read once.
   Another version of a BRO entry is another object, beside it.

The tables are created on first use. When the relational schema differs from the one
the tables were built with, they are dropped, created anew and refilled from the
files already stored: no file needs to be fetched again.

A database can keep no files (`source_file` left out): it then knows a file again
only by its object, and a new relational schema leaves its tables empty.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from bro_xml_parser import (
    NotTheRegistrationObject,
    Parser,
    object_hash,
    object_schema,
    project,
)
from bro_xml_schemagen.relational_schemas import read
from bro_xml_schemagen.relational_schemas.model import OBJECT_HASH, RelationalSchema

BATCH = 200


class Database(Protocol):
    keeps_files: bool

    def prepare(self, relational_schema: RelationalSchema) -> bool:
        """Create what is not there yet; True when the tables are new, to be filled
        from the stored files."""

    def stored(self, type_: str) -> list[bytes]:
        """The stored files of a type that the parser made an object of."""

    def known_files(self, hashes: list[str]) -> set[str]:
        """Which of the file hashes `source_file` has."""

    def known_objects(self, hashes: list[str]) -> set[str]:
        """Which of the object hashes the tables have."""

    def write(
        self,
        files: list[dict],
        warnings: list[dict],
        rows: dict[str, list[dict]],
    ) -> None:
        """Append rows to `source_file`, `source_file_warning` and the tables, and
        commit."""


@dataclass
class Report:
    loaded: int = 0
    unchanged: int = 0
    deregistered: int = 0
    rows: dict[str, int] = field(default_factory=dict)
    failed: list[str] = field(default_factory=list)


def files(paths: Iterable[str | Path]) -> Iterator[tuple[str, bytes]]:
    for given in map(Path, paths):
        if given.is_dir():
            for path in sorted(given.rglob("*.xml")):
                yield str(path), path.read_bytes()
        else:
            yield str(given), given.read_bytes()


def projected(
    relational_schema: RelationalSchema, objects: dict[str, dict]
) -> dict[str, list[dict]]:
    """The rows of every table for objects by their hash."""
    rows: dict[str, list[dict]] = {t.name: [] for t in relational_schema.tables}
    as_json = relational_schema.to_json()
    for hash_, parsed in objects.items():
        for table, table_rows in project(as_json, parsed, hash_).items():
            rows[table].extend(table_rows)
    return rows


def rebuild(database: Database, relational_schema: RelationalSchema, parser: Parser):
    """Refill the tables from the files of this type stored in `source_file`."""
    objects = {}
    for content in database.stored(relational_schema.name):
        parsed = parser.parse(content).object
        objects.setdefault(object_hash(parsed), parsed)
    database.write([], [], projected(relational_schema, objects))


def load(
    name: str,
    database: Database,
    sources: Iterable[tuple[str, bytes]],
    batch: int = BATCH,
) -> Report:
    relational_schema = read(name)
    parser = Parser(object_schema(name))
    report = Report()
    if database.prepare(relational_schema) and database.keeps_files:
        rebuild(database, relational_schema, parser)
    pending: list[tuple[str, bytes]] = []

    def flush() -> None:
        hashes = [hashlib.sha256(xml).hexdigest() for _, xml in pending]
        stored = database.known_files(hashes) if database.keeps_files else set()
        source_files: list[dict] = []
        warnings: list[dict] = []
        objects: dict[str, dict] = {}
        made: list[str] = []
        for (file_name, xml), file_hash in zip(pending, hashes, strict=True):
            if file_hash in stored:
                report.unchanged += 1
                continue
            stored.add(file_hash)
            hash_, found = None, []
            try:
                parsed = parser.parse(xml)
                hash_, found = object_hash(parsed.object), parsed.warnings
                objects.setdefault(hash_, parsed.object)
                made.append(hash_)
            except NotTheRegistrationObject as error:
                if error.found == "BRO_DO":
                    report.deregistered += 1
                else:
                    report.failed.append(f"{file_name}: {error}")
            except Exception as error:  # noqa: BLE001 - reported per file
                report.failed.append(f"{file_name}: {error}")
            source_files.append(
                {
                    "file_hash": file_hash,
                    "type": relational_schema.name,
                    OBJECT_HASH: hash_,
                    "file_name": Path(file_name).name,
                    "content": xml,
                }
            )
            warnings += [
                {"file_hash": file_hash, "warning_index": i, "warning": warning}
                for i, warning in enumerate(found, 1)
            ]
        known = database.known_objects(list(objects))
        for hash_ in known:
            objects.pop(hash_)
        if database.keeps_files:
            report.loaded += len(made)
        else:
            # without source_file, a file is known again only by its object
            again = sum(hash_ in known for hash_ in made)
            report.loaded += len(made) - again
            report.unchanged += again
            source_files, warnings = [], []
        rows = projected(relational_schema, objects)
        database.write(source_files, warnings, rows)
        for table, table_rows in rows.items():
            report.rows[table] = report.rows.get(table, 0) + len(table_rows)
        pending.clear()

    for source, xml in sources:
        pending.append((source, xml))
        if len(pending) >= batch:
            flush()
    flush()
    return report

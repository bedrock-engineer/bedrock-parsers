"""Load BRO-XML files into Postgres, through Arrow and ADBC.

    bro-tables load <type> <postgres URI> <file or directory>…

Per batch of files, in one transaction:

1. each file is hashed; one whose hash is already in `source_file` is skipped;
2. the others are parsed and stored in `source_file`, with the hash of their object
   and the parser's warnings. A file the parser refuses is stored without an
   object: a BRO entry taken out of registration (`BRO_DO`) holds no data;
3. each object whose hash is not in the tables yet is projected and appended to
   each table with binary COPY. Files with the same data give the same object, so
   it is read once. Another version of a BRO entry is another object, beside it.

The schema is created on first use. When the relational schema differs from the one the
tables were built with, the tables are dropped, created anew and refilled from the
files already stored: no file needs to be fetched again.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import adbc_driver_postgresql.dbapi as adbc
import pyarrow as pa
from bro_xml_parser import NotTheRegistrationObject, Parser
from bro_xml_schemagen.relational import read
from bro_xml_schemagen.relational.model import OBJECT_HASH, RelationalSchema

from ..object_hash import object_hash
from ..paths import object_schema
from ..project import arrow, project
from .ddl import (
    SOURCE_FILE,
    drop_tables_ddl,
    relational_schema_hash,
    schema_ddl,
    source_file_ddl,
    tables_ddl,
)

BATCH = 200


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


def execute(connection, sql: str) -> None:
    with connection.cursor() as cursor:
        for statement in [s for s in sql.split(";\n") if s.strip()]:
            cursor.execute(statement)


def prepare(connection, relational_schema: RelationalSchema, parser: Parser) -> None:
    """Create the schema, or rebuild its tables when the relational schema changed."""
    postgres_schema = relational_schema.type
    execute(connection, source_file_ddl() + schema_ddl(postgres_schema))
    with connection.cursor() as cursor:
        cursor.execute(f"select sha256 from {postgres_schema}.relational_schema")
        current = cursor.fetchone()
    if current and current[0] == relational_schema_hash(relational_schema):
        return
    with connection.cursor() as cursor:
        cursor.execute(
            "select table_name from information_schema.tables where table_schema = $1 "
            "and table_type = 'BASE TABLE' and table_name <> 'relational_schema'",
            parameters=(postgres_schema,),
        )
        existing = [row[0] for row in cursor.fetchall()]
    execute(connection, drop_tables_ddl(existing, postgres_schema))
    execute(
        connection,
        f"delete from {postgres_schema}.relational_schema;\n"
        + tables_ddl(relational_schema),
    )
    rebuild(connection, relational_schema, parser)


def rebuild(connection, relational_schema: RelationalSchema, parser: Parser) -> None:
    """Refill the tables from the files of this type stored in `source_file`."""
    with connection.cursor() as cursor:
        cursor.execute(
            f"select content from {SOURCE_FILE} where type = $1 and object_hash is not null",
            parameters=(relational_schema.type,),
        )
        stored = cursor.fetchall()
    objects = {}
    for (content,) in stored:
        parsed = parser.parse(content).object
        objects.setdefault(object_hash(parsed), parsed)
    rows = projected(relational_schema, objects)
    append(connection, relational_schema, arrow(relational_schema, rows))


def projected(
    relational_schema: RelationalSchema, objects: dict[str, dict]
) -> dict[str, list[dict]]:
    """The rows of every table for objects by their hash."""
    rows: dict[str, list[dict]] = {}
    for hash_, parsed in objects.items():
        for table, table_rows in project(relational_schema, parsed, hash_).items():
            rows.setdefault(table, []).extend(table_rows)
    return rows


def append(
    connection, relational_schema: RelationalSchema, tables: dict[str, pa.Table]
) -> dict[str, int]:
    counts = {}
    with connection.cursor() as cursor:
        for table in relational_schema.tables:
            data = tables[table.name]
            if data.num_rows:
                cursor.adbc_ingest(
                    table.name,
                    data,
                    mode="append",
                    db_schema_name=relational_schema.type,
                )
            counts[table.name] = data.num_rows
    return counts


def load(
    name: str,
    uri: str,
    sources: Iterable[tuple[str, bytes]],
    batch: int = BATCH,
) -> Report:
    relational_schema = read(name)
    parser = Parser(object_schema(name))
    report = Report()
    root = f"{relational_schema.type}.{relational_schema.tables[0].name}"
    with adbc.connect(uri) as connection:
        prepare(connection, relational_schema, parser)
        connection.commit()
        pending: list[tuple[str, bytes]] = []

        def flush() -> None:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"select file_hash from {SOURCE_FILE} where file_hash = any($1)",
                    parameters=(
                        [hashlib.sha256(xml).hexdigest() for _, xml in pending],
                    ),
                )
                stored = {row[0] for row in cursor.fetchall()}
            source_files: list[dict] = []
            objects: dict[str, dict] = {}
            for file_name, xml in pending:
                file_hash = hashlib.sha256(xml).hexdigest()
                if file_hash in stored:
                    report.unchanged += 1
                    continue
                stored.add(file_hash)
                hash_, warnings = None, []
                try:
                    parsed = parser.parse(xml)
                    hash_, warnings = object_hash(parsed.object), parsed.warnings
                    objects.setdefault(hash_, parsed.object)
                    report.loaded += 1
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
                        "type": relational_schema.type,
                        OBJECT_HASH: hash_,
                        "file_name": Path(file_name).name,
                        "content": xml,
                        "warnings": warnings,
                    }
                )
            if objects:
                with connection.cursor() as cursor:
                    cursor.execute(
                        f"select {OBJECT_HASH} from {root} where {OBJECT_HASH} = any($1)",
                        parameters=(list(objects),),
                    )
                    for (known,) in cursor.fetchall():
                        objects.pop(known)
            if source_files:
                with connection.cursor() as cursor:
                    schema, table = SOURCE_FILE.split(".")
                    cursor.adbc_ingest(
                        table,
                        pa.Table.from_pylist(source_files, schema=SOURCE_FILE_ARROW),
                        mode="append",
                        db_schema_name=schema,
                    )
            rows = projected(relational_schema, objects)
            for table, count in append(
                connection, relational_schema, arrow(relational_schema, rows)
            ).items():
                report.rows[table] = report.rows.get(table, 0) + count
            connection.commit()
            pending.clear()

        for source, xml in sources:
            pending.append((source, xml))
            if len(pending) >= batch:
                flush()
        flush()
    return report


SOURCE_FILE_ARROW = pa.schema(
    [
        pa.field("file_hash", pa.string(), nullable=False),
        pa.field("type", pa.string(), nullable=False),
        pa.field(OBJECT_HASH, pa.string()),
        pa.field("file_name", pa.string(), nullable=False),
        pa.field("content", pa.binary(), nullable=False),
        pa.field("warnings", pa.list_(pa.string()), nullable=False),
    ]
)


def main(argv: list[str]) -> None:
    name, uri, *paths = argv
    report = load(name, uri, files(paths))
    print(json.dumps(report.__dict__, indent=2))

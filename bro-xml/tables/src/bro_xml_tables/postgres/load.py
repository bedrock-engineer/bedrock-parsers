"""Load BRO XML documents into Postgres, through Arrow and ADBC.

    bro-tables load <type> <postgres URI> <file or directory>…

Per batch of documents, in one transaction:

1. each document is hashed; one whose SHA-256 is already in `document` is skipped;
2. the others replace what was loaded for their BRO-ID (deleting the `document`
   row cascades to every table read from it) and are stored in `document`,
   compressed;
3. a deregistered object (`BRO_DO`) stays a `document` row without data;
4. the rest is parsed, projected and appended to each table with binary COPY.

The schema is created on first use. When the relational schema differs from the one the
tables were built with, the tables are dropped, created anew and refilled from the
documents already stored: no document needs to be fetched again.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import adbc_driver_postgresql.dbapi as adbc
import pyarrow as pa
import zstandard
from bro_xml_parser import NotTheRegistrationObject, Parser
from lxml import etree

from ..paths import object_schema
from ..project import arrow, project
from ..relational_schema import RelationalSchema, build
from .ddl import document_ddl, drop_tables_ddl, relational_schema_hash, tables_ddl

BATCH = 200
BROCOM = "http://www.broservices.nl/xsd/brocommon/3.0"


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
    postgres_schema = relational_schema.postgres_schema
    execute(connection, document_ddl(postgres_schema))
    with connection.cursor() as cursor:
        cursor.execute(f"select sha256 from {postgres_schema}.relational_schema")
        current = cursor.fetchone()
    if current and current[0] == relational_schema_hash(relational_schema):
        return
    with connection.cursor() as cursor:
        cursor.execute(
            "select table_name from information_schema.tables where table_schema = $1 "
            "and table_type = 'BASE TABLE' and table_name not in ('document', 'relational_schema')",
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
    """Refill the tables from the documents stored in `document`."""
    postgres_schema = relational_schema.postgres_schema
    decompressor = zstandard.ZstdDecompressor()
    with connection.cursor() as cursor:
        cursor.execute(
            f"select bro_id, xml from {postgres_schema}.document where not deregistered"
        )
        stored = cursor.fetchall()
    rows: dict[str, list[dict]] = {}
    for bro_id, xml in stored:
        for name, table_rows in project(
            relational_schema, parser.parse(decompressor.decompress(xml)), bro_id
        ).items():
            rows.setdefault(name, []).extend(table_rows)
    append(connection, relational_schema, arrow(relational_schema, rows))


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
                    db_schema_name=relational_schema.postgres_schema,
                )
            counts[table.name] = data.num_rows
    return counts


def deregistration(xml: bytes) -> tuple[str, str | None]:
    """The BRO-ID and deregistration time of a `BRO_DO` document."""
    root = etree.fromstring(xml)
    names = {"b": BROCOM}
    bro_id = root.xpath("string(//b:BRO_DO/b:broId)", namespaces=names)
    time = root.xpath("string(//b:BRO_DO/b:deregistrationTime)", namespaces=names)
    return bro_id, time or None


def load(
    name: str,
    uri: str,
    sources: Iterable[tuple[str, bytes]],
    batch: int = BATCH,
) -> Report:
    relational_schema = build(name)
    parser = Parser(object_schema(name))
    expected = object_schema(name)["bro:source"]["registrationObject"]
    report = Report()
    compressor = zstandard.ZstdCompressor(level=9)
    postgres_schema = relational_schema.postgres_schema
    with adbc.connect(uri) as connection:
        prepare(connection, relational_schema, parser)
        connection.commit()
        pending: list[tuple[str, bytes]] = []

        def flush() -> None:
            documents: list[dict] = []
            rows: dict[str, list[dict]] = {}
            with connection.cursor() as cursor:
                cursor.execute(f"select bro_id, sha256 from {postgres_schema}.document")
                known = dict(cursor.fetchall())
            for source, xml in pending:
                sha256 = hashlib.sha256(xml).hexdigest()
                root = etree.fromstring(xml)
                namespace = etree.QName(
                    root.xpath("//*[local-name()='dispatchDocument']/*[1]")[0]
                ).namespace
                try:
                    parsed = parser.parse(xml)
                    parsed.pop("warnings")
                    bro_id, deregistered, when, element = (
                        parsed["broId"],
                        False,
                        None,
                        expected,
                    )
                except NotTheRegistrationObject as error:
                    if error.found != "BRO_DO":
                        report.failed.append(f"{source}: {error}")
                        continue
                    (bro_id, when), deregistered, element = (
                        deregistration(xml),
                        True,
                        "BRO_DO",
                    )
                except Exception as error:  # noqa: BLE001 - reported per document
                    report.failed.append(f"{source}: {error}")
                    continue
                if known.get(bro_id) == sha256:
                    report.unchanged += 1
                    continue
                known[bro_id] = sha256
                documents.append(
                    {
                        "bro_id": bro_id,
                        "registration_object": element,
                        "deregistered": deregistered,
                        "deregistration_time": when,
                        "namespace": namespace or "",
                        "xml": compressor.compress(xml),
                        "sha256": sha256,
                        "size": len(xml),
                        "source": source,
                    }
                )
                if deregistered:
                    report.deregistered += 1
                    continue
                report.loaded += 1
                for table, table_rows in project(
                    relational_schema, parsed, bro_id
                ).items():
                    rows.setdefault(table, []).extend(table_rows)
            if documents:
                ids = pa.array([d["bro_id"] for d in documents])
                with connection.cursor() as cursor:
                    cursor.execute(
                        f"delete from {postgres_schema}.document where bro_id = any($1)",
                        parameters=(ids.to_pylist(),),
                    )
                    cursor.adbc_ingest(
                        "document",
                        pa.Table.from_pylist(documents, schema=DOCUMENT),
                        mode="append",
                        db_schema_name=postgres_schema,
                    )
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


DOCUMENT = pa.schema(
    [
        pa.field("bro_id", pa.string(), nullable=False),
        pa.field("registration_object", pa.string(), nullable=False),
        pa.field("deregistered", pa.bool_(), nullable=False),
        pa.field("deregistration_time", pa.string()),
        pa.field("namespace", pa.string(), nullable=False),
        pa.field("xml", pa.binary(), nullable=False),
        pa.field("sha256", pa.string(), nullable=False),
        pa.field("size", pa.int32(), nullable=False),
        pa.field("source", pa.string()),
    ]
)


def main(argv: list[str]) -> None:
    name, uri, *paths = argv
    report = load(name, uri, files(paths))
    print(json.dumps(report.__dict__, indent=2))

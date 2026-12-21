"""Load BRO-XML files into Postgres (`load.load`), through Arrow and ADBC: each batch
is appended to each table with binary COPY.

    bro-databases load <type> <postgres URI> <file or directory>…

A new relational schema drops the type's Postgres schema whole; `load` then fills
it anew from the files stored in `source_file`.
"""

from __future__ import annotations

import adbc_driver_postgresql.dbapi as adbc
import bro_xml_parser
from bro_xml_parser import arrow_tables
from bro_xml_schemagen.relational_schemas.model import OBJECT_HASH, RelationalSchema

from .. import load as loading
from ..tables import relational_schema_hash
from .ddl import (
    SOURCE_FILE,
    SOURCE_FILE_TABLE,
    SOURCE_FILE_WARNING_TABLE,
    bookkeeping,
    dropped,
    tables,
)


class Postgres:
    def __init__(self, connection, keeps_files: bool = True):
        self.connection = connection
        self.keeps_files = keeps_files
        self.relational_schema: RelationalSchema | None = None

    def execute(self, statements: list[str]) -> None:
        with self.connection.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)

    def column(self, sql: str, *parameters) -> list:
        with self.connection.cursor() as cursor:
            cursor.execute(sql, parameters=parameters or None)
            return [row[0] for row in cursor.fetchall()]

    def prepare(self, relational_schema: RelationalSchema) -> bool:
        self.relational_schema = relational_schema
        postgres_schema = relational_schema.name
        self.execute(bookkeeping(postgres_schema, self.keeps_files))
        current = self.column(f"select sha256 from {postgres_schema}.relational_schema")
        if current == [relational_schema_hash(relational_schema)]:
            self.connection.commit()
            return False
        self.execute(
            dropped(postgres_schema)
            + bookkeeping(postgres_schema, self.keeps_files)
            + tables(relational_schema)
        )
        self.connection.commit()
        return True

    def stored(self, type_: str) -> list[bytes]:
        return self.column(
            f"select content from {SOURCE_FILE} where type = $1 and {OBJECT_HASH} is not null",
            type_,
        )

    def known_files(self, hashes: list[str]) -> set[str]:
        return set(
            self.column(
                f"select file_hash from {SOURCE_FILE} where file_hash = any($1)", hashes
            )
        )

    def known_objects(self, hashes: list[str]) -> set[str]:
        if not hashes:
            return set()
        relational_schema = self.relational_schema
        root = f"{relational_schema.name}.{relational_schema.tables[0].name}"
        return set(
            self.column(
                f"select {OBJECT_HASH} from {root} where {OBJECT_HASH} = any($1)",
                hashes,
            )
        )

    def write(self, files, warnings, rows) -> None:
        relational_schema = self.relational_schema
        source_files = arrow_tables(
            bro_xml_parser.relational_schema("source-file"),
            {"source_file": files, "source_file_warning": warnings},
        )
        with self.connection.cursor() as cursor:
            for table in (SOURCE_FILE_TABLE, SOURCE_FILE_WARNING_TABLE):
                data = source_files[table.name]
                if data.num_rows:
                    cursor.adbc_ingest(
                        table.name, data, mode="append", db_schema_name=table.schema
                    )
            type_tables = arrow_tables(relational_schema.to_json(), rows)
            for name, data in type_tables.items():
                if data.num_rows:
                    cursor.adbc_ingest(
                        name,
                        data,
                        mode="append",
                        db_schema_name=relational_schema.name,
                    )
        self.connection.commit()


def load(name: str, uri: str, sources, keeps_files: bool = True) -> loading.Report:
    with adbc.connect(uri) as connection:
        return loading.load(name, Postgres(connection, keeps_files), sources)

"""Load BRO-XML files into a SQLite file (`load.load`), through SQLAlchemy. A file
holds one type; named `.gpkg`, it is a GeoPackage (`geopackage.py`).

    bro-databases load <type> <file.sqlite or file.gpkg> <file or directory>…

A new relational schema drops the type's tables (and layers); `load` then fills
them anew from the files stored in `source_file`.
"""

from __future__ import annotations

from pathlib import Path

from bro_xml_parser import object_schema
from bro_xml_schemagen.relational_schemas.model import OBJECT_HASH, RelationalSchema
from sqlalchemy import (
    Column,
    Connection,
    MetaData,
    create_engine,
    event,
    insert,
    select,
)

from .. import load as loading
from ..tables import metadata, relational_schema_hash, relational_schema_row
from . import geopackage
from .ddl import bookkeeping


def tables(relational_schema: RelationalSchema, geometries: bool) -> MetaData:
    """The tables, each point also a GeoPackage geometry when `geometries`."""
    meta = metadata(relational_schema)
    if geometries:
        for table in relational_schema.tables:
            for point in table.points:
                meta.tables[table.name].append_column(
                    Column(point.name, geopackage.Geometry())
                )
    return meta


class Sqlite:
    def __init__(
        self, connection: Connection, geopackage: bool, keeps_files: bool = True
    ):
        self.connection = connection
        self.geopackage = geopackage
        self.keeps_files = keeps_files
        files = bookkeeping(keeps_files)
        self.source_file, self.warning = files[:2] if keeps_files else (None, None)
        self.relational_schema_table = files[-1]
        self.relational_schema: RelationalSchema | None = None
        self.meta: MetaData | None = None
        self.crs: dict[str, dict] = {}

    def prepare(self, relational_schema: RelationalSchema) -> bool:
        self.relational_schema = relational_schema
        self.meta = tables(relational_schema, self.geopackage)
        self.crs = object_schema(relational_schema.name).get("bedrock:crs", {})
        connection = self.connection
        if self.geopackage:
            geopackage.initialize(connection, self.crs)
        for table in bookkeeping(self.keeps_files):
            table.create(connection, checkfirst=True)
        current = connection.execute(
            select(
                self.relational_schema_table.c.type,
                self.relational_schema_table.c.sha256,
            )
        ).all()
        others = {t for t, _ in current} - {relational_schema.name}
        if others:
            raise ValueError(
                f"The file holds the tables of {', '.join(sorted(others))}, "
                f"not {relational_schema.name}: a file holds one type"
            )
        if [s for _, s in current] == [relational_schema_hash(relational_schema)]:
            connection.commit()
            return False
        self.drop_tables()
        self.meta.create_all(connection)
        connection.execute(
            insert(self.relational_schema_table).values(
                relational_schema_row(relational_schema)
            )
        )
        connection.commit()
        return True

    def drop_tables(self) -> None:
        """The tables of the relational schema the file had, children first."""
        connection = self.connection
        if self.geopackage:
            geopackage.drop_layers(connection)
        keep = {t.name for t in bookkeeping()} | {t.name for t in geopackage.TABLES}
        found = connection.exec_driver_sql(
            "select name from sqlite_master where type = 'table' "
            "and name not like 'sqlite_%' order by rowid desc"
        ).scalars()
        for name in [n for n in found if n not in keep]:
            connection.exec_driver_sql(f'drop table "{name}"')
        connection.execute(self.relational_schema_table.delete())

    def stored(self, type_: str) -> list[bytes]:
        file = self.source_file
        return list(
            self.connection.execute(
                select(file.c.content).where(
                    file.c.type == type_, file.c[OBJECT_HASH].is_not(None)
                )
            ).scalars()
        )

    def known_files(self, hashes: list[str]) -> set[str]:
        file = self.source_file
        return set(
            self.connection.execute(
                select(file.c.file_hash).where(file.c.file_hash.in_(hashes))
            ).scalars()
        )

    def known_objects(self, hashes: list[str]) -> set[str]:
        root = self.meta.tables[self.relational_schema.tables[0].name]
        return set(
            self.connection.execute(
                select(root.c[OBJECT_HASH]).where(root.c[OBJECT_HASH].in_(hashes))
            ).scalars()
        )

    def write(self, files, warnings, rows) -> None:
        connection = self.connection
        if files:
            connection.execute(insert(self.source_file), files)
        if warnings:
            connection.execute(insert(self.warning), warnings)
        for table in self.relational_schema.tables:
            table_rows = rows.get(table.name, [])
            if not table_rows:
                continue
            if self.geopackage:
                table_rows = [
                    row
                    | {
                        p.name: geopackage.geometry(row[p.x], row[p.y], row[p.epsg])
                        for p in table.points
                    }
                    for row in table_rows
                ]
            connection.execute(insert(self.meta.tables[table.name]), table_rows)
        if self.geopackage:
            geopackage.add_layers(
                connection, self.relational_schema, self.meta, self.crs
            )
        connection.commit()


def engine(path: str | Path):
    engine = create_engine(f"sqlite:///{path}")

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("pragma foreign_keys = on")

    return engine


def load(
    name: str, path: str | Path, sources, keeps_files: bool = True
) -> loading.Report:
    database = engine(path)
    try:
        with database.connect() as connection:
            sqlite = Sqlite(connection, Path(path).suffix == ".gpkg", keeps_files)
            return loading.load(name, sqlite, sources)
    finally:
        database.dispose()

"""bro-databases ddl [types…]
    write the DDL of each type's relational schema (default: every type with one)
    to bro-xml/databases/output/postgres/ and bro-xml/databases/output/sqlite/

bro-databases load [--without-files] <type> <database> <file or directory>…
    load BRO-XML files into a database: a Postgres URI (postgresql://…), or a
    SQLite file, which is a GeoPackage when it is named .gpkg. --without-files
    keeps no source_file: the tables cannot be rebuilt from it then.

The relational schemas themselves are schemagen's:
`uv run python -m bro_xml_schemagen.relational_schemas`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from bro_xml_schemagen.relational_schemas import read, types

from .load import files
from .paths import POSTGRES_DDL, SQLITE_DDL
from .postgres import ddl as postgres_ddl
from .postgres import load as postgres_load
from .sqlite import ddl as sqlite_ddl
from .sqlite import load as sqlite_load

DDL = {POSTGRES_DDL: postgres_ddl.ddl, SQLITE_DDL: sqlite_ddl.ddl}


def write_ddl(name: str) -> None:
    relational_schema = read(name)
    for folder, ddl in DDL.items():
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{name}.sql"
        path.write_text(ddl(relational_schema), encoding="utf-8")
        print(f"{name}: {path}")


def load(argv: list[str]) -> None:
    keeps_files = "--without-files" not in argv
    name, database, *paths = [a for a in argv if a != "--without-files"]
    if database.startswith(("postgresql://", "postgres://")):
        report = postgres_load.load(name, database, files(paths), keeps_files)
    else:
        report = sqlite_load.load(name, Path(database), files(paths), keeps_files)
    print(json.dumps(report.__dict__, indent=2))


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "load":
        load(argv[1:])
        return
    if not argv or argv[0] != "ddl":
        sys.exit(__doc__)
    for name in argv[1:] or types():
        write_ddl(name)


if __name__ == "__main__":
    main()

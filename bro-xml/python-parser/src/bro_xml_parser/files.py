"""The schemas and the SQL that come with this package: a copy of what schemagen
generates (`just schemas` makes it)."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

SCHEMAS = Path(__file__).parent / "schemas"
SQL = SCHEMAS / "sql"
SOURCE_FILE = "source-file"
"""The relational schema of the table `source_file`."""


def types() -> list[str]:
    """The BRO types that this package can read, such as `cpt`."""
    suffix = "-object.schema.json"
    return sorted(
        path.name.removesuffix(suffix)
        for path in (SCHEMAS / "object-schemas").glob(f"*{suffix}")
    )


def object_schema(bro_type: str) -> dict:
    """The JSON Schema of the object that `Parser` returns."""
    return read_json("object-schemas", f"{check(bro_type)}-object.schema.json")


def relational_schema(name: str) -> dict:
    """The tables of a BRO type, such as `cpt`. Or `source-file`, for the table of the
    files themselves."""
    if name != SOURCE_FILE:
        check(name)
    return read_json("relational-schemas", f"{name}-relational-schema.json")


def tables_sql(bro_types: str | Iterable[str]) -> str:
    """The SQL that creates every table that `to_arrow` returns for one or more BRO types, in
    DuckDB or Postgres. It leaves tables that are already there as they are."""
    names = [SOURCE_FILE, *checked(bro_types)]
    files = [SQL / f"{name}.sql" for name in names]
    return "\n".join(file.read_text(encoding="utf-8") for file in files)


def geopackage_sql(bro_types: str | Iterable[str]) -> str:
    """The SQL that creates every table that `to_arrow` returns for one or more BRO types in
    a GeoPackage, or in an empty SQLite database, which it makes a GeoPackage. It leaves
    tables that are already there as they are.

    A main table with a location has a column `geom` for a point. It is empty until you
    fill it, because SQLite can not make a point."""
    names = ["start", SOURCE_FILE, *checked(bro_types)]
    files = [SQL / "geopackage" / f"{name}.sql" for name in names]
    return "\n".join(file.read_text(encoding="utf-8") for file in files)


def views_sql(bro_types: str | Iterable[str]) -> str:
    """The SQL that creates the views `bro_location` and `bro_registration_history`, which
    put these BRO types together. Create their tables first. To add a BRO type later, run it
    again with all of them.

    A BRO type without a location, such as `gld`, is not in `bro_location`. That view is
    left out when none of them has one."""
    bro_types = checked(bro_types)
    statements = []
    for view in sorted((SQL / "views").iterdir()):
        files = [view / f"{bro_type}.sql" for bro_type in bro_types]
        parts = [file.read_text(encoding="utf-8") for file in files if file.exists()]
        if parts:
            select = "union all\n".join(parts)
            statements.append(f"create or replace view {view.name} as\n{select};\n")
    return "\n".join(statements)


def checked(bro_types: str | Iterable[str]) -> list[str]:
    """One or more BRO types as a list, each once."""
    if isinstance(bro_types, str):
        bro_types = [bro_types]
    return [check(bro_type) for bro_type in dict.fromkeys(bro_types)]


def check(bro_type: str) -> str:
    if bro_type not in types():
        raise ValueError(f"No BRO type {bro_type}, only {', '.join(types())}")
    return bro_type


def read_json(folder: str, name: str) -> dict:
    return json.loads((SCHEMAS / folder / name).read_text(encoding="utf-8"))

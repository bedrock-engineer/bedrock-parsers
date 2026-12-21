"""The schemas and the SQL that come with this package: a copy of what schemagen
generates (`just schemas` makes it)."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Literal, get_args

SCHEMAS = Path(__file__).parent / "schemas"
SQL = SCHEMAS / "sql"
SOURCE_FILE = "source-file"
"""The relational schema of the table `source_file`."""

Points = Literal["duckdb-spatial", "postgis"]
POINTS = get_args(Points)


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


def sql(bro_type: str, points: Points | None = None) -> str:
    """The SQL that creates every table that `to_arrow` returns for a BRO type, in DuckDB
    or Postgres. It leaves tables that are already there as they are.

    With `points`, the main table also has its locations as points, which needs DuckDB's
    spatial extension or PostGIS. A BRO type without a location, such as `gld`, gives the
    same SQL with and without `points`."""
    check(bro_type)
    check_points(points)
    file = SQL / f"{bro_type}-{points}.sql"
    if not file.exists():
        file = SQL / f"{bro_type}.sql"
    files = [SQL / f"{SOURCE_FILE}.sql", file]
    return "\n".join(file.read_text(encoding="utf-8") for file in files)


def views_sql(bro_types: Iterable[str], points: Points | None = None) -> str:
    """The SQL that creates the views `bro_location` and `bro_registration_history`, which
    put these BRO types together. Create their tables first, with the same `points`. To add
    a BRO type later, run it again with all of them.

    A BRO type without a location, such as `gld`, is not in `bro_location`. That view is
    left out when none of them has one."""
    bro_types = [check(bro_type) for bro_type in dict.fromkeys(bro_types)]
    check_points(points)
    statements = []
    for view in sorted((SQL / "views").iterdir()):
        parts = []
        for bro_type in bro_types:
            file = view / f"{bro_type}-points.sql"
            if points is None or not file.exists():
                file = view / f"{bro_type}.sql"
            if file.exists():
                parts.append(file.read_text(encoding="utf-8"))
        if parts:
            select = "union all\n".join(parts)
            statements.append(f"create or replace view {view.name} as\n{select};\n")
    return "\n".join(statements)


def check_points(points: str | None) -> None:
    if points not in (None, *POINTS):
        raise ValueError(f"No points for {points}, only for {', '.join(POINTS)}")


def check(bro_type: str) -> str:
    if bro_type not in types():
        raise ValueError(f"No BRO type {bro_type}, only {', '.join(types())}")
    return bro_type


def read_json(folder: str, name: str) -> dict:
    return json.loads((SCHEMAS / folder / name).read_text(encoding="utf-8"))

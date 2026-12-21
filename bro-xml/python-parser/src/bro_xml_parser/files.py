"""The schemas and the SQL that come with this package: a copy of what schemagen
generates (`just schemas` makes it)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, get_args

SCHEMAS = Path(__file__).parent / "schemas"
SOURCE_FILE = "source-file"
"""The relational schema of the table `source_file`."""
LOCATION = "bro_location"
"""The table with the locations, which not every BRO type has."""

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

    With `points`, the table `bro_location` also has its locations as points, which
    needs DuckDB's spatial extension or PostGIS. A BRO type without that table, such as
    `gld`, gives the same SQL with and without `points`."""
    tables = {table["name"] for table in relational_schema(bro_type)["tables"]}
    if points not in (None, *POINTS):
        raise ValueError(f"No points for {points}, only for {', '.join(POINTS)}")
    location = [f"location/{points or 'plain'}"] if LOCATION in tables else []
    return "\n".join(
        (SCHEMAS / "sql" / f"{name}.sql").read_text(encoding="utf-8")
        for name in (SOURCE_FILE, "bro", *location, bro_type)
    )


def check(bro_type: str) -> str:
    if bro_type not in types():
        raise ValueError(f"No BRO type {bro_type}, only {', '.join(types())}")
    return bro_type


def read_json(folder: str, name: str) -> dict:
    return json.loads((SCHEMAS / folder / name).read_text(encoding="utf-8"))

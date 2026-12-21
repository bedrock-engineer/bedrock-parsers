"""The schemas and the SQL that come with this package: a copy of what schemagen
generates (`just schemas` makes it)."""

from __future__ import annotations

import json
from pathlib import Path

SCHEMAS = Path(__file__).parent / "schemas"
SOURCE_FILE = "source-file"
"""The relational schema of the table `source_file`, which all types share."""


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
    """The tables of a BRO type, or the table `source-file`."""
    if name != SOURCE_FILE:
        check(name)
    return read_json("relational-schemas", f"{name}-relational-schema.json")


def flavors() -> list[str]:
    """The databases that there is SQL for, such as `duckdb-spatial`."""
    return sorted(path.name for path in (SCHEMAS / "sql").iterdir())


def sql(bro_type: str, flavor: str) -> str:
    """The SQL that creates every table that `to_arrow` returns for a BRO type. It
    leaves tables that are already there as they are."""
    check(bro_type)
    if flavor not in flavors():
        raise ValueError(f"No SQL for {flavor}, only for {', '.join(flavors())}")
    folder = SCHEMAS / "sql" / flavor
    return "\n".join(
        (folder / f"{name}.sql").read_text(encoding="utf-8")
        for name in (SOURCE_FILE, bro_type)
    )


def check(bro_type: str) -> str:
    if bro_type not in types():
        raise ValueError(f"No BRO type {bro_type}, only {', '.join(types())}")
    return bro_type


def read_json(folder: str, name: str) -> dict:
    return json.loads((SCHEMAS / folder / name).read_text(encoding="utf-8"))

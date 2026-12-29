"""The schemas and the SQL that come with this package: a copy of what schemagen
generates (`just schemas` makes it)."""

from __future__ import annotations

import difflib
import json
import re
from collections.abc import Iterable, Sequence
from pathlib import Path

from .names import BroType, TableName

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


def characteristics_schema(bro_type: str) -> dict:
    """The JSON Schema of the characteristics of a BRO entry in BRO's answer to a search,
    as `characteristics` returns them. Not every BRO type has them: a GLD has none."""
    path = (
        SCHEMAS
        / "object-schemas"
        / "characteristics"
        / f"{check(bro_type)}-object.schema.json"
    )
    if not path.exists():
        raise ValueError(f"A {bro_type} has no characteristics")
    return json.loads(path.read_text(encoding="utf-8"))


def relational_schema(name: str) -> dict:
    """The tables of a BRO type, such as `cpt`. Or `source-file`, for the table of the
    files themselves."""
    if name != SOURCE_FILE:
        check(name)
    return read_json("relational-schemas", f"{name}-relational-schema.json")


def sql(
    bro_types: BroType | Iterable[BroType],
    tables: TableName | Sequence[TableName] | None = None,
) -> str:
    """The SQL that creates every table that `to_arrow` returns for one or more BRO types, in
    DuckDB or Postgres. It leaves tables that are already there as they are.

    With `tables`, only those tables and the ones they lie in, as `to_arrow` gives them
    with the same `tables`."""
    return statements(SQL, [SOURCE_FILE], checked(bro_types), tables)


def geopackage_sql(
    bro_types: BroType | Iterable[BroType],
    tables: TableName | Sequence[TableName] | None = None,
) -> str:
    """The SQL that creates every table that `to_arrow` returns for one or more BRO types in
    a GeoPackage, or in an empty SQLite database, which it makes a GeoPackage. It leaves
    tables that are already there as they are.

    A main table with a location has a column `geom` for a point. It is empty until you
    fill it, because SQLite can not make a point.

    With `tables`, only those tables and the ones they lie in, as `to_arrow` gives them
    with the same `tables`."""
    return statements(
        SQL / "geopackage", ["start", SOURCE_FILE], checked(bro_types), tables
    )


def statements(
    folder: Path,
    first: list[str],
    bro_types: list[str],
    tables: str | Iterable[str] | None,
) -> str:
    """The SQL in `folder` of `first` and of the BRO types, with only the tables in
    `tables` and the ones they lie in, when it is there."""
    texts = [(folder / f"{name}.sql").read_text(encoding="utf-8") for name in first]
    if tables is None:
        names = None
    else:
        tables = [tables] if isinstance(tables, str) else list(tables)
        names = {name for names in with_parents(tables).values() for name in names}
        for name in tables:
            if table_type(name) not in bro_types:
                raise ValueError(
                    f"{name} is not a table of {', '.join(bro_types)}: "
                    "give its BRO type too"
                )
    for bro_type in bro_types:
        text = (folder / f"{bro_type}.sql").read_text(encoding="utf-8")
        if names is not None:
            text = only(text, names)
        texts.append(text)
    return "\n".join(texts)


CREATE_TABLE = re.compile(r"^create table if not exists (\w+) \(", re.MULTILINE)


def only(text: str, names: set[str]) -> str:
    """The SQL of a BRO type with only the tables in `names`. In the SQL that schemagen
    makes, each table is one block, with what belongs to it, after a block of
    comments."""
    blocks = text.rstrip("\n").split("\n\n")
    kept = [
        block
        for block in blocks
        if (created := CREATE_TABLE.search(block)) is None or created[1] in names
    ]
    return "\n\n".join(kept) + "\n"


def table_type(name: str) -> str:
    """The BRO type that the table `name` is of."""
    for bro_type in types():
        if any(t["name"] == name for t in relational_schema(bro_type)["tables"]):
            return bro_type
    names = [
        t["name"] for bro_type in types() for t in relational_schema(bro_type)["tables"]
    ]
    close = difflib.get_close_matches(name, names, n=3)
    hint = (
        f": did you mean {' or '.join(close)}?"
        if close
        else ". The tables of a BRO type are in relational_schema(bro_type)"
    )
    raise ValueError(f"There is no table {name}{hint}")


def with_parents(tables: Iterable[str]) -> dict[str, list[str]]:
    """The tables, and every table that they lie in, by their BRO type. Each comes after
    the ones it points to, as in the relational schema."""
    needed: dict[str, set[str]] = {}

    def need(bro_type: str, name: str, by_name: dict[str, dict]) -> None:
        if name not in needed.setdefault(bro_type, set()):
            needed[bro_type].add(name)
            for foreign_key in by_name[name].get("foreignKeys", []):
                need(bro_type, foreign_key["references"]["table"], by_name)

    for name in tables:
        bro_type = table_type(name)
        schema = relational_schema(bro_type)["tables"]
        need(bro_type, name, {t["name"]: t for t in schema})
    return {
        bro_type: [
            t["name"]
            for t in relational_schema(bro_type)["tables"]
            if t["name"] in names
        ]
        for bro_type, names in needed.items()
    }


def views_sql(bro_types: BroType | Iterable[BroType]) -> str:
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

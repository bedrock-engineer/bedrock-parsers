"""The schemas and the SQL that come with this package: a copy of what schemagen
generates (`just schemas` makes it)."""

from __future__ import annotations

import difflib
import json
from collections.abc import Iterable, Sequence
from pathlib import Path

from .names import BroRegistrationType, TableName

SCHEMAS = Path(__file__).parent / "schemas"
SQL = SCHEMAS / "sql"
SOURCE_FILE = "source-file"
"""The relational schema of the table `source_file`."""


def types() -> list[str]:
    """The BRO registration types that this package can read, such as `cpt`."""
    suffix = "-object.schema.json"
    return sorted(
        path.name.removesuffix(suffix)
        for path in (SCHEMAS / "object-schemas").glob(f"*{suffix}")
    )


def object_schema(bro_registration_type: str) -> dict:
    """The JSON Schema of the object that `Parser` returns."""
    return read_json(
        "object-schemas", f"{check(bro_registration_type)}-object.schema.json"
    )


def characteristics_schema(bro_registration_type: str) -> dict:
    """The JSON Schema of the characteristics of a BRO entry in BRO's answer to a search,
    as `characteristics` returns them. Not every BRO registration type has them: a GLD has none."""
    folder, name = (
        "object-schemas/characteristics",
        f"{check(bro_registration_type)}-object.schema.json",
    )
    if not (SCHEMAS / folder / name).exists():
        raise ValueError(f"A {bro_registration_type} has no characteristics")
    return read_json(folder, name)


def relational_schema(name: str) -> dict:
    """The tables of a BRO registration type, such as `cpt`. Or `source-file`, for the table of the
    files themselves."""
    if name != SOURCE_FILE:
        check(name)
    return read_json("relational-schemas", f"{name}-relational-schema.json")


def tables_sql(
    bro_registration_types: BroRegistrationType | Iterable[BroRegistrationType],
    tables: TableName | Sequence[TableName] | None = None,
) -> str:
    """The SQL that creates every table that `to_arrow` returns for one or more BRO registration types, in
    DuckDB or Postgres. It leaves tables that are already there as they are.

    With `tables`, only those tables and the ones they lie in, as `to_arrow` gives them
    with the same `tables`."""
    return statements(SQL, checked(bro_registration_types), tables)


def geopackage_sql(
    bro_registration_types: BroRegistrationType | Iterable[BroRegistrationType],
    tables: TableName | Sequence[TableName] | None = None,
) -> str:
    """The SQL that creates every table that `to_arrow` returns for one or more BRO registration types in
    a GeoPackage, or in an empty SQLite database, which it makes a GeoPackage. It leaves
    tables that are already there as they are.

    A main table with a location has a column `geom` for a point. It is empty until you
    fill it, because SQLite can not make a point.

    With `tables`, only those tables and the ones they lie in, as `to_arrow` gives them
    with the same `tables`."""
    start = (SQL / "geopackage" / "start.sql").read_text(encoding="utf-8")
    return (
        start
        + "\n"
        + statements(SQL / "geopackage", checked(bro_registration_types), tables)
    )


def statements(
    folder: Path,
    bro_registration_types: list[str],
    tables: str | Iterable[str] | None,
) -> str:
    """The SQL in `folder` of `source_file` and of the tables of the BRO registration types, each after
    the ones it points to: only those in `tables` and the ones they lie in, when it is
    there. Each table has a file of its own."""
    names = None
    if tables is not None:
        tables = [tables] if isinstance(tables, str) else list(tables)
        for name in tables:
            if table_type(name) not in bro_registration_types:
                raise ValueError(
                    f"{name} is not a table of {', '.join(bro_registration_types)}: "
                    "give its BRO registration type too"
                )
        names = {name for names in with_parents(tables).values() for name in names}
    texts = []
    for schema in [SOURCE_FILE, *bro_registration_types]:
        for table in relational_schema(schema)["tables"]:
            if schema == SOURCE_FILE or names is None or table["name"] in names:
                path = folder / schema / f"{table['name']}.sql"
                texts.append(without_header(path.read_text(encoding="utf-8")))
    return "\n".join(texts)


def without_header(text: str) -> str:
    """A generated SQL file without its first line, which says it is generated: put
    together, the files would say it once for each table."""
    first, _, rest = text.partition("\n")
    return rest if first.startswith("-- GENERATED") else text


def table_type(name: str) -> str:
    """The BRO registration type that the table `name` is of."""
    for bro_registration_type in types():
        if any(
            t["name"] == name
            for t in relational_schema(bro_registration_type)["tables"]
        ):
            return bro_registration_type
    names = [
        t["name"]
        for bro_registration_type in types()
        for t in relational_schema(bro_registration_type)["tables"]
    ]
    close = difflib.get_close_matches(name, names, n=3)
    hint = (
        f": did you mean {' or '.join(close)}?"
        if close
        else ". The tables of a BRO registration type are in relational_schema(bro_registration_type)"
    )
    raise ValueError(f"There is no table {name}{hint}")


def with_parents(tables: Iterable[str]) -> dict[str, list[str]]:
    """The tables, and every table that they lie in, by their BRO registration type. Each comes after
    the ones it points to, as in the relational schema."""
    needed: dict[str, set[str]] = {}

    def need(bro_registration_type: str, name: str, by_name: dict[str, dict]) -> None:
        if name not in needed.setdefault(bro_registration_type, set()):
            needed[bro_registration_type].add(name)
            for foreign_key in by_name[name].get("foreignKeys", []):
                need(bro_registration_type, foreign_key["references"]["table"], by_name)

    for name in tables:
        bro_registration_type = table_type(name)
        schema = relational_schema(bro_registration_type)["tables"]
        need(bro_registration_type, name, {t["name"]: t for t in schema})
    return {
        bro_registration_type: [
            t["name"]
            for t in relational_schema(bro_registration_type)["tables"]
            if t["name"] in names
        ]
        for bro_registration_type, names in needed.items()
    }


def views_sql(
    bro_registration_types: BroRegistrationType | Iterable[BroRegistrationType],
) -> str:
    """The SQL that creates the views `bro_location` and `bro_registration_history`, which
    put these BRO registration types together. Create their tables first. To add a BRO registration
    type later, run it again with all of them.

    A BRO registration type without a location, such as `gld`, is not in `bro_location`. That view
    is left out when none of them has one."""
    statements = []
    for view in sorted((SQL / "views").iterdir()):
        files = [
            view / f"{bro_registration_type}.sql"
            for bro_registration_type in checked(bro_registration_types)
        ]
        parts = [
            without_header(file.read_text(encoding="utf-8"))
            for file in files
            if file.exists()
        ]
        if parts:
            select = "union all\n".join(parts)
            statements.append(f"create or replace view {view.name} as\n{select};\n")
    return "\n".join(statements)


def checked(bro_registration_types: str | Iterable[str]) -> list[str]:
    """One or more BRO registration types as a list, each once."""
    if isinstance(bro_registration_types, str):
        bro_registration_types = [bro_registration_types]
    return [
        check(bro_registration_type)
        for bro_registration_type in dict.fromkeys(bro_registration_types)
    ]


def check(bro_registration_type: str) -> str:
    if bro_registration_type not in types():
        raise ValueError(
            f"No BRO registration type {bro_registration_type}, only {', '.join(types())}"
        )
    return bro_registration_type


def read_json(folder: str, name: str) -> dict:
    return json.loads((SCHEMAS / folder / name).read_text(encoding="utf-8"))

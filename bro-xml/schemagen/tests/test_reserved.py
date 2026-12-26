"""Every name of the committed relational schemas is one that every database takes
without quotes: no database's reserved word, and SQLite, which has no list of its
own here, takes it as a table and as a column."""

import json
import sqlite3

import pytest
from bro_xml_schemagen.paths import RELATIONAL_SCHEMA_SUFFIX, RELATIONAL_SCHEMAS
from bro_xml_schemagen.relational_schemas import names as relational_schemas
from bro_xml_schemagen.relational_schemas.reserved import (
    DUCKDB,
    MYSQL,
    ORACLE,
    POSTGRES,
    SQL_SERVER,
)

TYPES = relational_schemas()


def names(name: str) -> set[str]:
    relational_schema = json.loads(
        (RELATIONAL_SCHEMAS / f"{name}{RELATIONAL_SCHEMA_SUFFIX}").read_text(
            encoding="utf-8"
        )
    )
    return {
        found
        for table in relational_schema["tables"]
        for found in [
            table["name"],
            *(c["name"] for c in table["columns"]),
            *(p["name"] for p in table.get("points", [])),
        ]
    }


def test_each_list_holds_single_lower_case_words():
    for words in (POSTGRES, DUCKDB, MYSQL, SQL_SERVER, ORACLE):
        assert all(w.islower() and w.isidentifier() for w in words)


@pytest.mark.parametrize("name", TYPES)
def test_no_name_is_reserved_in_any_database(name):
    lists = {
        "Postgres": POSTGRES,
        "DuckDB": DUCKDB,
        "MySQL": MYSQL,
        "SQL Server": SQL_SERVER,
        "Oracle": ORACLE,
    }
    reserved = {
        (found, database)
        for found in names(name)
        for database, words in lists.items()
        if found in words
    }
    assert reserved == set()


@pytest.mark.parametrize("name", TYPES)
def test_sqlite_takes_every_name_as_a_table_and_a_column(name):
    database = sqlite3.connect(":memory:")
    refused = []
    for found in sorted(names(name)):
        try:
            database.execute(f"create table {found} ({found} integer)")
            database.execute(f"drop table {found}")
        except sqlite3.Error as error:
            refused.append(f"{found}: {error}")
    assert refused == []

"""Files into Postgres, as docs/bro-xml/fill-a-database.md does it.

Runs when BRO_XML_PARSER_POSTGRES has the URI of a database. The tests put
their tables in a database schema of their own, `bro_xml_parser_test`, and drop it
afterwards. Without the URI they are skipped.
"""

import os

import adbc_driver_postgresql.dbapi as postgres
import pytest
from bro_xml_parser import tables_sql, types, views_sql

URI = os.environ.get("BRO_XML_PARSER_POSTGRES")
pytestmark = pytest.mark.skipif(not URI, reason="BRO_XML_PARSER_POSTGRES is not set")


def fill(connection, tables) -> None:
    with connection.cursor() as cursor:
        for name, rows in tables.items():
            columns = ", ".join(rows.column_names)
            cursor.adbc_ingest("new_rows", rows, mode="create", temporary=True)
            cursor.execute(
                f"insert into {name} ({columns}) select {columns} from new_rows "
                "on conflict do nothing"
            )
            cursor.execute("drop table new_rows")
    connection.commit()


def query(connection, statement: str) -> list[tuple]:
    with connection.cursor() as cursor:
        cursor.execute(statement)
        return cursor.fetchall()


def run(connection, statements: str) -> None:
    with connection.cursor() as cursor:
        cursor.executescript(statements)
    connection.commit()


@pytest.fixture
def connection():
    drop = "drop schema if exists bro_xml_parser_test cascade;"
    with postgres.connect(URI) as connection:
        run(
            connection,
            f"{drop} create schema bro_xml_parser_test; "
            "set search_path to bro_xml_parser_test;",
        )
        yield connection
        connection.rollback()
        run(connection, drop)


@pytest.mark.parametrize("bro_registration_type", types())
def test_the_database_holds_every_row_and_loading_again_adds_none(
    bro_registration_type, example_tables, connection
):
    tables = example_tables(bro_registration_type)
    for _ in range(2):
        run(connection, tables_sql(bro_registration_type))
        fill(connection, tables)
        for name, rows in tables.items():
            ((count,),) = query(connection, f"select count(*) from {name}")
            assert count == rows.num_rows, name
    with connection.cursor() as cursor:
        for name, rows in tables.items():
            columns = ", ".join(rows.column_names)
            cursor.adbc_ingest("new_rows", rows, mode="create", temporary=True)
            cursor.execute(
                f"select count(*) from (select {columns} from new_rows "
                f"except all select {columns} from {name}) as lost"
            )
            assert cursor.fetchone() == (0,), name
            cursor.execute("drop table new_rows")


def test_an_object_can_be_deleted_from_the_last_table_to_the_first(
    example_tables, connection
):
    run(connection, tables_sql("cpt"))
    tables = example_tables("cpt")
    fill(connection, tables)
    object_hash = tables["cpt"]["object_hash"][0].as_py()
    # from the last table to the first, as each comes after the ones it points to
    names = [name for name in reversed(tables) if name != "source_file"]
    for name in names:
        run(connection, f"delete from {name} where object_hash = '{object_hash}';")
    ((count,),) = query(connection, "select count(*) from cpt")
    assert count == tables["cpt"].num_rows - 1


def test_the_views_put_the_bro_registration_types_together(example_tables, connection):
    rows = 0
    for bro_registration_type in types():
        run(connection, tables_sql(bro_registration_type))
        tables = example_tables(bro_registration_type)
        fill(connection, tables)
        rows += tables[bro_registration_type].num_rows
    # a BRO registration type can be added later
    for bro_registration_types in (["cpt"], types()):
        run(connection, views_sql(bro_registration_types))
        found = query(
            connection, "select distinct bro_registration_type from bro_location"
        )
        with_location = {"bhrg", "bhrgt", "cpt", "gmw"} & set(bro_registration_types)
        assert {
            bro_registration_type for (bro_registration_type,) in found
        } == with_location
    ((count,),) = query(connection, "select count(*) from bro_registration_history")
    assert count == rows

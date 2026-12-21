"""Files into Postgres, as docs/bro-xml/fill-a-database.md does it.

Runs when BRO_XML_PARSER_POSTGRES has the URI of a database with PostGIS, in which the
tests may drop and create the schema of each type and the table source_file. Otherwise the
tests are skipped.
"""

import os

import adbc_driver_postgresql.dbapi as postgres
import pytest
from bro_xml_parser import sql, types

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
    with postgres.connect(URI) as connection:
        yield connection
        connection.rollback()


def start_empty(connection, bro_type: str) -> None:
    run(
        connection,
        f"drop schema if exists {bro_type} cascade; drop table if exists source_file;",
    )


@pytest.mark.parametrize("flavor", ["postgres", "postgis"])
@pytest.mark.parametrize("bro_type", types())
def test_the_database_holds_every_row_and_loading_again_adds_none(
    bro_type, flavor, example_tables, connection
):
    tables = example_tables(bro_type)
    start_empty(connection, bro_type)
    for _ in range(2):
        run(connection, sql(bro_type, flavor))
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


def test_deleting_an_object_deletes_its_rows_and_each_location_is_a_point(
    example_tables, connection
):
    start_empty(connection, "cpt")
    run(connection, sql("cpt", "postgis"))
    fill(connection, example_tables("cpt"))
    points = query(
        connection,
        "select distinct st_srid(standardized_location), "
        "'EPSG:' || st_srid(delivered_location) = delivered_location_epsg, "
        "st_x(delivered_location) = delivered_location_x "
        "from cpt.geotechnical_cpt_survey",
    )
    assert points == [(4258, True, True)]
    run(connection, "delete from cpt.geotechnical_cpt_survey;")
    assert query(
        connection, "select count(*) from cpt.cone_penetration_test_result"
    ) == [(0,)]

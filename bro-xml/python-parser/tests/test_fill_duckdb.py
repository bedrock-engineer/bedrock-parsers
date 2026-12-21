"""Files into DuckDB, as docs/bro-xml/fill-a-database.md does it."""

import duckdb
import pytest
from bro_xml_parser import sql, to_arrow, types


def fill(connection, tables) -> None:
    for name, rows in tables.items():
        connection.register("rows", rows)
        connection.execute(f"insert or ignore into {name} by name select * from rows")


def connect(points: str | None):
    connection = duckdb.connect()
    if points == "duckdb-spatial":
        connection.execute("install spatial; load spatial")
    return connection


def counts(connection, tables) -> dict[str, int]:
    return {
        name: connection.execute(f"select count(*) from {name}").fetchall()[0][0]
        for name in tables
    }


@pytest.mark.parametrize("points", [None, "duckdb-spatial"])
@pytest.mark.parametrize("bro_type", types())
def test_the_database_holds_every_row_and_loading_again_adds_none(
    bro_type, points, example_tables
):
    tables = example_tables(bro_type)
    connection = connect(points)
    for _ in range(2):
        connection.execute(sql(bro_type, points))
        fill(connection, tables)
        assert counts(connection, tables) == {n: t.num_rows for n, t in tables.items()}
    for name, rows in tables.items():
        columns = ", ".join(rows.column_names)
        connection.register("rows", rows)
        lost = connection.execute(
            f"select {columns} from rows except all select {columns} from {name}"
        ).fetchall()
        assert lost == [], name


def test_the_corpus_fits(corpus_type, documents):
    """Its CPTs have cases that the examples do not have."""
    tables = to_arrow(corpus_type, documents(corpus_type))
    connection = connect(None)
    connection.execute(sql(corpus_type))
    fill(connection, tables)
    assert counts(connection, tables) == {n: t.num_rows for n, t in tables.items()}


@pytest.fixture
def cpts(example_tables):
    connection = connect("duckdb-spatial")
    connection.execute(sql("cpt", "duckdb-spatial"))
    fill(connection, example_tables("cpt"))
    return connection


def test_a_double_row_an_orphan_and_a_missing_value_are_refused(cpts):
    with pytest.raises(duckdb.ConstraintException, match="[Dd]uplicate"):
        cpts.execute("insert into cpt_parameters by name select * from cpt_parameters")
    with pytest.raises(duckdb.ConstraintException, match="foreign key"):
        cpts.execute(
            "insert into cpt_dissipation_test by name "
            "select * replace ('none' as object_hash) from cpt_dissipation_test"
        )
    with pytest.raises(duckdb.ConstraintException, match="NOT NULL"):
        cpts.execute("insert into cpt_parameters (object_hash) values ('x')")


def test_each_location_is_a_point_and_a_fixed_crs_is_in_its_type(cpts):
    rows = cpts.execute("""
        select typeof(standardized_location), typeof(delivered_location),
          st_x(standardized_location) = standardized_location_x,
          st_y(delivered_location) = delivered_location_y
        from bro_location
    """).fetchall()
    assert set(rows) == {("GEOMETRY('EPSG:4258')", "GEOMETRY", True, True)}


def test_the_bro_types_share_one_database(example_tables):
    connection = connect(None)
    for bro_type in ("cpt", "gmw", "gmn"):
        connection.execute(sql(bro_type))
        fill(connection, example_tables(bro_type))
    found = {
        table: {
            row[0]
            for row in connection.execute(f"select bro_type from {table}").fetchall()
        }
        for table in ("bro_registration_history", "bro_location")
    }
    assert found == {
        "bro_registration_history": {"cpt", "gmw", "gmn"},
        "bro_location": {"cpt", "gmw"},
    }


def test_an_object_can_be_deleted_from_the_last_table_to_the_first(
    cpts, example_tables
):
    tables = example_tables("cpt")
    object_hash = tables["cpt"]["object_hash"][0].as_py()
    del tables["source_file"]
    for name in reversed(tables):
        cpts.execute(f"delete from {name} where object_hash = ?", [object_hash])
    left = counts(cpts, tables)
    assert left["cpt"] == left["bro_location"] == tables["cpt"].num_rows - 1

"""Files into DuckDB, as docs/bro-xml/fill-a-database.md does it."""

import duckdb
import pytest
from bro_xml_parser import relational_schema, tables_sql, to_arrow, types, views_sql


def fill(connection, tables) -> None:
    for name, rows in tables.items():
        connection.register("rows", rows)
        connection.execute(f"insert or ignore into {name} by name select * from rows")


def counts(connection, tables) -> dict[str, int]:
    return {
        name: connection.execute(f"select count(*) from {name}").fetchall()[0][0]
        for name in tables
    }


@pytest.mark.parametrize("bro_registration_type", types())
def test_the_database_holds_every_row_and_loading_again_adds_none(
    bro_registration_type, example_tables
):
    tables = example_tables(bro_registration_type)
    connection = duckdb.connect()
    for _ in range(2):
        connection.execute(tables_sql(bro_registration_type))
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
    tables = to_arrow(documents(corpus_type))
    connection = duckdb.connect()
    connection.execute(tables_sql(corpus_type))
    fill(connection, tables)
    assert counts(connection, tables) == {n: t.num_rows for n, t in tables.items()}


@pytest.fixture
def cpts(example_tables):
    connection = duckdb.connect()
    connection.execute(tables_sql("cpt"))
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


VIEWS = ("bro_location", "bro_registration_history")


def bro_registration_types_in(connection, view: str) -> set[str]:
    rows = connection.execute(
        f"select distinct bro_registration_type from {view}"
    ).fetchall()
    return {bro_registration_type for (bro_registration_type,) in rows}


def test_the_views_put_the_bro_registration_types_together(example_tables):
    connection = duckdb.connect()
    rows = 0
    for bro_registration_type in types():
        connection.execute(tables_sql(bro_registration_type))
        tables = example_tables(bro_registration_type)
        fill(connection, tables)
        rows += tables[bro_registration_type].num_rows
    # a BRO registration type can be added later
    connection.execute(views_sql(["cpt"]))
    assert bro_registration_types_in(connection, "bro_location") == {"cpt"}
    connection.execute(views_sql(types()))
    assert bro_registration_types_in(connection, "bro_location") == {
        "bhrg",
        "bhrgt",
        "cpt",
        "gmw",
    }
    assert bro_registration_types_in(connection, "bro_registration_history") == set(
        types()
    )
    assert counts(connection, VIEWS)["bro_registration_history"] == rows
    wells = connection.execute("""
        select v.ground_level_position is not distinct from w.ground_level_position,
          v.delivered_location_x = w.delivered_location_x
        from bro_location v join gmw w using (object_hash)
    """).fetchall()
    assert set(wells) == {(True, True)}
    cpts = connection.execute("""
        select distinct v.ground_level_position = c.delivered_vertical_position_offset
        from bro_location v join cpt c using (object_hash)
    """).fetchall()
    assert cpts == [(True,)]


def test_an_object_can_be_deleted_from_the_last_table_to_the_first(
    cpts, example_tables
):
    tables = example_tables("cpt")
    object_hash = tables["cpt"]["object_hash"][0].as_py()
    del tables["source_file"]
    for name in reversed(tables):
        cpts.execute(f"delete from {name} where object_hash = ?", [object_hash])
    left = counts(cpts, tables)
    assert left["cpt"] == tables["cpt"].num_rows - 1


@pytest.mark.parametrize("bro_registration_type", types())
def test_the_sql_of_each_table_runs_on_its_own(bro_registration_type):
    for table in relational_schema(bro_registration_type)["tables"]:
        connection = duckdb.connect()
        connection.execute(tables_sql(bro_registration_type, tables=table["name"]))
        connection.execute(f"select * from {table['name']}")


def test_a_table_can_be_added_later(examples):
    files = examples("cpt")
    connection = duckdb.connect()
    first = ["cpt"]
    connection.execute(tables_sql("cpt", tables=first))
    fill(connection, to_arrow(files, tables=first))
    later = ["cpt", "cpt_dissipation_test"]
    connection.execute(tables_sql("cpt", tables=later))
    tables = to_arrow(files, tables=later)
    fill(connection, tables)
    there = connection.execute(
        "select table_name from information_schema.tables where table_type = 'BASE TABLE'"
    ).fetchall()
    there = {name for (name,) in there}
    assert there == {"source_file", "cpt", "cpt_dissipation_test"}
    assert counts(connection, tables) == {n: t.num_rows for n, t in tables.items()}
    connection.execute(views_sql(["cpt"]))
    assert counts(connection, VIEWS)["bro_location"] == tables["cpt"].num_rows


def test_the_sql_does_not_say_it_is_generated_for_each_table():
    assert "GENERATED" not in tables_sql(types()) + views_sql(types())

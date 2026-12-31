"""Files into a GeoPackage, as docs/bro-xml/fill-a-database.md does it."""

import json
import sqlite3
import struct
from datetime import date, datetime

import pytest
from bro_xml_parser import geopackage_sql, relational_schema, types


def in_utc(time: datetime) -> str:
    return time.isoformat(timespec="milliseconds").replace("+00:00", "Z")


STORED_AS_TEXT = {list: json.dumps, date: date.isoformat, datetime: in_utc}
for kind, to_text in STORED_AS_TEXT.items():
    sqlite3.register_adapter(kind, to_text)


def point(x: float, y: float) -> bytes:
    return struct.pack("<2sBBiBIdd", b"GP", 0, 1, 4258, 1, 1, x, y)


def fill(connection, tables) -> None:
    for name, rows in tables.items():
        columns = rows.column_names
        connection.executemany(
            f"insert into {name} ({', '.join(columns)}) "
            f"values (:{', :'.join(columns)}) on conflict do nothing",
            rows.to_pylist(),
        )
        if "standardized_location_x" in columns:
            connection.execute(
                f"update {name} set "
                "geom = point(standardized_location_x, standardized_location_y)"
            )


@pytest.fixture
def connection():
    connection = sqlite3.connect(":memory:")
    connection.execute("pragma foreign_keys = on")
    connection.create_function("point", 2, point)
    return connection


@pytest.mark.parametrize("bro_registration_type", types())
def test_a_geopackage_holds_every_row_and_loading_again_adds_none(
    bro_registration_type, example_tables, connection
):
    tables = example_tables(bro_registration_type)
    for _ in range(2):
        connection.executescript(geopackage_sql(bro_registration_type))
        fill(connection, tables)
        for name, rows in tables.items():
            ((count,),) = connection.execute(f"select count(*) from {name}")
            assert count == rows.num_rows, name
    for name, rows in tables.items():
        columns = rows.column_names
        found = connection.execute(f"select {', '.join(columns)} from {name}")
        expected = [
            tuple(STORED_AS_TEXT.get(type(v), lambda v: v)(v) for v in row.values())
            for row in rows.to_pylist()
        ]
        assert found.fetchall() == expected, name


def test_the_bro_registration_types_share_one_geopackage_with_a_layer_per_table(
    example_tables, connection
):
    names = ["source_file"]
    for bro_registration_type in types():
        connection.executescript(geopackage_sql(bro_registration_type))
        fill(connection, example_tables(bro_registration_type))
        names += [
            table["name"]
            for table in relational_schema(bro_registration_type)["tables"]
        ]
    contents = connection.execute("select table_name, data_type from gpkg_contents")
    layers = dict(contents.fetchall())
    assert sorted(layers) == sorted(names)
    # the BRO registration types with a location are on the map
    on_the_map = [name for name, kind in layers.items() if kind == "features"]
    assert sorted(on_the_map) == ["bhrg", "bhrgt", "cpt", "gmw"]
    columns = connection.execute("select table_name from gpkg_geometry_columns")
    assert sorted(name for (name,) in columns) == sorted(on_the_map)
    for name in on_the_map:
        rows = connection.execute(
            f"select geom, standardized_location_x, standardized_location_y from {name}"
        ).fetchall()
        assert rows
        for geom, x, y in rows:
            assert struct.unpack("<dd", geom[-16:]) == (x, y)


def test_a_missing_value_and_an_orphan_are_refused(example_tables, connection):
    connection.executescript(geopackage_sql("cpt"))
    fill(connection, example_tables("cpt"))
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        connection.execute("insert into cpt_parameters (object_hash) values ('x')")
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        connection.execute("update cpt_dissipation_test set object_hash = 'none'")


@pytest.mark.parametrize("bro_registration_type", types())
def test_the_sql_of_each_table_runs_on_its_own(bro_registration_type):
    for table in relational_schema(bro_registration_type)["tables"]:
        connection = sqlite3.connect(":memory:")
        connection.executescript(
            geopackage_sql(bro_registration_type, tables=table["name"])
        )
        connection.execute(f"select * from {table['name']}")

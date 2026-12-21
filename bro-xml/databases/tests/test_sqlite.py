"""Loading the corpus into a SQLite file, plain (`.sqlite`) and as a GeoPackage
(`.gpkg`)."""

import sqlite3
import struct
from pathlib import Path

import pytest
from bro_xml_databases.load import files
from bro_xml_databases.paths import object_schema
from bro_xml_databases.rows import project
from bro_xml_databases.sqlite import geopackage
from bro_xml_databases.sqlite.load import load
from bro_xml_parser import NotTheRegistrationObject, Parser, object_hash
from bro_xml_schemagen.relational_schemas import read


@pytest.fixture(scope="module", params=[".sqlite", ".gpkg"])
def loaded(request, corpus_type, documents, tmp_path_factory):
    name = corpus_type
    directory = tmp_path_factory.mktemp(f"{name}-xml")
    for bro_id, xml in documents(name):
        (directory / f"{bro_id}.xml").write_bytes(xml)
    path = tmp_path_factory.mktemp(name) / f"{name}{request.param}"
    report = load(name, path, files([directory]))
    return name, read(name), report, directory, path


def query(path: Path, sql: str) -> list[tuple]:
    with sqlite3.connect(path) as connection:
        return connection.execute(sql).fetchall()


def test_every_document_loads(loaded, documents):
    name, _, report, _, _ = loaded
    assert report.failed == []
    assert report.loaded + report.deregistered == len(documents(name))


def test_the_file_holds_every_value_the_projection_made(loaded, documents):
    name, relational_schema, _, _, path = loaded
    parser = Parser(object_schema(name))
    objects = {}
    for _, xml in documents(name):
        try:
            parsed = parser.parse(xml).object
        except NotTheRegistrationObject:
            continue
        objects.setdefault(object_hash(parsed), parsed)
    expected = {}
    for hash_, parsed in objects.items():
        rows = project(relational_schema, parsed, hash_)
        for table in relational_schema.tables:
            for row in rows[table.name]:
                for column in table.columns:
                    if row[column.name] is not None:
                        key = table.name, column.name
                        expected[key] = expected.get(key, 0) + 1
    found = {}
    for table in relational_schema.tables:
        counts = ", ".join(f"count({c.name})" for c in table.columns)
        row = query(path, f"select {counts} from {table.name}")[0]
        for column, count in zip(table.columns, row, strict=True):
            if count:
                found[table.name, column.name] = count
    assert found == expected


def test_loading_the_same_documents_again_changes_nothing(loaded, documents):
    name, _, _, directory, path = loaded
    report = load(name, path, files([directory]))
    assert (report.loaded, report.unchanged) == (0, len(documents(name)))


def test_a_new_relational_schema_rebuilds_the_tables_from_the_stored_documents(loaded):
    name, relational_schema, _, _, path = loaded
    tables = [t.name for t in relational_schema.tables]
    before = [query(path, f"select count(*) from {t}")[0][0] for t in tables]
    with sqlite3.connect(path) as connection:
        connection.execute("update relational_schema set sha256 = 'an older one'")
    load(name, path, [])
    assert [query(path, f"select count(*) from {t}")[0][0] for t in tables] == before


def test_a_file_holds_one_type(loaded):
    name, _, _, _, path = loaded
    other = "gmw" if name != "gmw" else "cpt"
    with pytest.raises(ValueError, match="a file holds one type"):
        load(other, path, [])


def test_a_geopackage_has_a_layer_of_each_point_in_each_crs(loaded):
    _, relational_schema, _, _, path = loaded
    if path.suffix != ".gpkg":
        pytest.skip("not a GeoPackage")
    assert query(path, "pragma application_id")[0][0] == geopackage.APPLICATION_ID
    crs = object_schema(relational_schema.name).get("bedrock:crs", {})
    expected = {}
    for table in relational_schema.tables:
        for point in table.points:
            for epsg, count in query(
                path,
                f"select {point.epsg}, count(*) from {table.name} "
                f"where {point.epsg} is not null group by 1",
            ):
                name = geopackage.layer(table.name, point, crs[epsg]["name"])
                expected[name] = (geopackage.srs_id(epsg), count)
    layers = query(path, "select table_name, srs_id from gpkg_geometry_columns")
    assert {
        name: (srs, query(path, f"select count(*) from {name}")[0][0])
        for name, srs in layers
    } == expected


def test_a_geometry_is_the_point_as_wkb_after_the_header():
    blob = geopackage.geometry(155000.0, 463000.0, "EPSG:28992")
    assert blob[:4] == b"GP\x00\x01"
    assert int.from_bytes(blob[4:8], "little") == 28992
    assert blob[8:] == bytes.fromhex("0101000000") + struct.pack("<dd", 155000, 463000)

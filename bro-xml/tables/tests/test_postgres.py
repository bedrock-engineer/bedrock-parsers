"""Loading the corpus into a real Postgres with PostGIS.

Runs when BRO_TABLES_POSTGRES holds the URI of a database the tests may drop and
create each type's schema in; skipped otherwise.
"""

import os
import tempfile
from pathlib import Path

import adbc_driver_postgresql.dbapi as adbc
import pytest
from bro_xml_parser import NotTheRegistrationObject, Parser
from bro_xml_tables.object_hash import object_hash
from bro_xml_tables.paths import object_schema
from bro_xml_tables.postgres.ddl import SOURCE_FILE
from bro_xml_tables.postgres.load import files, load
from bro_xml_tables.project import project
from bro_xml_tables.relational_schema import build

URI = os.environ.get("BRO_TABLES_POSTGRES")
pytestmark = pytest.mark.skipif(not URI, reason="BRO_TABLES_POSTGRES is not set")


def query(sql: str) -> list[tuple]:
    with adbc.connect(URI) as connection, connection.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchall()


@pytest.fixture(scope="module")
def loaded(corpus_type, documents):
    name = corpus_type
    relational_schema = build(name)
    with adbc.connect(URI) as connection, connection.cursor() as cursor:
        cursor.execute(
            f"drop schema if exists {relational_schema.postgres_schema} cascade"
        )
        cursor.execute(f"drop table if exists {SOURCE_FILE}")
        connection.commit()
    with tempfile.TemporaryDirectory() as directory:
        for bro_id, xml in documents(name):
            (Path(directory) / f"{bro_id}.xml").write_bytes(xml)
        report = load(name, URI, files([directory]))
        yield name, relational_schema, report, directory


def test_every_document_loads(loaded, documents):
    name, _, report, _ = loaded
    assert report.failed == []
    assert report.loaded + report.deregistered == len(documents(name))


def test_the_database_holds_every_value_the_projection_made(loaded, documents):
    name, relational_schema, _, _ = loaded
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
                    if (cell := row[column.name]) is not None:
                        key = table.name, column.name
                        # a list counts each of its values
                        count = len(cell) if column.is_list else 1
                        expected[key] = expected.get(key, 0) + count
    found = {}
    for table in relational_schema.tables:
        counts = ", ".join(
            # a list counts each of its values, as above
            f"coalesce(sum(cardinality({c.name})), 0)"
            if c.is_list
            else f"count({c.name})"
            for c in table.columns
        )
        row = query(
            f"select {counts} from {relational_schema.postgres_schema}.{table.name}"
        )[0]
        for column, count in zip(table.columns, row, strict=True):
            if count:
                found[table.name, column.name] = count
    assert found == expected


def test_loading_the_same_documents_again_changes_nothing(loaded, documents):
    name, _, _, directory = loaded
    report = load(name, URI, files([directory]))
    assert (report.loaded, report.unchanged) == (0, len(documents(name)))


def test_a_file_with_the_same_object_as_another_is_stored_but_read_once(loaded):
    name, _, _, directory = loaded
    first = min(Path(directory).glob("*.xml"))
    # another file: its line breaks are not in the object
    copy = Path(directory) / "copy" / first.name
    copy.parent.mkdir()
    copy.write_bytes(first.read_bytes() + b"\n")
    report = load(name, URI, files([copy]))
    assert report.loaded == 1
    assert sum(report.rows.values()) == 0
    (count,) = query(
        f"select count(distinct object_hash) from {SOURCE_FILE} "
        f"where file_name = '{first.name}'"
    )[0]
    assert count == 1


def test_a_new_relational_schema_rebuilds_the_tables_from_the_stored_documents(loaded):
    name, relational_schema, _, _ = loaded
    tables = [t.name for t in relational_schema.tables]
    before = [
        query(f"select count(*) from {relational_schema.postgres_schema}.{t}")[0][0]
        for t in tables
    ]
    with adbc.connect(URI) as connection, connection.cursor() as cursor:
        cursor.execute(
            f"update {relational_schema.postgres_schema}.relational_schema set sha256 = 'an older relational schema'"
        )
        connection.commit()
    load(name, URI, [])
    after = [
        query(f"select count(*) from {relational_schema.postgres_schema}.{t}")[0][0]
        for t in tables
    ]
    assert after == before
